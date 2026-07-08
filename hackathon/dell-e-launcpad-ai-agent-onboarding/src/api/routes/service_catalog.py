"""API routes for the ServiceNow service catalog and access requests.

Provides endpoints for:
- Listing available services from the SN service catalog
- Submitting single and bulk access requests
- Tracking request status with auto-refresh from SN
- Serving the structured access guide data from access-steps.md
- Nexus VM provisioning (LabVM Setup) via REST API
"""
from __future__ import annotations

import logging
import os
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from src.api.deps import get_db
from src.api.schemas import (
    SNAccessRequestResponse,
    SNBulkRequestBody,
    SNBulkRequestResponse,
    SNCreateRequestBody,
    SNServiceResponse,
    AccessGuideResponse,
    AccessGuideStep,
    AccessGuideSection,
    SetupGuideSection,
    EssentialSite,
)
from src.servicenow.access_service import AccessRequestService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["service-catalog"])


def _get_access_service(db=Depends(get_db)) -> AccessRequestService:
    return AccessRequestService(db)


# ── Service Catalog ──────────────────────────────────────────────


@router.get("/services-catalog", response_model=list[SNServiceResponse])
async def list_services(
    requester_id: Optional[str] = Query(None, description="Employee ID to check pending requests"),
    svc: AccessRequestService = Depends(_get_access_service),
):
    """List all active services from the ServiceNow catalog."""
    services = await svc.list_services()
    result = []
    for s in services:
        pending = False
        if requester_id:
            p = await svc._get_pending(requester_id, s["id"])
            pending = p is not None
        result.append(
            SNServiceResponse(
                id=s["id"],
                name=s["name"],
                description=s.get("description"),
                icon=s.get("icon", "box"),
                category=s.get("category", "application"),
                environment_url=s.get("environment_url"),
                servicenow_catalog_item=s["servicenow_catalog_item"],
                user_editable_fields=s.get("user_editable_fields") or [],
                has_pending_request=pending,
            )
        )
    return result


@router.get("/services-catalog/{service_id}", response_model=SNServiceResponse)
async def get_service(
    service_id: int,
    svc: AccessRequestService = Depends(_get_access_service),
):
    """Get a single service from the catalog."""
    service = await svc.get_service(service_id)
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    return SNServiceResponse(
        id=service["id"],
        name=service["name"],
        description=service.get("description"),
        icon=service.get("icon", "box"),
        category=service.get("category", "application"),
        environment_url=service.get("environment_url"),
        servicenow_catalog_item=service["servicenow_catalog_item"],
        user_editable_fields=service.get("user_editable_fields") or [],
        has_pending_request=False,
    )


# ── Access Requests ──────────────────────────────────────────────


@router.post("/access-requests", response_model=SNAccessRequestResponse, status_code=201)
async def create_access_request(
    body: SNCreateRequestBody,
    svc: AccessRequestService = Depends(_get_access_service),
):
    """Submit a single ServiceNow access request."""
    user_context = {
        "employee_id": body.requester_id,
        "email": body.requester_email or f"{body.requester_id}@dell.com",
        "full_name": body.requester_name or body.requester_id,
        "ntid": body.requester_id,
    }
    try:
        record = await svc.submit_request(body.requester_id, body.service_id, user_context)
    except ValueError as e:
        msg = str(e)
        if "not found" in msg:
            raise HTTPException(status_code=404, detail=msg)
        elif "pending" in msg:
            raise HTTPException(status_code=409, detail=msg)
        raise HTTPException(status_code=400, detail=msg)

    return SNAccessRequestResponse(
        id=record["id"],
        service_id=record["service_id"],
        service_name=record.get("service_name", ""),
        ticket_id=record.get("ticket_id"),
        ritm_id=record.get("ritm_id"),
        status=record["status"],
        servicenow_state=record.get("servicenow_state"),
        created_at=str(record["created_at"]) if record.get("created_at") else None,
        updated_at=str(record["updated_at"]) if record.get("updated_at") else None,
    )


@router.post("/access-requests/bulk", response_model=SNBulkRequestResponse, status_code=201)
async def create_bulk_access_request(
    body: SNBulkRequestBody,
    svc: AccessRequestService = Depends(_get_access_service),
):
    """Submit multiple ServiceNow access requests at once."""
    if not body.service_ids:
        raise HTTPException(status_code=400, detail="service_ids must not be empty")

    user_context = {
        "employee_id": body.requester_id,
        "email": body.requester_email or f"{body.requester_id}@dell.com",
        "full_name": body.requester_name or body.requester_id,
        "ntid": body.requester_id,
    }
    result = await svc.submit_bulk(body.requester_id, body.service_ids, user_context)

    return SNBulkRequestResponse(
        requests=[
            SNAccessRequestResponse(
                id=r["id"],
                service_id=r["service_id"],
                service_name=r.get("service_name", ""),
                ticket_id=r.get("ticket_id"),
                ritm_id=r.get("ritm_id"),
                status=r["status"],
                servicenow_state=r.get("servicenow_state"),
                created_at=str(r["created_at"]) if r.get("created_at") else None,
                updated_at=str(r["updated_at"]) if r.get("updated_at") else None,
            )
            for r in result["requests"]
        ],
        skipped=result["skipped"],
    )


