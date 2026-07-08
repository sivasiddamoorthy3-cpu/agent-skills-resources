"""T031, T067 -- Unit tests for the async EventBus (pub/sub, sequencing, overflow, non-fatality)."""
import asyncio
import logging
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import src.events.config as cfg
from src.events.bus import EventBus
from src.events.models import EventType, OnboardingEvent


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def reset_settings():
    """Reset the realtime-settings singleton so each test gets fresh defaults."""
    cfg._settings = None
    yield
    cfg._settings = None


@pytest.fixture
def bus() -> EventBus:
    return EventBus()


def _event(
    session_id: uuid.UUID | None = None,
    etype: EventType = EventType.STATE_CHANGE,
    payload: dict | None = None,
) -> OnboardingEvent:
    return OnboardingEvent(
        type=etype,
        session_id=session_id,
        payload=payload or {},
    )


# ---------------------------------------------------------------------------
# Basic pub/sub
# ---------------------------------------------------------------------------


class TestEmitSubscribe:
    async def test_subscribe_and_receive(self, bus):
        sid = uuid.uuid4()
        topic = f"session:{sid}"
        queue = await bus.subscribe("sub1", topic)

        evt = _event(session_id=sid)
        await bus.emit(topic, evt)

        received = queue.get_nowait()
        assert received.id == evt.id
        assert received.type == EventType.STATE_CHANGE

    async def test_fan_out_multiple_subscribers(self, bus):
        sid = uuid.uuid4()
        topic = f"session:{sid}"
        q1 = await bus.subscribe("sub1", topic)
        q2 = await bus.subscribe("sub2", topic)

        evt = _event(session_id=sid)
        await bus.emit(topic, evt)

        assert q1.get_nowait().id == evt.id
        assert q2.get_nowait().id == evt.id

    async def test_unsubscribe_stops_delivery(self, bus):
        sid = uuid.uuid4()
        topic = f"session:{sid}"
        queue = await bus.subscribe("sub1", topic)

        await bus.unsubscribe("sub1", topic)

        await bus.emit(topic, _event(session_id=sid))
        assert queue.empty()

    async def test_unsubscribe_all_cleans_up(self, bus):
        sid = uuid.uuid4()
        t1 = f"session:{sid}"
        t2 = "system:health"
        await bus.subscribe("sub1", t1)
        await bus.subscribe("sub1", t2)

        await bus.unsubscribe_all("sub1")

        assert bus.get_subscriber_queue("sub1") is None

    async def test_multiple_topics_isolation(self, bus):
        """Subscriber only gets events for subscribed topics."""
        sid1 = uuid.uuid4()
        sid2 = uuid.uuid4()
        topic1 = f"session:{sid1}"
        topic2 = f"session:{sid2}"

        q1 = await bus.subscribe("sub1", topic1)
        await bus.subscribe("sub2", topic2)

        await bus.emit(topic1, _event(session_id=sid1))

        assert not q1.empty()
        # sub1 should NOT have received the event from topic2
        # (we didn't emit to topic2, so this just verifies isolation)
        q2 = bus.get_subscriber_queue("sub2")
        assert q2.empty()


# ---------------------------------------------------------------------------
# Sequence numbers
# ---------------------------------------------------------------------------


