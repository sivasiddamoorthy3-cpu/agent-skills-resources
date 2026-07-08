"""Event models for real-time onboarding status updates.

Defines the core event types and data structures used by the event bus.
All entities here are *transient* (in-memory only) per data-model.md §1-2.
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field


class EventType(str, enum.Enum):
    """All event categories emitted by the system."""

    STATE_CHANGE = "state_change"
    TASK_COMPLETED = "task_completed"
    TASK_FAILED = "task_failed"
    CHECKLIST_UPDATE = "checklist_update"
    APPROVAL_REQUEST = "approval_request"
    APPROVAL_DECISION = "approval_decision"
    HEALTH_CHANGE = "health_change"
    AUDIT_ENTRY = "audit_entry"


class OnboardingEvent(BaseModel):
    """A single discrete status-change event."""

    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    type: EventType
    session_id: Optional[uuid.UUID] = None
    seq: int = 0  # assigned by EventBus before emission
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    correlation_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    actor: str = "system"
    payload: dict[str, Any] = Field(default_factory=dict)

    model_config = {"frozen": False}

    def to_ws_payload(self) -> dict[str, Any]:
        """Serialise for WebSocket / SSE delivery."""
        return {
            "id": str(self.id),
            "event_type": self.type.value,
            "session_id": str(self.session_id) if self.session_id else None,
            "seq": self.seq,
            "timestamp": self.timestamp.isoformat(),
            "correlation_id": str(self.correlation_id),
            "actor": self.actor,
            "payload": self.payload,
        }


class EventBatch(BaseModel):
    """A group of events delivered together within a 500ms batching window."""

    events: list[OnboardingEvent]
    batch_id: uuid.UUID = Field(default_factory=uuid.uuid4)

    @property
    def first_seq(self) -> int:
        return self.events[0].seq if self.events else 0

    @property
    def last_seq(self) -> int:
        return self.events[-1].seq if self.events else 0

    def to_ws_payload(self) -> dict[str, Any]:
        """Serialise for WebSocket / SSE delivery."""
        return {
            "type": "event_batch",
            "batch_id": str(self.batch_id),
            "first_seq": self.first_seq,
            "last_seq": self.last_seq,
            "events": [e.to_ws_payload() for e in self.events],
        }