@router.get("/access-requests", response_model=list[SNAccessRequestResponse])
async def list_access_requests(
    requester_id: str = Query(..., description="Employee ID"),
    svc: AccessRequestService = Depends(_get_access_service),
):
    """List all access requests for a requester with auto-refreshed status."""
    requests = await svc.list_requests(requester_id)
    return [
        SNAccessRequestResponse(
            id=r["id"],
            service_id=r["service_id"],
            service_name=r.get("service_name", ""),
            ticket_id=r.get("ticket_id"),
            ritm_id=r.get("ritm_id"),
            status=r["status"],
            servicenow_state=r.get("servicenow_state"),
            created_at=str(r["created_at"]) if r.get("created_at") else None,
            updated_at=str(r["updated_at"]) if r.get("updated_at") else None,
        )
        for r in requests
    ]


# ── Access Guide (structured data from access-steps.md) ─────────


@router.get("/access-guide", response_model=AccessGuideResponse)
async def get_access_guide():
    """Return the structured onboarding access guide with ServiceNow request flows,
    must-read documentation, laptop setup, and essential sites."""
    return AccessGuideResponse(
        servicenow_url="https://emcesm.service-now.com/",
        request_flows=[
            AccessGuideSection(
                service="Confluence",
                icon="book-open",
                steps=[
                    AccessGuideStep(order=1, instruction="Login to Service Now"),
                    AccessGuideStep(order=2, instruction="Under Request Service, go to Application Services"),
                    AccessGuideStep(order=3, instruction="Add Manager to Watchlist"),
                    AccessGuideStep(order=4, instruction="Under Select Application — Choose Confluence-TechOps"),
                    AccessGuideStep(order=5, instruction="Action Requested — Access Request"),
                    AccessGuideStep(order=6, instruction="Action Request Type — Choose New Account (Dell Internal)"),
                    AccessGuideStep(order=7, instruction="Select Environment — confluence.cec.lab.emc.com"),
                    AccessGuideStep(order=8, instruction="Click Order Now"),
                ],
                post_approval="Manager has to give access to DCM organization documentation. Message Scrum Master to get added to your team's DL in the Community Members Page.",
                post_approval_link="https://confluence.cec.lab.emc.com/spaces/DPSE/pages/1615489922/Community+Members",
            ),
            AccessGuideSection(
                service="GitHub",
                icon="git-branch",
                steps=[
                    AccessGuideStep(order=1, instruction="Login to Service Now"),
                    AccessGuideStep(order=2, instruction="Under Request Service, go to Application Services"),
                    AccessGuideStep(order=3, instruction="Add Manager to Watchlist"),
                    AccessGuideStep(order=4, instruction="Under Select Application — Choose Github-TechOps"),
                    AccessGuideStep(order=5, instruction="Action Requested — Access Request"),
                    AccessGuideStep(order=6, instruction="Application URL — Fill https://eos2git.cec.lab.emc.com/"),
                    AccessGuideStep(order=7, instruction="Click Order Now"),
                ],
                post_approval="Have to be added to DCM Organization by Tech Lead.",
            ),
            AccessGuideSection(
                service="Jira",
                icon="layout-dashboard",
                steps=[
                    AccessGuideStep(order=1, instruction="Login to Service Now"),
                    AccessGuideStep(order=2, instruction="Under Request Service, go to Application Services"),
                    AccessGuideStep(order=3, instruction="Add Manager to Watchlist"),
                    AccessGuideStep(order=4, instruction="Under Select Application — Choose Jira-TechOps"),
                    AccessGuideStep(order=5, instruction="Action Requested — Access Request"),
                    AccessGuideStep(order=6, instruction="Action Request Type — Choose New Account (Dell Internal)"),
                    AccessGuideStep(order=7, instruction="Select Environment — jira.cec.lab.emc.com"),
                    AccessGuideStep(order=8, instruction="Click Order Now"),
                ],
                post_approval="Scrum Master/Tech Lead has to add you to Jira Board.",
            ),
        ],
        must_read_docs=[
            {"title": "DCM Architecture Home", "url": "https://confluence.cec.lab.emc.com/spaces/OII/pages/703002909/DCM+Architecture+Home"},
            {"title": "Developer Machine Setup - Step by Step Guide", "url": "https://confluence.cec.lab.emc.com/spaces/OII/pages/1241911196/Developer+Machine+Setup+-+Step+by+Step+Guide"},
            {"title": "Connectivity KOB Namespace Details", "url": "https://confluence.cec.lab.emc.com/spaces/OII/pages/1875786826/Connectivity+KOB+Namespace+Details"},
            {"title": "DCM KOB Migration One-Pager", "url": "https://confluence.cec.lab.emc.com/spaces/OII/pages/2231430374/DCM+KOB+MIGRATION+One-Pager"},
            {"title": "Developer Getting Started", "url": "https://confluence.cec.lab.emc.com/spaces/DPSE/pages/1704465261/Developer+Getting+Started"},
            {"title": "Confluent Kafka Control Center FAQ", "url": "https://confluence.dell.com/spaces/RAB/pages/1192971567/Instructions+to+Request+Access+for+Confluent+Kafka+Control+Center+FAQ+s"},
        ],
        setup_guides=[
            SetupGuideSection(
                title="VS Code",
                steps=[
                    "Install VS Code from Company Portal",
                    "Install Remote - SSH extension from VS Code Marketplace",
                    "Install Python, Go, Java Extension Pack, and Docker extensions",
                    "Configure VS Code to use your remote VM: Ctrl+Shift+P → Remote-SSH: Connect to Host → enter ubuntu@<your-vm-ip>",
                ],
            ),
            SetupGuideSection(
                title="WSL Setup",
                steps=[
                    "Install BeyondTrust PMW from Company Portal (search 'BeyondTrust' in Software Center)",
                    "Go to My IT (dell.service-now.com) → BeyondTrust Form and select 'Add Access'",
                    "Select '24-Hour Power User Workstyle' from the dropdown",
                    "Add justification: 'For setting up WSL for development purposes'",
                    "Click 'Order Now' and wait for automatic approval (typically 5-15 minutes)",
                    "Wait 20 minutes after approval, then reboot your laptop",
                    "Open elevated PowerShell (right-click → Run as Administrator)",
                    "Run: wsl --install (this installs Ubuntu by default)",
                    "If prompted, reboot your machine and WSL will complete setup on next login",
                    "Set your UNIX username and password when the Ubuntu terminal opens",
                    "Update packages: sudo apt update && sudo apt upgrade -y",
                    "Install essential dev tools: sudo apt install -y build-essential git curl wget",
                    "Install Docker inside WSL: sudo apt install -y docker.io && sudo usermod -aG docker $USER",
                    "Configure Git: git config --global user.name 'Your Name' && git config --global user.email 'your.email@dell.com'",
                    "Generate SSH key: ssh-keygen -t ed25519 -C 'your.email@dell.com'",
                    "Add SSH key to GitHub: cat ~/.ssh/id_ed25519.pub → copy to https://eos2git.cec.lab.emc.com/settings/keys",
                    "Follow Developer Machine Setup guide: https://confluence.cec.lab.emc.com/spaces/OII/pages/1241911196",
                    "Follow DCM development environment setup on VM",
                    "Reference: WSL Linux Setup Guide — https://confluence.cec.lab.emc.com/spaces/SAASPS/pages/1592488632/WSL+Linux+Setup",
                ],
            ),
            SetupGuideSection(
                title="Remote VM (via Nexus)",
                steps=[
                    "Navigate to Nexus Infrastructure Management: https://nexus.cec.delllabs.net/infrastructure/infrastructure-management",
                    "Sign in with your Dell Okta SSO credentials (NTID + password)",
                    "Go to Catalog → NextGen CEC → select your preferred OS image (e.g., Ubuntu 24.04 or OpenSUSE Leap 15.6)",
                    "Click 'Start new reservation'",
                    "Fill in reservation details: name, group, location, machine name, and description",
                    "Click 'Submit' and wait for provisioning (typically 5-10 minutes)",
                    "Once provisioned, note the VM IP address from the Reservations page",
                    "SSH into your VM: ssh ubuntu@<vm-ip> (or root@ for OpenSUSE images)",
                    "Change the default password on first login",
                    "Follow DCM development environment setup: https://confluence.cec.lab.emc.com/spaces/OII/pages/1241911196",
                    "Or use the automated setup: ./run.sh (from this project) → Option 1: Connect to existing VM",
                    "Tip: Use 'LabVM Setup' page in this app to reserve a VM directly from the UI",
                ],
            ),
        ],
        essential_sites=[
            EssentialSite(name="Dell Digital Cloud", url="https://digitalcloud.dell.com", icon="cloud"),
            EssentialSite(name="Identity Now", url="https://dell.identitynow.com", icon="shield"),
            EssentialSite(name="TrackIt", url="https://trackit.dell.com/", icon="ticket"),
            EssentialSite(name="My IT", url="https://dell.service-now.com/", icon="settings"),
            EssentialSite(name="ServiceNow", url="https://emcesm.service-now.com", icon="server"),
            EssentialSite(name="Jira", url="https://jira.cec.lab.emc.com", icon="layout-dashboard"),
            EssentialSite(name="Confluence", url="https://confluence.cec.lab.emc.com", icon="book-open"),
            EssentialSite(name="GitHub", url="https://eos2git.cec.lab.emc.com", icon="git-branch"),
        ],
    )