class TestSequenceNumbers:
    async def test_monotonic_sequence_per_session(self, bus):
        sid = uuid.uuid4()
        topic = f"session:{sid}"
        queue = await bus.subscribe("sub1", topic)

        for _ in range(5):
            await bus.emit(topic, _event(session_id=sid))

        seqs = []
        while not queue.empty():
            seqs.append(queue.get_nowait().seq)
        assert seqs == [1, 2, 3, 4, 5]

    async def test_different_sessions_independent_sequences(self, bus):
        s1 = uuid.uuid4()
        s2 = uuid.uuid4()
        t1 = f"session:{s1}"
        t2 = f"session:{s2}"
        q1 = await bus.subscribe("sub1", t1)
        q2 = await bus.subscribe("sub2", t2)

        await bus.emit(t1, _event(session_id=s1))
        await bus.emit(t2, _event(session_id=s2))
        await bus.emit(t1, _event(session_id=s1))

        assert q1.get_nowait().seq == 1
        assert q2.get_nowait().seq == 1
        assert q1.get_nowait().seq == 2

    async def test_get_current_seq_initial(self, bus):
        assert bus.get_current_seq(uuid.uuid4()) == 0

    async def test_get_current_seq_after_emit(self, bus):
        sid = uuid.uuid4()
        topic = f"session:{sid}"
        await bus.subscribe("sub1", topic)

        await bus.emit(topic, _event(session_id=sid))
        await bus.emit(topic, _event(session_id=sid))

        assert bus.get_current_seq(sid) == 2

    async def test_no_seq_for_sessionless_event(self, bus):
        """Events without session_id keep seq=0."""
        topic = "system:health"
        queue = await bus.subscribe("sub1", topic)

        await bus.emit(topic, _event(session_id=None, etype=EventType.HEALTH_CHANGE))

        received = queue.get_nowait()
        assert received.seq == 0


# ---------------------------------------------------------------------------
# Queue overflow
# ---------------------------------------------------------------------------


class TestQueueOverflow:
    async def test_overflow_drops_oldest(self, bus):
        """When queue hits max (100), the oldest event is dropped."""
        sid = uuid.uuid4()
        topic = f"session:{sid}"
        queue = await bus.subscribe("sub1", topic)
        max_size = bus._settings.ws_queue_max_size  # 100

        # Fill queue to max
        for _ in range(max_size):
            await bus.emit(topic, _event(session_id=sid))
        assert queue.full()

        # Emit one more -- oldest should be dropped
        overflow_evt = _event(session_id=sid)
        await bus.emit(topic, overflow_evt)

        # Queue should still be full (100 items)
        assert queue.qsize() == max_size

        # The first event in queue should now be seq=2 (seq=1 was dropped)
        first = queue.get_nowait()
        assert first.seq == 2

        # Metrics tracked
        assert bus.total_dropped >= 1

    async def test_metrics_counters(self, bus):
        sid = uuid.uuid4()
        topic = f"session:{sid}"
        await bus.subscribe("sub1", topic)

        await bus.emit(topic, _event(session_id=sid))

        assert bus.total_emitted == 1
        assert bus.total_delivered == 1


# ---------------------------------------------------------------------------
# Concurrent safety
# ---------------------------------------------------------------------------


class TestConcurrency:
    async def test_concurrent_emits(self, bus):
        """Multiple concurrent emits should not lose events or crash."""
        sid = uuid.uuid4()
        topic = f"session:{sid}"
        queue = await bus.subscribe("sub1", topic)

        async def emit_n(n: int):
            for _ in range(n):
                await bus.emit(topic, _event(session_id=sid))

        await asyncio.gather(emit_n(20), emit_n(20), emit_n(20))

        assert queue.qsize() == 60
        # All sequence numbers should be unique and contiguous
        seqs = set()
        while not queue.empty():
            seqs.add(queue.get_nowait().seq)
        assert seqs == set(range(1, 61))


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------


class TestCleanup:
    async def test_cleanup_drains_everything(self, bus):
        sid = uuid.uuid4()
        topic = f"session:{sid}"
        await bus.subscribe("sub1", topic)
        await bus.emit(topic, _event(session_id=sid))

        await bus.cleanup()

        assert bus.get_subscriber_queue("sub1") is None
        assert bus.get_current_seq(sid) == 0


# ---------------------------------------------------------------------------
# T067 – Non-fatality: emit() must swallow broken-queue exceptions
# ---------------------------------------------------------------------------


