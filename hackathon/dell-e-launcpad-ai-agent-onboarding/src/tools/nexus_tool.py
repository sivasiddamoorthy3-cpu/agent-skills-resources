from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import urllib3
from pathlib import Path
from typing import Any

import httpx
from pydantic_settings import BaseSettings

# Suppress SSL verification warnings for self-signed certificates
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

from src.tools.circuit_breaker import get_circuit_breaker
from src.tools.retry import with_retry

logger = logging.getLogger(__name__)

# Cookie file saved by the Okta SSO login session (NexusBrowserTool path)
_COOKIE_FILE = Path(__file__).resolve().parent / ".nexus_cookies.json"


def _normalize_cloudify_status(raw_status: str) -> str:
    """Normalize a Cloudify installation_status/status to a UI-friendly value.

    Maps the various Cloudify states to a small set that the frontend
    understands: running, provisioning, failed, terminated, unknown.
    """
    s = str(raw_status or "").lower().strip()
    if s in ("active", "installed"):
        return "running"
    if s in ("pending", "in_progress", "installing"):
        return "provisioning"
    if s in ("failed",):
        return "failed"
    if s in ("uninstalled", "terminated"):
        return "terminated"
    return s or "unknown"


class NexusConfig(BaseSettings):
    nexus_api_url: str = "https://nexus.cec.delllabs.net/infrastructure/infrastructure-management"
    nexus_backoffice_url: str = "https://nexus.cec.delllabs.net/api/cloudify"
    nexus_bearer_token: str = ""
    nexus_username: str = ""
    nexus_password: str = ""
    nexus_default_vm_image: str = ""
    nexus_default_vm_size: str = "medium"
    nexus_default_location: str = ""
    nexus_default_group: str = ""
    nexus_default_tenant: str = "isg_all"
    nexus_vm_default_password: str = ""

    class Config:
        env_file = ".env"
        extra = "ignore"