# ── Nexus VM Provisioning (LabVM Setup) ─────────────────────────


class NexusVMProvisionRequest(BaseModel):
    """Request body for provisioning a VM via Nexus.

    The Nexus Cloudify REST API does not support write operations with a
    Bearer token alone, so provisioning is done via Playwright browser
    automation.  NTID credentials (username + password) are required for
    the automated Okta SSO login.
    """
    owner_email: str
    username: str  # Dell NTID email for browser automation SSO
    password: str  # Dell NTID password
    reservation_name: Optional[str] = None
    machine_name: Optional[str] = None
    group_name: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None
    vm_image: Optional[str] = None
    vm_size: Optional[str] = None


class NexusVMProvisionResponse(BaseModel):
    """Response for VM provisioning — returns a session_id for polling."""
    session_id: str = ""
    status: str = ""
    message: str = ""
    # Preserved for backwards compat / final result
    reservation_id: Optional[str] = None
    vm_id: Optional[str] = None
    ip_address: Optional[str] = None
    ssh_user: str = "ubuntu"
    machine_name: str = ""
    image: str = ""
    size: str = ""
    location: str = ""


class NexusProvisionStatusResponse(BaseModel):
    """Polling response for a background provisioning session."""
    session_id: str
    status: str  # starting | logging_in | mfa_required | navigating | filling_form | submitting | success | error
    mfa_number: str = ""
    mfa_type: str = ""
    reservation_name: str = ""
    ip_address: str = ""
    machine_name: str = ""
    image: str = ""
    location: str = ""
    message: str = ""
    error_message: str = ""


