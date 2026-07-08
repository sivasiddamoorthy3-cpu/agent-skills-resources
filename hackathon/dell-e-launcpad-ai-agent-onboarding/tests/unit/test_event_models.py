"""T030 -- Unit tests for event models (OnboardingEvent, EventBatch, EventType)."""
import uuid
from datetime import datetime, timezone

import pytest

from src.events.models import EventBatch, EventType, OnboardingEvent


# ---------------------------------------------------------------------------
# EventType enum
# ---------------------------------------------------------------------------


class TestEventType:
    """EventType enum has exactly 8 members with the expected values."""

    def test_enum_count(self):
        assert len(EventType) == 8

    @pytest.mark.parametrize(
        "member, value",
        [
            (EventType.STATE_CHANGE, "state_change"),
            (EventType.TASK_COMPLETED, "task_completed"),
            (EventType.TASK_FAILED, "task_failed"),
            (EventType.CHECKLIST_UPDATE, "checklist_update"),
            (EventType.APPROVAL_REQUEST, "approval_request"),
            (EventType.APPROVAL_DECISION, "approval_decision"),
            (EventType.HEALTH_CHANGE, "health_change"),
            (EventType.AUDIT_ENTRY, "audit_entry"),
        ],
    )
    def test_member_value(self, member, value):
        assert member.value == value

    def test_string_coercion(self):
        """EventType is a str enum, so it can be compared to a raw string."""
        assert EventType.STATE_CHANGE == "state_change"


# ---------------------------------------------------------------------------
# OnboardingEvent
# ---------------------------------------------------------------------------


class TestOnboardingEvent:
    """OnboardingEvent creation, defaults, and serialisation."""

    def test_defaults_auto_generated(self):
        evt = OnboardingEvent(type=EventType.STATE_CHANGE)
        assert isinstance(evt.id, uuid.UUID)
        assert isinstance(evt.correlation_id, uuid.UUID)
        assert isinstance(evt.timestamp, datetime)
        assert evt.seq == 0
        assert evt.actor == "system"
        assert evt.session_id is None
        assert evt.payload == {}

    def test_unique_ids_across_instances(self):
        a = OnboardingEvent(type=EventType.STATE_CHANGE)
        b = OnboardingEvent(type=EventType.STATE_CHANGE)
        assert a.id != b.id
        assert a.correlation_id != b.correlation_id

    def test_explicit_fields_honoured(self):
        sid = uuid.uuid4()
        cid = uuid.uuid4()
        evt = OnboardingEvent(
            type=EventType.TASK_COMPLETED,
            session_id=sid,
            seq=42,
            correlation_id=cid,
            actor="admin",
            payload={"task": "setup_email"},
        )
        assert evt.type == EventType.TASK_COMPLETED
        assert evt.session_id == sid
        assert evt.seq == 42
        assert evt.correlation_id == cid
        assert evt.actor == "admin"
        assert evt.payload == {"task": "setup_email"}

    @pytest.mark.parametrize("etype", list(EventType))
    def test_serialization_roundtrip_all_types(self, etype):
        """to_ws_payload works for every EventType."""
        evt = OnboardingEvent(type=etype)
        payload = evt.to_ws_payload()
        assert payload["event_type"] == etype.value
        assert payload["id"] == str(evt.id)

    def test_to_ws_payload_structure(self):
        sid = uuid.uuid4()
        evt = OnboardingEvent(
            type=EventType.HEALTH_CHANGE,
            session_id=sid,
            seq=7,
            actor="monitor",
            payload={"cpu": 85},
        )
        ws = evt.to_ws_payload()
        assert set(ws.keys()) == {
            "id",
            "event_type",
            "session_id",
            "seq",
            "timestamp",
            "correlation_id",
            "actor",
            "payload",
        }
        assert ws["session_id"] == str(sid)
        assert ws["seq"] == 7
        assert ws["actor"] == "monitor"
        assert ws["payload"] == {"cpu": 85}
        # timestamp is ISO-format string
        datetime.fromisoformat(ws["timestamp"])

    def test_to_ws_payload_none_session(self):
        evt = OnboardingEvent(type=EventType.AUDIT_ENTRY)
        ws = evt.to_ws_payload()
        assert ws["session_id"] is None

    def test_model_not_frozen(self):
        """seq is reassigned by the EventBus before emission."""
        evt = OnboardingEvent(type=EventType.STATE_CHANGE, seq=0)
        evt.seq = 5
        assert evt.seq == 5


# ---------------------------------------------------------------------------
# EventBatch
# ---------------------------------------------------------------------------


class TestEventBatch:
    """EventBatch creation, computed properties, serialisation."""

    @staticmethod
    def _make_events(n: int) -> list[OnboardingEvent]:
        return [
            OnboardingEvent(type=EventType.CHECKLIST_UPDATE, seq=i + 1)
            for i in range(n)
        ]

    def test_batch_creation(self):
        events = self._make_events(3)
        batch = EventBatch(events=events)
        assert len(batch.events) == 3
        assert isinstance(batch.batch_id, uuid.UUID)

    def test_first_seq_and_last_seq(self):
        events = self._make_events(5)
        batch = EventBatch(events=events)
        assert batch.first_seq == 1
        assert batch.last_seq == 5

    def test_first_seq_last_seq_single_event(self):
        events = self._make_events(1)
        batch = EventBatch(events=events)
        assert batch.first_seq == 1
        assert batch.last_seq == 1

    def test_empty_batch_seq_defaults(self):
        batch = EventBatch(events=[])
        assert batch.first_seq == 0
        assert batch.last_seq == 0

    def test_to_ws_payload_structure(self):
        events = self._make_events(3)
        batch = EventBatch(events=events)
        ws = batch.to_ws_payload()
        assert ws["type"] == "event_batch"
        assert ws["batch_id"] == str(batch.batch_id)
        assert ws["first_seq"] == 1
        assert ws["last_seq"] == 3
        assert len(ws["events"]) == 3
        # Each inner event should also be a dict from to_ws_payload
        for inner in ws["events"]:
            assert "event_type" in inner
            assert "id" in inner