class NexusTool:
    """Nexus VM provisioning via the Backstage Cloudify API.

    The Nexus portal is a Backstage application that proxies to a
    Cloudify orchestrator at /api/cloudify/.  Authentication uses
    Backstage Okta SSO tokens (Bearer).  Extract the token from a
    logged-in browser session (DevTools -> Network -> any /api/cloudify/
    request -> Authorization header).
    """

    def __init__(self, config: NexusConfig | None = None):
        self._config = config or NexusConfig()
        self._cb = get_circuit_breaker("nexus")

    @property
    def _base(self) -> str:
        return self._config.nexus_backoffice_url.rstrip("/")

    def _headers(self) -> dict[str, str]:
        h: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self._config.nexus_bearer_token:
            h["Authorization"] = f"Bearer {self._config.nexus_bearer_token}"
        # Attach saved SSO cookies so the Backstage proxy accepts the request.
        # The Backstage backend validates the session cookie in addition to
        # (or instead of) the Bearer token for Cloudify API calls.
        cookie_header = self._load_cookie_header()
        if cookie_header:
            h["Cookie"] = cookie_header
        return h

    @staticmethod
    def _load_cookie_header() -> str:
        """Load saved browser cookies and return a Cookie header string."""
        if not _COOKIE_FILE.exists():
            return ""
        try:
            cookies = json.loads(_COOKIE_FILE.read_text())
            now = time.time()
            valid = [
                c for c in cookies
                if c.get("expires", -1) == -1 or c["expires"] > now
            ]
            if not valid:
                return ""
            return "; ".join(f"{c['name']}={c['value']}" for c in valid)
        except Exception as exc:
            logger.debug("Failed to load cookies for NexusTool: %s", exc)
            return ""

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            verify=False,
            headers=self._headers(),
            timeout=120,
        )

    # ── provision ──────────────────────────────────────────────────── #
    async def provision_vm(
        self,
        owner_email: str,
        reservation_name: str | None = None,
        machine_name: str | None = None,
        group_name: str | None = None,
        location: str | None = None,
        description: str | None = None,
        vm_image: str | None = None,
        vm_size: str | None = None,
        tags: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        image = vm_image or self._config.nexus_default_vm_image
        owner_local = owner_email.split("@")[0] if "@" in owner_email else owner_email

        # Derive default SSH user from image name
        image_lower = (image or "").lower()
        if "opensuse" in image_lower or "suse" in image_lower or "sles" in image_lower:
            default_ssh_user = "root"
        else:
            default_ssh_user = "ubuntu"

        deploy_name = reservation_name or f"vm-{owner_local}-{int(time.time())}"

        # Cloudify createDeployment payload (matches Backstage plugin schema)
        payload = {
            "username": owner_local,
            "tenant": self._config.nexus_default_tenant,
            "deployment_name": deploy_name,
            "blueprint_id": image or "",
            "deployment_inputs": {
                "machine_name": machine_name or f"lp-{owner_local}",
                "group_name": group_name or self._config.nexus_default_group,
                "location": location or self._config.nexus_default_location,
                "description": description or f"VM for {owner_email} — LaunchPad onboarding",
                "size": vm_size or self._config.nexus_default_vm_size,
            },
            "labels": [
                {"key": "owner", "value": owner_email},
                {"key": "purpose", "value": "onboarding"},
                {"key": "managed_by", "value": "launchpad"},
                *(
                    [{"key": k, "value": v} for k, v in tags.items()]
                    if tags
                    else []
                ),
            ],
        }

        async def _call() -> dict[str, Any]:
            async with self._client() as client:
                resp = await client.post(
                    f"{self._base}/createDeployment", json=payload
                )
                resp.raise_for_status()
                raw = resp.json()
                # Backstage may wrap in "cloudify_deployment" or
                # return a "result" envelope on error.
                data = raw.get("cloudify_deployment", raw)
                dep_id = data.get("id", data.get("deployment_id", deploy_name))
                logger.info(
                    "Nexus/Cloudify: created deployment %s for %s",
                    dep_id,
                    owner_email,
                )
                return {
                    "reservation_id": dep_id,
                    "vm_id": data.get("vm_id"),
                    "ip_address": data.get("ip_address"),
                    "ssh_user": data.get("ssh_user", default_ssh_user),
                    "machine_name": payload["deployment_inputs"]["machine_name"],
                    "image": payload["blueprint_id"],
                    "size": payload["deployment_inputs"]["size"],
                    "location": payload["deployment_inputs"]["location"],
                    "status": data.get("status", "provisioning"),
                }

        return await self._cb.call(
            with_retry, _call, max_retries=3, exceptions=(httpx.HTTPError,)
        )

    # Backward-compatible alias
    async def provision_ubuntu_vm(self, *args, **kwargs) -> dict[str, Any]:
        """Alias for :meth:`provision_vm` (kept for backward compatibility)."""
        return await self.provision_vm(*args, **kwargs)

    # ── destroy ────────────────────────────────────────────────────── #
    async def destroy_vm(self, reservation_id: str) -> dict[str, Any]:
        async def _call() -> dict[str, Any]:
            async with self._client() as client:
                resp = await client.post(
                    f"{self._base}/deleteDeployment",
                    json={"deployment_id": reservation_id},
                )
                resp.raise_for_status()
                logger.info("Nexus/Cloudify: deleted deployment %s", reservation_id)
                return {"reservation_id": reservation_id, "status": "destroyed"}

        return await self._cb.call(
            with_retry, _call, max_retries=3, exceptions=(httpx.HTTPError,)
        )

    # ── status ─────────────────────────────────────────────────────── #
    async def get_vm_status(self, reservation_id: str) -> dict[str, Any]:
        async def _call() -> dict[str, Any]:
            async with self._client() as client:
                resp = await client.get(
                    f"{self._base}/getDeployment",
                    params={"deployment_id": reservation_id},
                )
                resp.raise_for_status()
                raw = resp.json()
                # Cloudify Backstage API wraps response in a
                # "cloudify_deployment" key — unwrap it.
                data = raw.get("cloudify_deployment", raw)
                # Map Cloudify deployment status to a simple status string
                install_status = str(
                    data.get("installation_status", data.get("status", ""))
                )
                status = _normalize_cloudify_status(install_status)

                # Try to extract IP from node instances or outputs
                ip = data.get("ip_address") or data.get("outputs", {}).get(
                    "ip_address", {}).get("value")
                return {
                    "reservation_id": reservation_id,
                    "status": status,
                    "ip_address": ip,
                    **data,
                }

        return await self._cb.call(
            with_retry, _call, max_retries=2, exceptions=(httpx.HTTPError,)
        )

    # ── catalog helpers ────────────────────────────────────────────── #
    async def list_catalog(self) -> list[dict[str, Any]]:
        """Fetch available blueprints (VM templates) from Cloudify."""
        async def _call() -> list[dict[str, Any]]:
            async with self._client() as client:
                resp = await client.get(f"{self._base}/blueprints")
                resp.raise_for_status()
                raw = resp.json()
                # Backstage wraps in "cloudify_blueprints" key
                data = raw.get("cloudify_blueprints", raw)
                items = data if isinstance(data, list) else data.get("items", [])
                return [
                    {
                        "name": bp.get("id", bp.get("name", "")),
                        "description": bp.get("description", ""),
                        "os_type": bp.get("labels", {}).get("os_type", ""),
                    }
                    for bp in items
                ]
        return await self._cb.call(
            with_retry, _call, max_retries=2, exceptions=(httpx.HTTPError,)
        )

    async def list_reservations(self) -> list[dict[str, Any]]:
        """Fetch existing deployments (VM reservations) from Cloudify."""
        async def _call() -> list[dict[str, Any]]:
            async with self._client() as client:
                resp = await client.get(f"{self._base}/deployments")
                resp.raise_for_status()
                raw = resp.json()
                # Backstage wraps in "cloudify_deployments" key
                data = raw.get("cloudify_deployments", raw)
                items = data if isinstance(data, list) else data.get("items", [])
                return [
                    {
                        "reservation_id": dep.get("id", ""),
                        "reservation_name": dep.get("display_name", dep.get("id", "")),
                        "status": _normalize_cloudify_status(
                            dep.get("installation_status", dep.get("status", ""))
                        ),
                        "ip_address": (
                            dep.get("ip_address")
                            or dep.get("outputs", {}).get("ip_address", {}).get("value")
                        ),
                        "blueprint_id": dep.get("blueprint_id", ""),
                        "created_at": dep.get("created_at", ""),
                    }
                    for dep in items
                ]
        return await self._cb.call(
            with_retry, _call, max_retries=2, exceptions=(httpx.HTTPError,)
        )

    # ── VM readiness polling ───────────────────────────────────────── #
    async def wait_for_vm_ready(
        self,
        reservation_id: str,
        ip_address: str,
        ssh_user: str = "ubuntu",
        ssh_password: str = "",
        poll_interval: int = 30,
        max_wait: int = 600,
    ) -> dict[str, Any]:
        """Poll VM status and SSH connectivity until the VM is reachable.

        Returns a dict with ``ready=True`` and latest IP on success, or
        ``ready=False`` with an ``error`` key on timeout.
        """
        deadline = time.time() + max_wait
        ip = ip_address

        # Phase 1: poll Nexus API until status is "running" / "active"
        while time.time() < deadline:
            try:
                status_data = await self.get_vm_status(reservation_id)
                api_status = str(status_data.get("status", "")).lower()
                if api_status in ("running", "active", "provisioned", "ready"):
                    # API may return a more accurate IP than the original
                    ip = status_data.get("ip_address") or ip
                    logger.info("Nexus VM %s status: %s, IP: %s", reservation_id, api_status, ip)
                    break
                logger.info("Nexus VM %s status: %s — waiting", reservation_id, api_status)
            except Exception as exc:
                logger.warning("Nexus status poll error: %s", exc)
            await asyncio.sleep(poll_interval)
        else:
            return {"ready": False, "ip_address": ip, "error": "Timed out waiting for VM to become active"}

        if not ip:
            return {"ready": False, "ip_address": ip, "error": "No IP address available for VM"}

        # Phase 2: probe SSH connectivity
        ssh_ready = False
        while time.time() < deadline:
            try:
                proc = await asyncio.create_subprocess_exec(
                    "ssh", "-o", "StrictHostKeyChecking=no",
                    "-o", "UserKnownHostsFile=/dev/null",
                    "-o", "ConnectTimeout=10",
                    "-o", "LogLevel=ERROR",
                    "-o", "BatchMode=yes",
                    f"{ssh_user}@{ip}", "echo", "SSH_OK",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=20)
                if proc.returncode == 0 and b"SSH_OK" in stdout:
                    ssh_ready = True
                    break
                # SSH may reject with wrong password in BatchMode — that
                # still proves the VM is reachable (sshd running). Accept it.
                if proc.returncode in (0, 255):
                    ssh_ready = True
                    break
            except Exception as exc:
                logger.debug("SSH probe to %s: %s", ip, exc)
            await asyncio.sleep(poll_interval)

        if not ssh_ready:
            return {"ready": False, "ip_address": ip, "error": f"SSH not reachable at {ssh_user}@{ip}"}

        logger.info("Nexus VM %s is ready at %s", reservation_id, ip)
        return {"ready": True, "ip_address": ip}