class NexusVMStatusResponse(BaseModel):
    """Response for VM status check."""
    reservation_id: str
    status: str = ""
    ip_address: Optional[str] = None
    details: dict[str, Any] = {}


class NexusCatalogItem(BaseModel):
    """A single catalog image entry."""
    name: str = ""
    description: str = ""
    os_type: str = ""


class NexusTokenRequest(BaseModel):
    """Request body for saving a Nexus bearer token."""
    token: str


class NexusLoginRequest(BaseModel):
    """Request body for Okta SSO login."""
    username: str  # Dell NTID email (e.g. First.Last@dell.com)
    password: str


class NexusLoginStatusResponse(BaseModel):
    """Login session progress returned to the UI."""
    session_id: str
    status: str  # starting | okta_hop1 | okta_hop2 | password | mfa_required | redirecting | extracting | success | error
    mfa_number: str = ""  # 2-digit number for Microsoft Authenticator
    mfa_type: str = ""  # "authenticator" | "totp" | ""
    error_message: str = ""
    token_saved: bool = False
    token_length: int = 0


class NexusConfigResponse(BaseModel):
    """Nexus configuration status returned to the UI."""
    token_configured: bool
    token_length: int = 0
    nexus_url: str = ""
    backoffice_url: str = ""
    username: str = ""
    default_image: str = ""
    default_size: str = ""
    default_location: str = ""
    default_group: str = ""
    feature_enabled: bool = False


def _check_nexus_config() -> None:
    """Validate that Nexus Cloudify API credentials are configured."""
    token = os.getenv("NEXUS_BEARER_TOKEN", "")
    if not token:
        raise HTTPException(
            status_code=503,
            detail=(
                "Nexus bearer token not configured. Use the token setup "
                "on the LabVM Setup page, or set NEXUS_BEARER_TOKEN in "
                "your .env file. Extract it from a logged-in browser "
                "session at https://nexus.cec.delllabs.net (DevTools → "
                "Network → find any /api/cloudify/ request → copy the "
                "Authorization header value after 'Bearer ')."
            ),
        )


def _nexus_error_detail(exc: Exception, action: str) -> str:
    """Build a human-readable error message from a Nexus API failure."""
    import httpx
    msg = str(exc)
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code == 404:
            return (
                f"Nexus Cloudify API returned 404 Not Found for {action}. "
                "Verify that NEXUS_BACKOFFICE_URL is correct (current: "
                f"{exc.request.url}). The default should be "
                "https://nexus.cec.delllabs.net/api/cloudify."
            )
        if code == 401 or code == 403:
            return (
                f"Nexus API returned {code} — your bearer token is invalid or expired. "
                "Re-extract it from a logged-in browser session at "
                "https://nexus.cec.delllabs.net (DevTools → Network → "
                "any /api/cloudify/ request → Authorization header)."
            )
        return f"Nexus API returned HTTP {code} for {action}: {msg}"
    return f"Nexus {action} failed: {msg}"


