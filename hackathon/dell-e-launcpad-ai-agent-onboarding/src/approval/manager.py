from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, TYPE_CHECKING

from src.db.models import ApprovalRequest, AuditLog
from src.db.repository import ApprovalRepository, AuditRepository
from src.policy.engine import AccessGrant

if TYPE_CHECKING:
    from src.events.bus import EventBus

logger = logging.getLogger(__name__)


SLA_HOURS = 4


class ApprovalManager:
    def __init__(
        self,
        approval_repo: ApprovalRepository,
        audit_repo: AuditRepository,
        event_bus: Optional[EventBus] = None,
    ):
        self._approvals = approval_repo
        self._audit = audit_repo
        self._event_bus = event_bus

    async def create_request(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        grant: AccessGrant,
        approver_email: str,
    ) -> ApprovalRequest:
        expires_at = datetime.now(timezone.utc) + timedelta(hours=SLA_HOURS)
        request = ApprovalRequest(
            session_id=session_id,
            resource_type=grant.resource_type,
            resource_id=grant.resource_id,
            access_level=grant.access_level,
            justification=grant.justification,
            approver_email=approver_email,
            escalation_level=1,
            status="pending",
            expires_at=expires_at,
        )
        created = await self._approvals.create(request)
        await self._audit.log(AuditLog(
            session_id=session_id,
            action="approval_request_created",
            actor="approval-manager",
            actor_type="agent",
            target_resource=grant.resource_id,
            target_system="approval",
            status="success",
            details={
                "approval_request_id": str(created.id),
                "approver_email": approver_email,
                "expires_at": expires_at.isoformat(),
            },
            correlation_id=correlation_id,
        ))
        await self._emit_approval_event(
            "approval_request", session_id, correlation_id, created, approver_email
        )
        return created

    async def approve(
        self,
        request_id: uuid.UUID,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        actor: str,
        note: Optional[str] = None,
    ) -> None:
        await self._approvals.decide(request_id, "approved", note)
        await self._audit.log(AuditLog(
            session_id=session_id,
            action="approval_decision",
            actor=actor,
            actor_type="manager",
            target_resource=str(request_id),
            target_system="approval",
            status="success",
            details={"decision": "approved", "note": note},
            correlation_id=correlation_id,
        ))
        await self._emit_decision_event(
            session_id, correlation_id, request_id, "approved", actor, note
        )

    async def reject(
        self,
        request_id: uuid.UUID,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        actor: str,
        note: Optional[str] = None,
    ) -> None:
        await self._approvals.decide(request_id, "rejected", note)
        await self._audit.log(AuditLog(
            session_id=session_id,
            action="approval_decision",
            actor=actor,
            actor_type="manager",
            target_resource=str(request_id),
            target_system="approval",
            status="success",
            details={"decision": "rejected", "note": note},
            correlation_id=correlation_id,
        ))
        await self._emit_decision_event(
            session_id, correlation_id, request_id, "rejected", actor, note
        )

    async def get_pending_for_session(
        self, session_id: uuid.UUID
    ) -> list[ApprovalRequest]:
        return await self._approvals.get_pending_by_session(session_id)

    async def get_pending_for_approver(
        self, approver_email: str
    ) -> list[ApprovalRequest]:
        return await self._approvals.get_pending_by_approver(approver_email)

    async def all_approved(self, session_id: uuid.UUID) -> bool:
        pending = await self._approvals.get_pending_by_session(session_id)
        return len(pending) == 0

    async def _emit_approval_event(
        self,
        event_name: str,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        request: ApprovalRequest,
        approver_email: str,
    ) -> None:
        """Emit an approval_request event (fire-and-forget)."""
        if not self._event_bus:
            return
        try:
            from src.events.models import EventType, OnboardingEvent

            event = OnboardingEvent(
                type=EventType.APPROVAL_REQUEST,
                session_id=session_id,
                correlation_id=correlation_id,
                actor="approval-manager",
                payload={
                    "email_event_type": "approval_request_created",
                    "approval_id": str(request.id),
                    "approval_request_id": str(request.id),
                    "session_id": str(session_id),
                    "resource_type": request.resource_type,
                    "resource_id": request.resource_id,
                    "access_level": request.access_level,
                    "justification": request.justification or "",
                    "approver_email": approver_email,
                    "escalation_level": request.escalation_level,
                    "expires_at": request.expires_at.isoformat() if request.expires_at else None,
                    "sla_deadline": request.expires_at.isoformat() if request.expires_at else None,
                },
            )
            # Emit to both the session topic and the approver topic
            await self._event_bus.emit(f"session:{session_id}", event)
            await self._event_bus.emit(f"approvals:{approver_email}", event)
        except Exception:
            logger.warning("Failed to emit approval_request event", exc_info=True)

    async def _emit_decision_event(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        request_id: uuid.UUID,
        decision: str,
        actor: str,
        note: Optional[str] = None,
    ) -> None:
        """Emit an approval_decision event (fire-and-forget)."""
        if not self._event_bus:
            return
        try:
            from src.events.models import EventType, OnboardingEvent

            event = OnboardingEvent(
                type=EventType.APPROVAL_DECISION,
                session_id=session_id,
                correlation_id=correlation_id,
                actor=actor,
                payload={
                    "approval_id": str(request_id),
                    "session_id": str(session_id),
                    "decision": decision,
                    "decided_by": actor,
                    "reason": note,
                },
            )
            await self._event_bus.emit(f"session:{session_id}", event)
        except Exception:
            logger.warning("Failed to emit approval_decision event", exc_info=True)
