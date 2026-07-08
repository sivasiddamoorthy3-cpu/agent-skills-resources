"""Background VM provisioning via browser automation (NexusBrowserTool).

Since the Nexus Cloudify REST API does not support write operations with
a Bearer token alone (returns 'User unauthorized'), this module drives
the NexusBrowserTool Playwright browser automation to create VM
reservations through the actual Nexus web UI.

The provisioning runs as a background asyncio task.  The caller starts it
via ``start_provision()``, then polls ``get_provision_session()`` for
progress updates.  This mirrors the pattern used by
``nexus_login_session.py`` for Okta SSO login tracking.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


# ── Provision session state ──────────────────────────────────────── #


@dataclass
class ProvisionSession:
    """Tracks a background VM provisioning attempt."""

    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: str = "starting"
    # Statuses:
    #   starting        - session created, browser launching
    #   logging_in      - performing Okta SSO login
    #   mfa_required    - waiting for MFA approval
    #   navigating      - navigating to catalog / selecting image
    #   filling_form    - filling reservation form
    #   submitting      - form submitted, waiting for provisioning
    #   success         - reservation created successfully
    #   error           - provisioning failed
    mfa_number: str = ""
    mfa_type: str = "authenticator"
    reservation_name: str = ""
    ip_address: str = ""
    machine_name: str = ""
    image: str = ""
    location: str = ""
    message: str = ""
    error_message: str = ""
    screenshot_path: str = ""
    created_at: float = field(default_factory=time.time)
    _task: asyncio.Task | None = field(default=None, repr=False)


# In-memory store of active provisioning sessions (keyed by session_id)
_sessions: dict[str, ProvisionSession] = {}


def get_provision_session(session_id: str) -> ProvisionSession | None:
    """Retrieve a provisioning session by ID."""
    return _sessions.get(session_id)


def cleanup_old_sessions(max_age: int = 3600) -> None:
    """Remove sessions older than max_age seconds (default 1 hour)."""
    cutoff = time.time() - max_age
    stale = [sid for sid, s in _sessions.items() if s.created_at < cutoff]
    for sid in stale:
        _sessions.pop(sid, None)


# ── Start provisioning ───────────────────────────────────────────── #


async def start_provision(
    username: str,
    password: str,
    reservation_name: str,
    group_name: str,
    location: str,
    description: str = "",
    machine_name: str = "",
    image_name: str = "",
    owner_email: str = "",
) -> ProvisionSession:
    """Start a new background VM provisioning session.

    Returns the ProvisionSession immediately; the caller polls via
    ``get_provision_session(session_id)`` to track progress.
    """
    cleanup_old_sessions()

    session = ProvisionSession(
        reservation_name=reservation_name,
        image=image_name,
        location=location,
        machine_name=machine_name,
    )
    _sessions[session.session_id] = session

    session._task = asyncio.create_task(
        _run_provision(
            session, username, password,
            reservation_name, group_name, location,
            description, machine_name, image_name, owner_email,
        )
    )
    return session


# ── Background provisioning task ─────────────────────────────────── #


async def _run_provision(
    session: ProvisionSession,
    username: str,
    password: str,
    reservation_name: str,
    group_name: str,
    location: str,
    description: str,
    machine_name: str,
    image_name: str,
    owner_email: str,
) -> None:
    """Execute the full browser-based provisioning flow."""
    try:
        from src.tools.nexus_browser import NexusBrowserTool, NexusReservationRequest

        # Defensive check: ensure Chromium binary actually exists
        from src.api.nexus_login_session import _check_playwright_chromium
        _check_playwright_chromium()

        session.status = "logging_in"
        session.message = "Starting browser automation..."

        # Create tool instance and inject credentials
        tool = NexusBrowserTool()
        tool.USERNAME = username
        tool.PASSWORD = password

        # Wire up the status hook so we get progress updates
        def _on_status(info: dict) -> None:
            status = info.get("status", "")
            if status == "mfa_required":
                session.status = "mfa_required"
                session.mfa_number = info.get("mfa_number", "")
                session.message = "MFA approval required"
            elif status == "logged_in":
                session.status = "navigating"
                session.message = "Logged in — navigating to catalog..."
            elif status == "navigating_catalog":
                session.status = "navigating"
                session.message = "Navigating to catalog..."
            elif status == "selecting_image":
                session.status = "navigating"
                session.message = f"Selecting image: {info.get('image', image_name)}..."
            elif status == "filling_form":
                session.status = "filling_form"
                session.message = "Filling reservation form..."
            elif status == "submitting":
                session.status = "submitting"
                session.message = "Submitting reservation — waiting for provisioning..."
            elif status == "waiting_provisioning":
                session.status = "submitting"
                session.message = "Reservation submitted — waiting for VM to provision (5-10 min)..."

        tool._status_hook = _on_status

        # Build request
        req = NexusReservationRequest(
            reservation_name=reservation_name,
            group_name=group_name,
            location=location,
            description=description or f"VM for {owner_email} - provisioned via LaunchPad",
            machine_name=machine_name,
            image_name=image_name,
            owner_email=owner_email,
        )

        logger.info(
            "Starting browser provisioning for '%s' (session %s)",
            reservation_name, session.session_id,
        )
        result = await tool.create_reservation(req)

        if result.success:
            session.status = "success"
            session.reservation_name = result.reservation_name or reservation_name
            session.ip_address = result.ip_address or ""
            session.machine_name = result.machine_name or machine_name
            session.image = result.image or image_name
            session.location = result.location or location
            session.message = result.message
            session.screenshot_path = result.screenshot_path or ""
            logger.info(
                "Provisioning succeeded: %s  IP=%s",
                session.reservation_name, session.ip_address,
            )

            # Persist to local VM registry so it survives server restarts
            try:
                from src.api.vm_registry import save_vm
                save_vm(
                    reservation_id=session.reservation_name,
                    reservation_name=session.reservation_name,
                    status="running" if session.ip_address else "provisioning",
                    ip_address=session.ip_address,
                    machine_name=session.machine_name,
                    image=session.image,
                    location=session.location,
                    owner_email=owner_email,
                )
                logger.info("Saved VM '%s' to local registry", session.reservation_name)
            except Exception as reg_exc:
                logger.warning("Failed to save VM to registry: %s", reg_exc)
        else:
            session.status = "error"
            session.error_message = result.message
            session.screenshot_path = result.screenshot_path or ""
            logger.error("Provisioning failed: %s", result.message)

    except Exception as exc:
        logger.error("Provisioning session error: %s", exc, exc_info=True)
        session.status = "error"
        session.error_message = str(exc)[:500]