def _get_env_path() -> str:
    """Return the path to the .env file at the project root."""
    return os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env")


# ── Nexus Okta SSO Login ───────────────────────────────────────


@router.post("/labvm/login", response_model=NexusLoginStatusResponse)
async def start_nexus_login(body: NexusLoginRequest):
    """Start a headless browser-based Okta SSO login to obtain a bearer token.

    The login runs in the background. Poll ``GET /labvm/login/{session_id}/status``
    to track progress and handle MFA approval.
    """
    username = body.username.strip()
    password = body.password
    if not username or not password:
        raise HTTPException(status_code=400, detail="Username and password are required.")

    from src.api.nexus_login_session import start_login

    session = await start_login(username, password)
    logger.info("Started Nexus login session %s for %s", session.session_id, username)
    return NexusLoginStatusResponse(
        session_id=session.session_id,
        status=session.status,
    )


@router.get("/labvm/login/{session_id}/status", response_model=NexusLoginStatusResponse)
async def get_login_status(session_id: str):
    """Poll the status of an active Okta SSO login session.

    Returns the current state. When ``status`` is ``mfa_required``,
    the ``mfa_number`` field contains the 2-digit number the user
    should enter in Microsoft Authenticator. When ``status`` is
    ``success``, the bearer token has been saved automatically.
    """
    from src.api.nexus_login_session import get_session

    session = get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Login session not found or expired.")

    return NexusLoginStatusResponse(
        session_id=session.session_id,
        status=session.status,
        mfa_number=session.mfa_number,
        mfa_type=session.mfa_type,
        error_message=session.error_message,
        token_saved=bool(session.token),
        token_length=len(session.token),
    )


# ── Nexus Config & Token Management ────────────────────────────


@router.get("/labvm/config", response_model=NexusConfigResponse)
async def get_labvm_config():
    """Return the current Nexus configuration status.

    This lets the UI show whether a token is configured, the Nexus URLs,
    and default VM provisioning settings without triggering any API calls.
    """
    token = os.getenv("NEXUS_BEARER_TOKEN", "")
    return NexusConfigResponse(
        token_configured=bool(token),
        token_length=len(token),
        nexus_url=os.getenv(
            "NEXUS_API_URL",
            "https://nexus.cec.delllabs.net/infrastructure/infrastructure-management",
        ),
        backoffice_url=os.getenv(
            "NEXUS_BACKOFFICE_URL",
            "https://nexus.cec.delllabs.net/api/cloudify",
        ),
        username=os.getenv("NEXUS_USERNAME", ""),
        default_image=os.getenv("NEXUS_DEFAULT_VM_IMAGE", ""),
        default_size=os.getenv("NEXUS_DEFAULT_VM_SIZE", "medium"),
        default_location=os.getenv("NEXUS_DEFAULT_LOCATION", ""),
        default_group=os.getenv("NEXUS_DEFAULT_GROUP", ""),
        feature_enabled=os.getenv("FEATURE_NEXUS_INTEGRATION_ENABLED", "false").lower() == "true",
    )


@router.post("/labvm/token")
async def save_nexus_token(body: NexusTokenRequest):
    """Save a Nexus bearer token to the .env file and update os.environ.

    The token is extracted by the user from their browser DevTools after
    logging into the Nexus portal via Okta SSO.
    """
    token = body.token.strip()
    if not token:
        raise HTTPException(status_code=400, detail="Token must not be empty")

    # Update the runtime environment immediately
    os.environ["NEXUS_BEARER_TOKEN"] = token

    # Persist to .env file
    env_path = _get_env_path()
    try:
        lines = []
        if os.path.exists(env_path):
            with open(env_path) as f:
                lines = f.readlines()

        updated = False
        for i, line in enumerate(lines):
            if line.startswith("NEXUS_BEARER_TOKEN="):
                lines[i] = f"NEXUS_BEARER_TOKEN={token}\n"
                updated = True
                break

        if not updated:
            lines.append(f"NEXUS_BEARER_TOKEN={token}\n")

        with open(env_path, "w") as f:
            f.writelines(lines)

        logger.info("Nexus bearer token saved (%d chars)", len(token))
        return {
            "status": "saved",
            "token_length": len(token),
            "message": "Bearer token saved successfully. It will be used for all Nexus API calls.",
        }
    except Exception as exc:
        logger.error("Failed to save token to .env: %s", exc)
        # Token is still in os.environ for this process
        return {
            "status": "partial",
            "token_length": len(token),
            "message": f"Token loaded into memory but failed to persist to .env: {exc}",
        }


