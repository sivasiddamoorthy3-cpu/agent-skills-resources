"""Integration tests for WebSocket endpoint and event emission pipeline."""
from __future__ import annotations

import asyncio
import json
import uuid

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.events import EventBus, ConnectionManager, SubscriptionManager
from src.events.metrics import ConnectionMetrics
from src.events.models import EventType, OnboardingEvent

import src.events.config as cfg


@pytest.fixture(autouse=True)
def reset_settings():
    cfg._settings = None
    yield
    cfg._settings = None


@pytest.fixture
def event_bus():
    return EventBus()


@pytest.fixture
def connection_manager():
    return ConnectionManager()


@pytest.fixture
def subscription_manager():
    return SubscriptionManager()


@pytest.fixture
def connection_metrics():
    return ConnectionMetrics()


class TestWebSocketEndpointIntegration:
    """Test the WebSocket endpoint connect/subscribe/event flow using the bus directly."""

    @pytest.mark.asyncio
    async def test_subscribe_and_receive_state_change_event(self, event_bus):
        """Simulate: subscribe to session topic -> emit state_change -> subscriber receives it."""
        session_id = uuid.uuid4()
        topic = f"session:{session_id}"
        subscriber_id = "test-sub-1"

        queue = await event_bus.subscribe(subscriber_id, topic)

        event = OnboardingEvent(
            type=EventType.STATE_CHANGE,
            session_id=session_id,
            actor="system",
            payload={"from_state": "PROFILING", "to_state": "POLICY_LOOKUP"},
        )
        await event_bus.emit(topic, event)

        received = await asyncio.wait_for(queue.get(), timeout=2.0)
        assert received.type == EventType.STATE_CHANGE
        assert received.session_id == session_id
        assert received.seq == 1
        assert received.payload["to_state"] == "POLICY_LOOKUP"

    @pytest.mark.asyncio
    async def test_subscribe_to_approval_topic_and_receive(self, event_bus):
        """Manager subscribes to approvals topic and receives approval_request."""
        email = "manager@company.com"
        topic = f"approvals:{email}"
        subscriber_id = "mgr-sub"

        queue = await event_bus.subscribe(subscriber_id, topic)

        event = OnboardingEvent(
            type=EventType.APPROVAL_REQUEST,
            session_id=uuid.uuid4(),
            actor="approval-manager",
            payload={"approver_email": email, "resource_id": "prod-admin"},
        )
        await event_bus.emit(topic, event)

        received = await asyncio.wait_for(queue.get(), timeout=2.0)
        assert received.type == EventType.APPROVAL_REQUEST
        assert received.payload["approver_email"] == email

    @pytest.mark.asyncio
    async def test_multiple_subscribers_receive_same_event(self, event_bus):
        """Multiple subscribers to the same session topic all receive the event."""
        session_id = uuid.uuid4()
        topic = f"session:{session_id}"

        q1 = await event_bus.subscribe("sub-1", topic)
        q2 = await event_bus.subscribe("sub-2", topic)

        event = OnboardingEvent(
            type=EventType.TASK_COMPLETED,
            session_id=session_id,
            payload={"task_type": "iam_group_add"},
        )
        await event_bus.emit(topic, event)

        r1 = await asyncio.wait_for(q1.get(), timeout=2.0)
        r2 = await asyncio.wait_for(q2.get(), timeout=2.0)
        assert r1.type == EventType.TASK_COMPLETED
        assert r2.type == EventType.TASK_COMPLETED

    @pytest.mark.asyncio
    async def test_events_delivered_within_2s_latency(self, event_bus):
        """Verify events are delivered within the 2-second SLA."""
        import time

        session_id = uuid.uuid4()
        topic = f"session:{session_id}"
        queue = await event_bus.subscribe("latency-sub", topic)

        start = time.monotonic()
        event = OnboardingEvent(
            type=EventType.STATE_CHANGE,
            session_id=session_id,
            payload={"from_state": "INITIATED", "to_state": "PROFILING"},
        )
        await event_bus.emit(topic, event)

        received = await asyncio.wait_for(queue.get(), timeout=2.0)
        elapsed_ms = (time.monotonic() - start) * 1000

        assert received is not None
        assert elapsed_ms < 2000, f"Event delivery took {elapsed_ms:.0f}ms, exceeds 2s SLA"


