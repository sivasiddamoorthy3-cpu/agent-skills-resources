from __future__ import annotations

import asyncio
import logging
import re
import uuid
from typing import Optional, TYPE_CHECKING

import httpx

from src.db.repository import ChecklistRepository

if TYPE_CHECKING:
    from src.events.bus import EventBus

logger = logging.getLogger(__name__)


class ChecklistVerifier:
    def __init__(self, checklist_repo: ChecklistRepository, event_bus: Optional[EventBus] = None):
        self._checklist = checklist_repo
        self._event_bus = event_bus

    async def verify_all_auto(self, session_id: uuid.UUID, context: dict) -> list[dict]:
        items = await self._checklist.get_by_session(session_id)
        results = []
        total = len(items)
        completed = sum(1 for i in items if i.status == "completed")
        for item in items:
            if item.is_auto_verifiable and item.status == "pending":
                verified = await self._verify_item(item.item_name, context)
                if verified:
                    await self._checklist.complete_item(item.id, "agent")
                    completed += 1
                    results.append({"item_id": item.id, "item_name": item.item_name, "verified": True})
                    # Emit checklist_update event
                    await self._emit_checklist_event(
                        session_id, item, "completed",
                        (completed / total * 100) if total else 0,
                    )
        return results

    async def _verify_item(self, item_name: str, context: dict) -> bool:
        name_lower = item_name.lower()
        if "ssh" in name_lower and "vm" in name_lower:
            return await self._verify_ssh(context.get("vm_ip"), context.get("ssh_user", "ubuntu"))
        if "first commit" in name_lower:
            return await self._verify_github_commit(
                context.get("github_username"), context.get("repos", [])
            )
        if "teams" in name_lower and "channel" in name_lower:
            return context.get("teams_provisioned", False)
        if "sso" in name_lower:
            return context.get("iam_provisioned", False)
        if "github" in name_lower and "clone" in name_lower:
            return context.get("github_provisioned", False)
        return False

    async def _verify_ssh(self, vm_ip: Optional[str], ssh_user: str) -> bool:
        if not vm_ip:
            return False
        # Validate inputs to prevent command injection
        if not re.match(r"^[\d.a-fA-F:]+$", vm_ip):
            logger.warning("SSH verification: invalid vm_ip %r", vm_ip)
            return False
        if not re.match(r"^[a-zA-Z_][a-zA-Z0-9_-]*$", ssh_user):
            logger.warning("SSH verification: invalid ssh_user %r", ssh_user)
            return False
        try:
            proc = await asyncio.create_subprocess_exec(
                "ssh", "-o", "StrictHostKeyChecking=no",
                "-o", "ConnectTimeout=5",
                "-o", "BatchMode=yes",
                f"{ssh_user}@{vm_ip}", "echo ok",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=10)
            return proc.returncode == 0 and b"ok" in stdout
        except Exception as exc:
            logger.debug("SSH verification failed for %s: %s", vm_ip, exc)
            return False

    async def _verify_github_commit(
        self, github_username: Optional[str], repos: list[str]
    ) -> bool:
        if not github_username or not repos:
            return False
        try:
            async with httpx.AsyncClient() as client:
                for repo in repos:
                    resp = await client.get(
                        f"https://api.github.com/repos/{repo}/commits",
                        params={"author": github_username, "per_page": 1},
                        timeout=10,
                    )
                    if resp.status_code == 200 and resp.json():
                        return True
        except Exception as exc:
            logger.debug("GitHub commit verification failed: %s", exc)
        return False

    async def _emit_checklist_event(
        self,
        session_id: uuid.UUID,
        item,
        new_status: str,
        completion_percentage: float,
    ) -> None:
        """Emit a checklist_update event via the event bus (fire-and-forget)."""
        if not self._event_bus:
            return
        try:
            from src.events.models import EventType, OnboardingEvent

            event = OnboardingEvent(
                type=EventType.CHECKLIST_UPDATE,
                session_id=session_id,
                actor="system",
                payload={
                    "item_id": str(item.id),
                    "item_name": item.item_name,
                    "category": getattr(item, "category", ""),
                    "new_status": new_status,
                    "verified_by": "system",
                    "completion_percentage": round(completion_percentage, 1),
                    "session_id": str(session_id),
                },
            )
            await self._event_bus.emit(f"session:{session_id}", event)
        except Exception:
            logger.warning("Failed to emit checklist_update event", exc_info=True)