@router.post("/labvm/token/verify")
async def verify_nexus_token():
    """Verify the current Nexus bearer token by hitting the Cloudify API.

    Tests multiple Cloudify endpoints behind the Backstage proxy and
    returns the results.
    """
    token = os.getenv("NEXUS_BEARER_TOKEN", "")
    if not token:
        return {
            "valid": False,
            "message": "No bearer token configured. Save one first.",
            "endpoints_tested": [],
        }

    import httpx

    base = os.getenv(
        "NEXUS_BACKOFFICE_URL",
        "https://nexus.cec.delllabs.net/api/cloudify",
    )
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }

    results = []
    any_ok = False

    async with httpx.AsyncClient(verify=False, timeout=15) as client:
        for endpoint in ["/health", "/tenants", "/deployments"]:
            try:
                r = await client.get(f"{base}{endpoint}", headers=headers)
                ct = r.headers.get("content-type", "")
                entry = {"endpoint": endpoint, "status": r.status_code, "content_type": ct[:50]}
                if r.status_code == 200 and "json" in ct:
                    entry["result"] = "ok"
                    any_ok = True
                elif r.status_code == 401:
                    entry["result"] = "unauthorized"
                elif r.status_code == 403:
                    entry["result"] = "forbidden"
                elif r.status_code == 404:
                    entry["result"] = "not_found"
                else:
                    entry["result"] = "other"
                results.append(entry)
            except httpx.ConnectError:
                results.append({"endpoint": endpoint, "result": "connection_error",
                                "message": "Cannot reach the Nexus Cloudify API. Check network/VPN."})
            except Exception as exc:
                results.append({"endpoint": endpoint, "result": "error", "message": str(exc)[:200]})

    if any_ok:
        msg = "Token is valid — Nexus Cloudify API is reachable."
    elif all(r.get("result") == "connection_error" for r in results):
        msg = "Cannot reach the Nexus Cloudify API. Ensure you are connected to the Dell corporate network or VPN."
    elif any(r.get("result") in ("unauthorized", "forbidden") for r in results):
        msg = "Token is invalid or expired. Log in to the Nexus portal and extract a fresh Backstage token from DevTools."
    elif all(r.get("result") == "not_found" for r in results):
        msg = "All Cloudify endpoints returned 404. Verify NEXUS_BACKOFFICE_URL (should be https://nexus.cec.delllabs.net/api/cloudify)."
    else:
        msg = "Token verification inconclusive. Check the endpoint details below."

    return {
        "valid": any_ok,
        "message": msg,
        "endpoints_tested": results,
    }


# ── Nexus VM Provisioning Endpoints ────────────────────────────


@router.post("/labvm/provision", response_model=NexusVMProvisionResponse, status_code=201)
async def provision_labvm(body: NexusVMProvisionRequest):
    """Start a background VM provisioning session via browser automation.

    The Nexus Cloudify REST API does not support write operations with a
    Bearer token alone (returns 'User unauthorized').  This endpoint uses
    the NexusBrowserTool (Playwright) to automate the Nexus web UI.

    The provisioning runs in the background.  Poll
    ``GET /labvm/provision/{session_id}/status`` for progress updates.
    If the saved browser cookies are still valid, the SSO login (and MFA)
    will be skipped automatically.
    """
    username = body.username.strip()
    password = body.password
    if not username or not password:
        raise HTTPException(
            status_code=400,
            detail="NTID credentials (username and password) are required for browser-based provisioning.",
        )

    # Generate defaults for optional fields
    import time as _time
    owner_local = body.owner_email.split("@")[0].replace(".", "_").lower() if body.owner_email else "user"
    ts = _time.strftime("%m%d%H%M")
    reservation_name = body.reservation_name or f"res-{owner_local}-{ts}"
    machine_name = body.machine_name or f"lp-{owner_local[:8]}-{ts}"
    group_name = body.group_name or os.getenv("NEXUS_DEFAULT_GROUP", "")
    location = body.location or os.getenv("NEXUS_DEFAULT_LOCATION", "")
    vm_image = body.vm_image or os.getenv("NEXUS_DEFAULT_VM_IMAGE", "")
    description = body.description or f"VM for {body.owner_email} - provisioned via LaunchPad"

    try:
        from src.api.nexus_provision_session import start_provision

        session = await start_provision(
            username=username,
            password=password,
            reservation_name=reservation_name,
            group_name=group_name,
            location=location,
            description=description,
            machine_name=machine_name,
            image_name=vm_image,
            owner_email=body.owner_email,
        )
        logger.info(
            "Started provisioning session %s for %s",
            session.session_id, body.owner_email,
        )
        return NexusVMProvisionResponse(
            session_id=session.session_id,
            status=session.status,
            message="Provisioning started — poll /labvm/provision/{session_id}/status for updates",
            reservation_id=reservation_name,
            machine_name=machine_name,
            image=vm_image,
            size=body.vm_size or "medium",
            location=location,
        )
    except Exception as exc:
        logger.error("Failed to start provisioning session: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to start provisioning: {exc}")