class TestEventEmissionIntegration:
    """Test end-to-end event emission from service layer through event bus."""

    @pytest.mark.asyncio
    async def test_session_manager_emits_state_change(self, event_bus):
        """SessionManager.transition() emits state_change event."""
        from src.session.manager import SessionManager
        from src.session.state_machine import SessionState
        from src.db.models import OnboardingSession

        session_id = uuid.uuid4()
        correlation_id = uuid.uuid4()

        session = OnboardingSession(
            id=session_id,
            employee_id="EMP001",
            email="user@co.com",
            role="engineer",
            business_unit="eng",
            status=SessionState.INITIATED.value,
            correlation_id=correlation_id,
        )
        updated_session = session.model_copy(update={"status": SessionState.PROFILING.value})

        mock_repo = AsyncMock()
        mock_repo.get_by_id = AsyncMock(side_effect=[session, updated_session])
        mock_repo.update_status = AsyncMock()
        mock_audit = AsyncMock()

        mgr = SessionManager(mock_repo, mock_audit, event_bus=event_bus)

        topic = f"session:{session_id}"
        queue = await event_bus.subscribe("test-sm", topic)

        await mgr.transition(session_id, SessionState.PROFILING)

        received = await asyncio.wait_for(queue.get(), timeout=2.0)
        assert received.type == EventType.STATE_CHANGE
        assert received.payload["to_state"] == "PROFILING"

    @pytest.mark.asyncio
    async def test_approval_manager_emits_approval_request(self, event_bus):
        """ApprovalManager.create_request() emits approval_request event."""
        from src.approval.manager import ApprovalManager
        from src.db.models import ApprovalRequest
        from datetime import datetime, timedelta

        session_id = uuid.uuid4()
        correlation_id = uuid.uuid4()
        approval_id = uuid.uuid4()

        mock_approval_repo = AsyncMock()
        mock_approval_repo.create = AsyncMock(return_value=ApprovalRequest(
            id=approval_id,
            session_id=session_id,
            resource_type="iam_admin_group",
            resource_id="prod-admin",
            access_level="admin",
            justification="Senior engineer access",
            approver_email="mgr@co.com",
            escalation_level=1,
            status="pending",
            expires_at=datetime.utcnow() + timedelta(hours=4),
        ))
        mock_audit_repo = AsyncMock()

        mgr = ApprovalManager(mock_approval_repo, mock_audit_repo, event_bus=event_bus)

        q_session = await event_bus.subscribe("test-approval-sess", f"session:{session_id}")
        q_approvals = await event_bus.subscribe("test-approval-mgr", "approvals:mgr@co.com")

        grant = MagicMock()
        grant.resource_type = "iam_admin_group"
        grant.resource_id = "prod-admin"
        grant.access_level = "admin"
        grant.justification = "Senior engineer access"

        await mgr.create_request(session_id, correlation_id, grant, "mgr@co.com")

        r_sess = await asyncio.wait_for(q_session.get(), timeout=2.0)
        r_mgr = await asyncio.wait_for(q_approvals.get(), timeout=2.0)

        assert r_sess.type == EventType.APPROVAL_REQUEST
        assert r_mgr.type == EventType.APPROVAL_REQUEST
        assert r_sess.payload["approver_email"] == "mgr@co.com"

    @pytest.mark.asyncio
    async def test_approval_manager_emits_decision_event(self, event_bus):
        """ApprovalManager.approve() emits approval_decision event."""
        from src.approval.manager import ApprovalManager

        session_id = uuid.uuid4()
        correlation_id = uuid.uuid4()
        request_id = uuid.uuid4()

        mock_approval_repo = AsyncMock()
        mock_audit_repo = AsyncMock()
        mgr = ApprovalManager(mock_approval_repo, mock_audit_repo, event_bus=event_bus)

        q = await event_bus.subscribe("test-decision", f"session:{session_id}")

        await mgr.approve(request_id, session_id, correlation_id, "mgr@co.com", "Approved")

        received = await asyncio.wait_for(q.get(), timeout=2.0)
        assert received.type == EventType.APPROVAL_DECISION
        assert received.payload["decision"] == "approved"

    @pytest.mark.asyncio
    async def test_event_bus_handles_200_concurrent_subscribers(self, event_bus):
        """Verify the bus can handle 200+ concurrent subscribers without issues."""
        session_id = uuid.uuid4()
        topic = f"session:{session_id}"

        queues = []
        for i in range(200):
            q = await event_bus.subscribe(f"load-sub-{i}", topic)
            queues.append(q)

        event = OnboardingEvent(
            type=EventType.STATE_CHANGE,
            session_id=session_id,
            payload={"test": True},
        )
        await event_bus.emit(topic, event)

        received_count = 0
        for q in queues:
            try:
                await asyncio.wait_for(q.get(), timeout=2.0)
                received_count += 1
            except asyncio.TimeoutError:
                pass

        assert received_count == 200
        assert event_bus.total_emitted == 1
        assert event_bus.total_delivered == 200


