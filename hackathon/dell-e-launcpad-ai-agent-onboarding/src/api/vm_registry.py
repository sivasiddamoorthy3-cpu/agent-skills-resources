"""Persistent local registry for VMs provisioned via browser automation.

The Nexus Cloudify REST API returns empty/stub data for both read and
write operations, so we cannot rely on it for status or listing.  This
module stores VM info in a JSON file so that provisioned VMs survive
server restarts and are visible in the UI.

Thread-safe: all writes go through a file-level lock.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_REGISTRY_FILE = Path(
    os.getenv(
        "VM_REGISTRY_FILE",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "vm_registry.json"),
    )
)

_lock = threading.Lock()


# ── Data access ────────────────────────────────────────────────── #


def _read_all() -> list[dict[str, Any]]:
    """Read all VMs from the registry file."""
    if not _REGISTRY_FILE.exists():
        return []
    try:
        data = json.loads(_REGISTRY_FILE.read_text())
        if isinstance(data, list):
            return data
        return data.get("vms", [])
    except Exception as exc:
        logger.warning("Failed to read VM registry: %s", exc)
        return []


def _write_all(vms: list[dict[str, Any]]) -> None:
    """Write all VMs to the registry file (atomically)."""
    _REGISTRY_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = _REGISTRY_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(vms, indent=2, default=str))
    tmp.rename(_REGISTRY_FILE)


def list_vms() -> list[dict[str, Any]]:
    """Return all registered VMs."""
    with _lock:
        return _read_all()


def get_vm(reservation_id: str) -> dict[str, Any] | None:
    """Find a VM by reservation_id or reservation_name."""
    with _lock:
        for vm in _read_all():
            if vm.get("reservation_id") == reservation_id:
                return vm
            if vm.get("reservation_name") == reservation_id:
                return vm
    return None


def save_vm(
    reservation_id: str,
    reservation_name: str = "",
    status: str = "provisioning",
    ip_address: str = "",
    machine_name: str = "",
    image: str = "",
    location: str = "",
    owner_email: str = "",
    ssh_user: str = "",
    ssh_password: str = "",
    **extra: Any,
) -> dict[str, Any]:
    """Add or update a VM in the registry.  Returns the VM dict."""
    with _lock:
        vms = _read_all()
        # Find existing entry
        existing = None
        for vm in vms:
            if vm.get("reservation_id") == reservation_id or (
                reservation_name and vm.get("reservation_name") == reservation_name
            ):
                existing = vm
                break

        entry = existing or {}
        entry.update({
            "reservation_id": reservation_id or entry.get("reservation_id", ""),
            "reservation_name": reservation_name or entry.get("reservation_name", ""),
            "status": status,
            "ip_address": ip_address or entry.get("ip_address", ""),
            "machine_name": machine_name or entry.get("machine_name", ""),
            "image": image or entry.get("image", ""),
            "location": location or entry.get("location", ""),
            "owner_email": owner_email or entry.get("owner_email", ""),
            "ssh_user": ssh_user or entry.get("ssh_user", ""),
            "ssh_password": ssh_password or entry.get("ssh_password", ""),
            "updated_at": time.time(),
            **{k: v for k, v in extra.items() if v},
        })
        if "created_at" not in entry:
            entry["created_at"] = time.time()

        if existing is None:
            vms.append(entry)

        _write_all(vms)
        return entry


def update_vm_status(reservation_id: str, status: str, **fields: Any) -> dict[str, Any] | None:
    """Update a VM's status and optional extra fields. Returns updated VM or None."""
    with _lock:
        vms = _read_all()
        for vm in vms:
            if vm.get("reservation_id") == reservation_id or vm.get("reservation_name") == reservation_id:
                vm["status"] = status
                vm["updated_at"] = time.time()
                for k, v in fields.items():
                    if v is not None:
                        vm[k] = v
                _write_all(vms)
                return vm
    return None


def delete_vm(reservation_id: str) -> bool:
    """Remove a VM from the registry. Returns True if found and removed."""
    with _lock:
        vms = _read_all()
        before = len(vms)
        vms = [
            vm for vm in vms
            if vm.get("reservation_id") != reservation_id
            and vm.get("reservation_name") != reservation_id
        ]
        if len(vms) < before:
            _write_all(vms)
            return True
    return False


# ── SSH probe for live status ──────────────────────────────────── #


async def probe_vm_ssh(ip_address: str, ssh_user: str = "root", timeout: int = 10) -> bool:
    """Return True if the VM is reachable via SSH."""
    if not ip_address:
        return False
    try:
        proc = await asyncio.create_subprocess_exec(
            "ssh",
            "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null",
            "-o", f"ConnectTimeout={timeout}",
            "-o", "LogLevel=ERROR",
            "-o", "BatchMode=yes",
            f"{ssh_user}@{ip_address}", "echo", "SSH_OK",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout + 5)
        # Return code 0 = full success, 255 = auth rejected but sshd is up
        if proc.returncode in (0, 255):
            return True
        if b"SSH_OK" in (stdout or b""):
            return True
    except Exception:
        pass
    return False