@router.get("/labvm/provision/{session_id}/status", response_model=NexusProvisionStatusResponse)
async def get_provision_status(session_id: str):
    """Poll the status of a background VM provisioning session.

    Returns the current state.  When ``status`` is ``mfa_required``,
    the ``mfa_number`` field contains the 2-digit number the user
    should enter in Microsoft Authenticator.  When ``status`` is
    ``success``, the VM has been provisioned.
    """
    from src.api.nexus_provision_session import get_provision_session

    session = get_provision_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Provisioning session not found or expired.")

    return NexusProvisionStatusResponse(
        session_id=session.session_id,
        status=session.status,
        mfa_number=session.mfa_number,
        mfa_type=session.mfa_type,
        reservation_name=session.reservation_name,
        ip_address=session.ip_address,
        machine_name=session.machine_name,
        image=session.image,
        location=session.location,
        message=session.message,
        error_message=session.error_message,
    )


@router.get("/labvm/{reservation_id}/status", response_model=NexusVMStatusResponse)
async def get_labvm_status(reservation_id: str):
    """Check the status of a Nexus VM reservation.

    Data sources (tried in order):
      1. Local VM registry (persistent JSON file)
      2. In-memory provision sessions (current server session)
      3. Cloudify REST API (usually returns empty stub data)

    When the VM has a known IP, an SSH probe is attempted to
    verify whether the VM is actually reachable.
    """
    # ── Source 1: persistent VM registry ───────────────────────────
    try:
        from src.api.vm_registry import get_vm, probe_vm_ssh, update_vm_status
        vm = get_vm(reservation_id)
        if vm and vm.get("ip_address"):
            # Live SSH probe to verify status
            try:
                reachable = await probe_vm_ssh(
                    vm["ip_address"],
                    ssh_user=vm.get("ssh_user", "root"),
                    timeout=8,
                )
                live_status = "running" if reachable else vm.get("status", "provisioning")
                if reachable and vm.get("status") != "running":
                    update_vm_status(reservation_id, "running")
                return NexusVMStatusResponse(
                    reservation_id=reservation_id,
                    status=live_status,
                    ip_address=vm.get("ip_address"),
                    details={
                        "source": "vm_registry",
                        "ssh_reachable": reachable,
                        "reservation_name": vm.get("reservation_name", ""),
                        "machine_name": vm.get("machine_name", ""),
                        "image": vm.get("image", ""),
                        "location": vm.get("location", ""),
                    },
                )
            except Exception as ssh_exc:
                logger.debug("SSH probe failed for %s: %s", reservation_id, ssh_exc)
                # Return registry data without SSH status
                return NexusVMStatusResponse(
                    reservation_id=reservation_id,
                    status=vm.get("status", "provisioning"),
                    ip_address=vm.get("ip_address"),
                    details={"source": "vm_registry", **{k: v for k, v in vm.items() if k != "ssh_password"}},
                )
        elif vm:
            # VM in registry but no IP yet
            return NexusVMStatusResponse(
                reservation_id=reservation_id,
                status=vm.get("status", "provisioning"),
                ip_address=None,
                details={"source": "vm_registry", **{k: v for k, v in vm.items() if k != "ssh_password"}},
            )
    except Exception as exc:
        logger.debug("VM registry lookup failed: %s", exc)

    # ── Source 2: in-memory provision session ──────────────────────
    try:
        from src.api.nexus_provision_session import _sessions as provision_sessions
        for sess in provision_sessions.values():
            if sess.reservation_name == reservation_id or sess.session_id == reservation_id:
                vm_status = "unknown"
                if sess.status == "success":
                    vm_status = "running" if sess.ip_address else "provisioning"
                elif sess.status == "error":
                    vm_status = "failed"
                elif sess.status in ("starting", "logging_in", "mfa_required",
                                     "navigating", "filling_form", "submitting"):
                    vm_status = "provisioning"

                return NexusVMStatusResponse(
                    reservation_id=reservation_id,
                    status=vm_status,
                    ip_address=sess.ip_address or None,
                    details={
                        "source": "provision_session",
                        "session_status": sess.status,
                        "reservation_name": sess.reservation_name,
                        "machine_name": sess.machine_name,
                        "image": sess.image,
                        "location": sess.location,
                        "message": sess.message,
                    },
                )
    except Exception:
        pass

    # ── Source 3: Cloudify REST API (often returns empty stubs) ────
    token = os.getenv("NEXUS_BEARER_TOKEN", "")
    if token:
        try:
            from src.tools.nexus_tool import NexusTool
            nexus = NexusTool()
            result = await nexus.get_vm_status(reservation_id)
            status_val = result.get("status", "unknown")
            if status_val and status_val != "unknown":
                return NexusVMStatusResponse(
                    reservation_id=reservation_id,
                    status=status_val,
                    ip_address=result.get("ip_address"),
                    details=result,
                )
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("Cloudify API status check also failed: %s", exc)

    # ── Nothing found ──────────────────────────────────────────────
    if not token:
        raise HTTPException(
            status_code=503,
            detail="Nexus bearer token not configured and no local data found for this reservation.",
        )
    return NexusVMStatusResponse(
        reservation_id=reservation_id,
        status="unknown",
        ip_address=None,
        details={"message": "No status data available. The VM may still be provisioning."},
    )