class TestConnectionLifecycle:
    """Test connection management lifecycle."""

    @pytest.mark.asyncio
    async def test_connect_disconnect_flow(self, connection_manager, connection_metrics):
        """Test basic connect/disconnect updates metrics."""
        user_id = "user-1"

        conn = await connection_manager.connect(user_id, "new_hire")
        assert connection_manager.get(conn.id) is not None
        assert len(connection_manager.get_user_connections(user_id)) == 1

        await connection_manager.disconnect(conn.id)
        assert connection_manager.get(conn.id) is None
        assert len(connection_manager.get_user_connections(user_id)) == 0

    @pytest.mark.asyncio
    async def test_subscription_lifecycle(self, subscription_manager):
        """Test subscribe/unsubscribe."""
        conn_id = uuid.uuid4()
        session_id = uuid.uuid4()
        topic = f"session:{session_id}"

        sub = subscription_manager.subscribe(conn_id, topic, "user@co.com", "admin")
        topics = subscription_manager.get_topics(conn_id)
        assert topic in topics

        subscription_manager.unsubscribe(conn_id, topic)
        topics = subscription_manager.get_topics(conn_id)
        assert topic not in topics

    @pytest.mark.asyncio
    async def test_subscription_role_validation(self, subscription_manager):
        """Test that role-based subscription validation works."""
        conn_id = uuid.uuid4()
        session_id = uuid.uuid4()
        topic = f"session:{session_id}"

        # new_hire can subscribe to their own session
        sub = subscription_manager.subscribe(
            conn_id, topic, "user@co.com", "new_hire",
            user_session_id=str(session_id),
        )
        assert sub is not None

    @pytest.mark.asyncio
    async def test_connection_manager_heartbeat(self, connection_manager):
        """Test heartbeat tracking."""
        conn = await connection_manager.connect("user-hb", "new_hire")

        await connection_manager.update_heartbeat(conn.id, tab_focused=True)
        info = connection_manager.get(conn.id)
        assert info is not None
        assert info.last_heartbeat is not None

    @pytest.mark.asyncio
    async def test_max_connections_per_user(self, connection_manager):
        """Test that user connection limits are enforced."""
        from src.events.connection import ConnectionLimitError
        user_id = "limit-user"
        max_conns = connection_manager._settings.ws_max_connections_per_user

        for i in range(max_conns):
            await connection_manager.connect(user_id, "new_hire")

        # Should raise ConnectionLimitError
        with pytest.raises(ConnectionLimitError):
            await connection_manager.connect(user_id, "new_hire")

        connections = connection_manager.get_user_connections(user_id)
        assert len(connections) == max_conns


class TestSSEFallbackIntegration:
    """Test SSE fallback flow."""

    @pytest.mark.asyncio
    async def test_sse_subscriber_receives_events(self, event_bus):
        """SSE subscriber receives events from the bus like WebSocket subscribers."""
        session_id = uuid.uuid4()
        topic = f"session:{session_id}"
        sub_id = "sse-client-1"

        queue = await event_bus.subscribe(sub_id, topic)

        events_to_send = [
            OnboardingEvent(
                type=EventType.STATE_CHANGE,
                session_id=session_id,
                payload={"from_state": "INITIATED", "to_state": "PROFILING"},
            ),
            OnboardingEvent(
                type=EventType.TASK_COMPLETED,
                session_id=session_id,
                payload={"task_type": "iam_setup"},
            ),
        ]

        for evt in events_to_send:
            await event_bus.emit(topic, evt)

        r1 = await asyncio.wait_for(queue.get(), timeout=2.0)
        r2 = await asyncio.wait_for(queue.get(), timeout=2.0)

        assert r1.type == EventType.STATE_CHANGE
        assert r2.type == EventType.TASK_COMPLETED

    @pytest.mark.asyncio
    async def test_sse_event_format_matches_spec(self, event_bus):
        """Verify SSE event format: to_ws_payload produces correct structure."""
        session_id = uuid.uuid4()
        event = OnboardingEvent(
            type=EventType.STATE_CHANGE,
            session_id=session_id,
            actor="system",
            payload={"from_state": "INITIATED", "to_state": "PROFILING"},
        )
        event.seq = 1

        payload = event.to_ws_payload()
        assert payload["event_type"] == "state_change"
        assert payload["session_id"] == str(session_id)
        assert payload["seq"] == 1
        assert "timestamp" in payload
        assert "payload" in payload


