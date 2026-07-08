from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional, TYPE_CHECKING

from src.db.models import AuditLog
from src.db.repository import ApprovalRepository, AuditRepository

if TYPE_CHECKING:
    from src.events.bus import EventBus

logger = logging.getLogger(__name__)

ESCALATION_CONFIG = {
    1: {"hours": 4, "next_level": 2},
    2: {"hours": 8, "next_level": 3},
    3: {"hours": 8, "next_level": None},
}


class EscalationService:
    def __init__(
        self,
        approval_repo: ApprovalRepository,
        audit_repo: AuditRepository,
        skip_level_manager_email: Optional[str] = None,
        it_lead_email: Optional[str] = None,
        it_security_email: Optional[str] = None,
        event_bus: Optional[EventBus] = None,
    ):
        self._approvals = approval_repo
        self._audit = audit_repo
        self._skip_level = skip_level_manager_email
        self._it_lead = it_lead_email
        self._it_security = it_security_email
        self._event_bus = event_bus

    async def check_and_escalate(self) -> list[dict]:
        breached = await self._approvals.get_sla_breached()
        results = []
        for request in breached:
            result = await self._escalate(request.id, request.session_id, request.escalation_level, request)
            results.append(result)
        return results

    async def _escalate(
        self,
        request_id: uuid.UUID,
        session_id: uuid.UUID,
        current_level: int,
        request=None,
    ) -> dict:
        next_level = ESCALATION_CONFIG.get(current_level, {}).get("next_level")

        if next_level is None:
            await self._approvals.decide(request_id, "expired")
            await self._audit.log(AuditLog(
                session_id=session_id,
                action="approval_expired",
                actor="escalation-service",
                actor_type="system",
                target_resource=str(request_id),
                target_system="approval",
                status="failed",
                details={"reason": "max escalation level reached, approval expired"},
                correlation_id=uuid.uuid4(),
            ))
            logger.warning("Approval %s expired after max escalation", request_id)

            # Feature 004: Emit approval_expired event for email notifications
            await self._emit_expiration_event(request_id, session_id, request)

            return {"request_id": str(request_id), "action": "expired"}

        new_approver = self._get_escalation_approver(next_level)
        previous_approver = request.approver_email if request else "unknown"
        await self._approvals.escalate(request_id, next_level, new_approver)
        correlation_id = uuid.uuid4()
        await self._audit.log(AuditLog(
            session_id=session_id,
            action="approval_escalated",
            actor="escalation-service",
            actor_type="system",
            target_resource=str(request_id),
            target_system="approval",
            status="success",
            details={
                "from_level": current_level,
                "to_level": next_level,
                "new_approver": new_approver,
            },
            correlation_id=correlation_id,
        ))
        logger.info(
            "Escalated approval %s from level %d to %d → %s",
            request_id, current_level, next_level, new_approver,
        )

        # Feature 004: Emit approval_escalated event for email notifications
        await self._emit_escalation_event(
            request_id, session_id, correlation_id,
            current_level, next_level, new_approver, previous_approver, request,
        )

        return {
            "request_id": str(request_id),
            "action": "escalated",
            "to_level": next_level,
            "new_approver": new_approver,
        }

    def _get_escalation_approver(self, level: int) -> str:
        if level == 2:
            return self._skip_level or self._it_lead or "it-lead@example.com"
        if level == 3:
            return self._it_security or "it-security@example.com"
        return "it-ops@example.com"

    # ── Feature 004: Event Emission ──────────────────────────────

    async def _emit_escalation_event(
        self,
        request_id: uuid.UUID,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        from_level: int,
        to_level: int,
        new_approver: str,
        previous_approver: str,
        request=None,
    ) -> None:
        if not self._event_bus:
            return
        try:
            from src.events.models import EventType, OnboardingEvent

            hours_pending = 0
            if request and request.created_at:
                delta = datetime.now(timezone.utc) - request.created_at.replace(tzinfo=timezone.utc)
                hours_pending = round(delta.total_seconds() / 3600, 1)

            event = OnboardingEvent(
                type=EventType.APPROVAL_REQUEST,
                session_id=session_id,
                correlation_id=correlation_id,
                actor="escalation-service",
                payload={
                    "email_event_type": "approval_escalated",
                    "approval_request_id": str(request_id),
                    "session_id": str(session_id),
                    "escalation_level": to_level,
                    "new_approver_email": new_approver,
                    "previous_approver": previous_approver,
                    "original_approver": previous_approver if from_level == 1 else "",
                    "hours_pending": hours_pending,
                    "resource_type": request.resource_type if request else "",
                    "resource_id": request.resource_id if request else "",
                    "access_level": request.access_level if request else "",
                    "new_hire_name": "",
                    "sla_deadline": request.expires_at.isoformat() if request and request.expires_at else "",
                },
            )
            await self._event_bus.emit(f"session:{session_id}", event)
        except Exception:
            logger.warning("Failed to emit approval_escalated event", exc_info=True)

    async def _emit_expiration_event(
        self,
        request_id: uuid.UUID,
        session_id: uuid.UUID,
        request=None,
    ) -> None:
        if not self._event_bus:
            return
        try:
            from src.events.models import EventType, OnboardingEvent

            total_hours = 0
            if request and request.created_at:
                delta = datetime.now(timezone.utc) - request.created_at.replace(tzinfo=timezone.utc)
                total_hours = round(delta.total_seconds() / 3600, 1)

            # Notify original approver, new hire, and IT admin
            recipients = [request.approver_email] if request else []
            if self._it_security:
                recipients.append(self._it_security)

            event = OnboardingEvent(
                type=EventType.APPROVAL_REQUEST,
                session_id=session_id,
                correlation_id=uuid.uuid4(),
                actor="escalation-service",
                payload={
                    "email_event_type": "approval_expired",
                    "approval_request_id": str(request_id),
                    "session_id": str(session_id),
                    "recipients": recipients,
                    "total_hours_pending": total_hours,
                    "resource_type": request.resource_type if request else "",
                    "resource_id": request.resource_id if request else "",
                    "new_hire_name": "",
                    "escalation_history": [],
                },
            )
            await self._event_bus.emit(f"session:{session_id}", event)
        except Exception:
            logger.warning("Failed to emit approval_expired event", exc_info=True)