@router.delete("/labvm/{reservation_id}")
async def destroy_labvm(reservation_id: str):
    """Destroy/release a Nexus VM reservation."""
    # Remove from local VM registry regardless of API success
    try:
        from src.api.vm_registry import delete_vm
        delete_vm(reservation_id)
    except Exception:
        pass

    # Attempt Cloudify API delete (may fail if API is non-functional)
    token = os.getenv("NEXUS_BEARER_TOKEN", "")
    if token:
        try:
            from src.tools.nexus_tool import NexusTool
            nexus = NexusTool()
            await nexus.destroy_vm(reservation_id)
        except Exception as exc:
            logger.warning("Nexus API destroy failed (VM removed from local registry): %s", exc)

    return {"status": "destroyed", "reservation_id": reservation_id}


@router.get("/labvm/catalog", response_model=list[NexusCatalogItem])
async def list_labvm_catalog():
    """List available VM images from the Nexus catalog.

    Returns an empty list gracefully if no token is configured, so the
    UI can still render without errors.
    """
    token = os.getenv("NEXUS_BEARER_TOKEN", "")
    if not token:
        return []
    try:
        from src.tools.nexus_tool import NexusTool
        nexus = NexusTool()
        items = await nexus.list_catalog()
        return [
            NexusCatalogItem(
                name=item.get("name", item.get("image", "")),
                description=item.get("description", ""),
                os_type=item.get("os_type", item.get("os", "")),
            )
            for item in items
        ]
    except Exception as exc:
        logger.warning("Nexus catalog fetch failed (returning empty): %s", exc)
        return []


@router.get("/labvm/reservations")
async def list_labvm_reservations():
    """List existing VM reservations.

    Merges three data sources:
      1. Persistent VM registry (JSON file — survives restarts)
      2. In-memory provision sessions (current server session)
      3. Cloudify REST API (often returns empty stub data)

    Deduplicates by reservation_id / reservation_name.
    """
    seen_ids: set[str] = set()
    reservations: list[dict[str, Any]] = []

    def _add(entry: dict[str, Any]) -> None:
        rid = entry.get("reservation_id") or entry.get("reservation_name", "")
        rname = entry.get("reservation_name", "")
        if rid in seen_ids or (rname and rname in seen_ids):
            return
        seen_ids.add(rid)
        if rname:
            seen_ids.add(rname)
        reservations.append(entry)

    # ── Source 1: persistent VM registry ───────────────────────────
    try:
        from src.api.vm_registry import list_vms
        for vm in list_vms():
            _add({
                "reservation_id": vm.get("reservation_id", ""),
                "reservation_name": vm.get("reservation_name", ""),
                "status": vm.get("status", "provisioning"),
                "ip_address": vm.get("ip_address") or None,
                "blueprint_id": vm.get("image", ""),
                "created_at": vm.get("created_at", ""),
                "source": "vm_registry",
            })
    except Exception as exc:
        logger.debug("VM registry read failed: %s", exc)

    # ── Source 2: in-memory provision sessions ─────────────────────
    try:
        from src.api.nexus_provision_session import _sessions as provision_sessions
        for sess in provision_sessions.values():
            if sess.status in ("starting", "logging_in", "mfa_required"):
                continue
            vm_status = "provisioning"
            if sess.status == "success":
                vm_status = "running" if sess.ip_address else "provisioning"
            elif sess.status == "error":
                vm_status = "failed"
            _add({
                "reservation_id": sess.reservation_name or sess.session_id,
                "reservation_name": sess.reservation_name or sess.session_id,
                "status": vm_status,
                "ip_address": sess.ip_address or None,
                "blueprint_id": sess.image,
                "created_at": "",
                "source": "provision_session",
            })
    except Exception as exc:
        logger.debug("Provision session merge failed: %s", exc)

    # ── Source 3: Cloudify REST API ────────────────────────────────
    token = os.getenv("NEXUS_BEARER_TOKEN", "")
    if token:
        try:
            from src.tools.nexus_tool import NexusTool
            nexus = NexusTool()
            api_items = await nexus.list_reservations()
            for item in api_items:
                _add(item)
        except Exception as exc:
            logger.warning("Nexus reservations API failed: %s", exc)

    return {"reservations": reservations}