class TestEventBusResilience:
    """Test event bus resilience patterns."""

    @pytest.mark.asyncio
    async def test_slow_subscriber_does_not_block_fast_subscribers(self, event_bus):
        """A slow consumer should not block event delivery to other subscribers."""
        session_id = uuid.uuid4()
        topic = f"session:{session_id}"

        fast_queue = await event_bus.subscribe("fast-sub", topic)
        slow_queue = await event_bus.subscribe("slow-sub", topic)

        # Emit an event
        event = OnboardingEvent(
            type=EventType.STATE_CHANGE,
            session_id=session_id,
            payload={"step": 1},
        )
        await event_bus.emit(topic, event)

        # Fast subscriber picks it up immediately
        fast_result = await asyncio.wait_for(fast_queue.get(), timeout=1.0)
        assert fast_result.type == EventType.STATE_CHANGE

        # Slow subscriber still has it queued
        slow_result = await asyncio.wait_for(slow_queue.get(), timeout=1.0)
        assert slow_result.type == EventType.STATE_CHANGE

    @pytest.mark.asyncio
    async def test_unsubscribe_stops_delivery(self, event_bus):
        """After unsubscribing, no more events should be delivered."""
        session_id = uuid.uuid4()
        topic = f"session:{session_id}"
        sub_id = "unsub-test"

        queue = await event_bus.subscribe(sub_id, topic)
        await event_bus.unsubscribe(sub_id, topic)

        event = OnboardingEvent(
            type=EventType.STATE_CHANGE,
            session_id=session_id,
            payload={"test": True},
        )
        await event_bus.emit(topic, event)

        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(queue.get(), timeout=0.5)

    @pytest.mark.asyncio
    async def test_emit_to_topic_with_no_subscribers(self, event_bus):
        """Emitting to a topic with no subscribers should not raise."""
        event = OnboardingEvent(
            type=EventType.STATE_CHANGE,
            session_id=uuid.uuid4(),
            payload={"test": True},
        )
        # Should not raise
        await event_bus.emit("session:nonexistent", event)
        assert event_bus.total_emitted == 1
        assert event_bus.total_delivered == 0

    @pytest.mark.asyncio
    async def test_fire_and_forget_emission_does_not_affect_core(self):
        """Event emission failure should not affect core service operations."""
        from src.session.manager import SessionManager
        from src.session.state_machine import SessionState
        from src.db.models import OnboardingSession

        session_id = uuid.uuid4()
        correlation_id = uuid.uuid4()

        session = OnboardingSession(
            id=session_id,
            employee_id="EMP001",
            email="user@co.com",
            role="engineer",
            business_unit="eng",
            status=SessionState.INITIATED.value,
            correlation_id=correlation_id,
        )
        updated_session = session.model_copy(update={"status": SessionState.PROFILING.value})

        mock_repo = AsyncMock()
        mock_repo.get_by_id = AsyncMock(side_effect=[session, updated_session])
        mock_repo.update_status = AsyncMock()
        mock_audit = AsyncMock()

        # Create a broken event bus that raises on emit
        broken_bus = AsyncMock()
        broken_bus.emit = AsyncMock(side_effect=RuntimeError("Bus failure"))

        mgr = SessionManager(mock_repo, mock_audit, event_bus=broken_bus)

        # Transition should still succeed despite event bus failure
        result = await mgr.transition(session_id, SessionState.PROFILING)
        assert result.status == SessionState.PROFILING.value

        # Core operation (status update) was still called
        mock_repo.update_status.assert_called_once()