class TestEmitNonFatality:
    """EventBus.emit() must never propagate subscriber-side exceptions."""

    async def test_emit_survives_broken_queue(self, bus, caplog):
        """A queue whose put_nowait() raises should be logged, not propagated."""
        sid = uuid.uuid4()
        topic = f"session:{sid}"
        await bus.subscribe("sub1", topic)

        # Replace the subscriber's queue with one that always raises
        broken_queue = MagicMock()
        broken_queue.full.return_value = False
        broken_queue.put_nowait.side_effect = RuntimeError("boom")
        bus._subscriber_queues["sub1"] = broken_queue

        # emit() must NOT raise
        evt = _event(session_id=sid)
        with caplog.at_level(logging.WARNING):
            await bus.emit(topic, evt)

        # The event was counted as emitted
        assert bus.total_emitted == 1
        # The failed delivery was counted as dropped
        assert bus.total_dropped >= 1

    async def test_emit_continues_to_other_subscribers_after_one_fails(self, bus):
        """If one subscriber's queue is broken, other subscribers still receive."""
        sid = uuid.uuid4()
        topic = f"session:{sid}"
        await bus.subscribe("sub1", topic)
        good_queue = await bus.subscribe("sub2", topic)

        # Break sub1's queue
        broken = MagicMock()
        broken.full.return_value = False
        broken.put_nowait.side_effect = RuntimeError("broken")
        bus._subscriber_queues["sub1"] = broken

        await bus.emit(topic, _event(session_id=sid))

        # sub2 should still have received the event
        assert not good_queue.empty()

    async def test_emit_survives_delivery_callback_exception(self, bus):
        """A failing delivery callback must not crash emit()."""
        sid = uuid.uuid4()
        topic = f"session:{sid}"
        queue = await bus.subscribe("sub1", topic)

        async def bad_callback(t, e):
            raise RuntimeError("callback exploded")

        bus.add_delivery_callback(bad_callback)

        # Must not raise
        await bus.emit(topic, _event(session_id=sid))

        # Event was still delivered to the queue
        assert not queue.empty()


# ---------------------------------------------------------------------------
# T067 – Non-fatality: SessionManager.transition() survives emit failure
# ---------------------------------------------------------------------------


class TestSessionManagerTransitionNonFatality:
    """SessionManager.transition() must succeed even when the event bus raises."""

    async def test_transition_succeeds_when_event_bus_emit_raises(self):
        """transition() should return the updated session even if emit blows up."""
        from src.session.manager import SessionManager
        from src.session.state_machine import SessionState
        from src.db.models import OnboardingSession

        session_id = uuid.uuid4()
        correlation_id = uuid.uuid4()

        mock_session = OnboardingSession(
            id=session_id,
            employee_id="EMP001",
            email="test@example.com",
            role="engineer",
            business_unit="Engineering",
            team="Platform",
            status=SessionState.INITIATED.value,
            correlation_id=correlation_id,
            created_by="test",
        )
        updated_session = OnboardingSession(
            id=session_id,
            employee_id="EMP001",
            email="test@example.com",
            role="engineer",
            business_unit="Engineering",
            team="Platform",
            status=SessionState.PROFILING.value,
            correlation_id=correlation_id,
            created_by="test",
        )

        # Mock repos
        session_repo = AsyncMock()
        session_repo.get_by_id = AsyncMock(side_effect=[mock_session, updated_session])
        session_repo.update_status = AsyncMock()

        audit_repo = AsyncMock()
        audit_repo.log = AsyncMock()

        # Create a bus whose emit() always raises
        broken_bus = AsyncMock()
        broken_bus.emit = AsyncMock(side_effect=RuntimeError("bus on fire"))

        mgr = SessionManager(session_repo, audit_repo, event_bus=broken_bus)

        # transition() must NOT propagate the bus error
        result = await mgr.transition(session_id, SessionState.PROFILING, actor="test")

        assert result.status == SessionState.PROFILING.value
        # The status was still updated in the repo
        session_repo.update_status.assert_awaited_once_with(session_id, SessionState.PROFILING.value)
