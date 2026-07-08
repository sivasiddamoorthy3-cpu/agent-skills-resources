from __future__ import annotations

import logging
import uuid
from typing import Any, Optional, TYPE_CHECKING

from src.db.models import AuditLog
from src.db.repository import AuditRepository

if TYPE_CHECKING:
    from src.events.bus import EventBus

logger = logging.getLogger(__name__)


class AuditLogger:
    def __init__(self, audit_repo: AuditRepository, event_bus: Optional[EventBus] = None):
        self._repo = audit_repo
        self._event_bus = event_bus

    async def log(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        action: str,
        actor: str,
        actor_type: str,
        target_resource: str,
        target_system: str,
        status: str,
        details: Optional[dict[str, Any]] = None,
        rollback_ref: Optional[int] = None,
    ) -> AuditLog:
        entry = AuditLog(
            session_id=session_id,
            action=action,
            actor=actor,
            actor_type=actor_type,
            target_resource=target_resource,
            target_system=target_system,
            status=status,
            details=details,
            rollback_ref=rollback_ref,
            correlation_id=correlation_id,
        )
        result = await self._repo.log(entry)

        # Emit audit_entry event (fire-and-forget)
        await self._emit_audit_event(result, session_id, correlation_id)

        return result

    async def get_session_log(self, session_id: uuid.UUID) -> list[AuditLog]:
        return await self._repo.get_by_session(session_id)

    async def get_by_correlation(self, correlation_id: uuid.UUID) -> list[AuditLog]:
        return await self._repo.get_by_correlation(correlation_id)

    async def _emit_audit_event(
        self,
        entry: AuditLog,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
    ) -> None:
        """Emit an audit_entry event via the event bus (fire-and-forget)."""
        if not self._event_bus:
            return
        try:
            from src.events.models import EventType, OnboardingEvent

            event = OnboardingEvent(
                type=EventType.AUDIT_ENTRY,
                session_id=session_id,
                correlation_id=correlation_id,
                actor=entry.actor,
                payload={
                    "audit_id": str(entry.id) if entry.id else None,
                    "session_id": str(session_id),
                    "action": entry.action,
                    "actor": entry.actor,
                    "target_resource": entry.target_resource,
                    "status": entry.status,
                    "correlation_id": str(correlation_id),
                },
            )
            await self._event_bus.emit("system:audit", event)
        except Exception:
            logger.warning("Failed to emit audit_entry event", exc_info=True)
