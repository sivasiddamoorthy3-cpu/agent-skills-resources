from __future__ import annotations

import logging
import uuid
from typing import Optional, TYPE_CHECKING

from src.db.models import OnboardingSession
from src.db.repository import AuditRepository, SessionRepository
from src.session.state_machine import SessionState, SessionStateMachine

if TYPE_CHECKING:
    from src.events.bus import EventBus

logger = logging.getLogger(__name__)


class SessionManager:
    def __init__(
        self,
        session_repo: SessionRepository,
        audit_repo: AuditRepository,
        event_bus: Optional[EventBus] = None,
    ):
        self._sessions = session_repo
        self._audit = audit_repo
        self._event_bus = event_bus

    async def create_or_resume(
        self,
        employee_id: str,
        email: str,
        role: str,
        business_unit: str,
        team: Optional[str],
        created_by: str,
        dry_run: bool = False,
        force_new: bool = False,
    ) -> OnboardingSession:
        if not force_new:
            existing = await self._sessions.get_active_by_employee(employee_id)
            if existing:
                return existing

        if force_new:
            existing = await self._sessions.get_active_by_employee(employee_id)
            if existing:
                await self._sessions.archive(existing.id)

        session = OnboardingSession(
            employee_id=employee_id,
            email=email,
            role=role,
            business_unit=business_unit,
            team=team,
            status=SessionState.INITIATED.value,
            dry_run=dry_run,
            correlation_id=uuid.uuid4(),
            created_by=created_by,
        )
        created = await self._sessions.create(session)
        await self._log_transition(created, None, SessionState.INITIATED)
        return created

    async def transition(
        self,
        session_id: uuid.UUID,
        to_state: SessionState,
        actor: str = "system",
    ) -> OnboardingSession:
        session = await self._sessions.get_by_id(session_id)
        if not session:
            raise ValueError(f"Session {session_id} not found")

        from_state = SessionState(session.status)
        sm = SessionStateMachine(from_state)
        sm.transition(to_state)

        await self._sessions.update_status(session_id, to_state.value)
        updated = await self._sessions.get_by_id(session_id)

        await self._log_transition(updated, from_state, to_state, actor)

        # Emit state_change event (fire-and-forget per FR-020)
        await self._emit_state_change(updated, from_state, to_state, actor)

        return updated

    async def get(self, session_id: uuid.UUID) -> Optional[OnboardingSession]:
        return await self._sessions.get_by_id(session_id)

    async def list_all(
        self,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[OnboardingSession]:
        return await self._sessions.list_all(status=status, limit=limit, offset=offset)

    async def _log_transition(
        self,
        session: OnboardingSession,
        from_state: Optional[SessionState],
        to_state: SessionState,
        actor: str = "system",
    ) -> None:
        from src.db.models import AuditLog
        entry = AuditLog(
            session_id=session.id,
            action=f"state_transition:{to_state.value}",
            actor=actor,
            actor_type="system",
            target_resource=f"session:{session.id}",
            target_system="session",
            status="success",
            details={
                "from_state": from_state.value if from_state else None,
                "to_state": to_state.value,
            },
            correlation_id=session.correlation_id,
        )
        await self._audit.log(entry)

    async def _emit_state_change(
        self,
        session: OnboardingSession,
        from_state: Optional[SessionState],
        to_state: SessionState,
        actor: str = "system",
    ) -> None:
        """Emit a state_change event via the event bus (fire-and-forget)."""
        if not self._event_bus:
            return
        try:
            from src.events.models import EventType, OnboardingEvent

            event = OnboardingEvent(
                type=EventType.STATE_CHANGE,
                session_id=session.id,
                correlation_id=session.correlation_id,
                actor=actor,
                payload={
                    "from_state": from_state.value if from_state else None,
                    "to_state": to_state.value,
                    "session_id": str(session.id),
                    "employee_email": session.email,
                    "correlation_id": str(session.correlation_id),
                },
            )
            topic = f"session:{session.id}"
            await self._event_bus.emit(topic, event)
        except Exception:
            logger.warning("Failed to emit state_change event for session %s", session.id, exc_info=True)
