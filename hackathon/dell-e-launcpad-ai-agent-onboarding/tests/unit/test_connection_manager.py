"""T033 -- Unit tests for ConnectionManager (lifecycle, limits, heartbeat)."""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

import src.events.config as cfg
from src.events.connection import (
    Connection,
    ConnectionLimitError,
    ConnectionManager,
    ConnectionStatus,
    TransportType,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def reset_settings():
    cfg._settings = None
    yield
    cfg._settings = None


@pytest.fixture
def cm() -> ConnectionManager:
    return ConnectionManager()


# ---------------------------------------------------------------------------
# Connection add / remove
# ---------------------------------------------------------------------------


class TestConnectDisconnect:
    async def test_connect_returns_connection(self, cm):
        conn = await cm.connect("alice@co.com", "new_hire")
        assert isinstance(conn, Connection)
        assert conn.user_id == "alice@co.com"
        assert conn.role == "new_hire"
        assert conn.transport == TransportType.WEBSOCKET
        assert conn.status == ConnectionStatus.CONNECTED

    async def test_connect_sse_transport(self, cm):
        conn = await cm.connect("alice@co.com", "new_hire", TransportType.SSE)
        assert conn.transport == TransportType.SSE

    async def test_disconnect_removes_connection(self, cm):
        conn = await cm.connect("alice@co.com", "new_hire")
        removed = await cm.disconnect(conn.id)
        assert removed is not None
        assert removed.status == ConnectionStatus.DISCONNECTED
        assert cm.get(conn.id) is None

    async def test_disconnect_missing_returns_none(self, cm):
        result = await cm.disconnect(uuid.uuid4())
        assert result is None

    async def test_get_returns_connection(self, cm):
        conn = await cm.connect("alice@co.com", "new_hire")
        assert cm.get(conn.id) is conn

    async def test_get_missing_returns_none(self, cm):
        assert cm.get(uuid.uuid4()) is None


# ---------------------------------------------------------------------------
# Connection limits
# ---------------------------------------------------------------------------


class TestConnectionLimits:
    async def test_server_limit_exceeded(self):
        """Patch settings to a low max so we can test the global limit."""
        cfg._settings = cfg.RealtimeSettings(ws_max_connections=3, ws_max_connections_per_user=10)
        cm = ConnectionManager()

        for i in range(3):
            await cm.connect(f"user{i}@co.com", "new_hire")

        with pytest.raises(ConnectionLimitError, match="Server connection limit"):
            await cm.connect("extra@co.com", "new_hire")

    async def test_per_user_limit_exceeded(self):
        cfg._settings = cfg.RealtimeSettings(ws_max_connections=200, ws_max_connections_per_user=2)
        cm = ConnectionManager()

        await cm.connect("alice@co.com", "new_hire")
        await cm.connect("alice@co.com", "new_hire")

        with pytest.raises(ConnectionLimitError, match="Per-user connection limit"):
            await cm.connect("alice@co.com", "new_hire")

    async def test_per_user_limit_allows_different_users(self):
        cfg._settings = cfg.RealtimeSettings(ws_max_connections=200, ws_max_connections_per_user=1)
        cm = ConnectionManager()

        await cm.connect("alice@co.com", "new_hire")
        await cm.connect("bob@co.com", "new_hire")  # different user, should work
        assert cm.active_count == 2


# ---------------------------------------------------------------------------
# Multi-tab / user connections
# ---------------------------------------------------------------------------


class TestMultiTab:
    async def test_multiple_connections_per_user(self, cm):
        c1 = await cm.connect("alice@co.com", "new_hire")
        c2 = await cm.connect("alice@co.com", "new_hire")
        assert c1.id != c2.id
        conns = cm.get_user_connections("alice@co.com")
        assert len(conns) == 2

    async def test_disconnect_one_keeps_other(self, cm):
        c1 = await cm.connect("alice@co.com", "new_hire")
        c2 = await cm.connect("alice@co.com", "new_hire")
        await cm.disconnect(c1.id)

        conns = cm.get_user_connections("alice@co.com")
        assert len(conns) == 1
        assert conns[0].id == c2.id

    async def test_disconnect_all_cleans_user_map(self, cm):
        c1 = await cm.connect("alice@co.com", "new_hire")
        c2 = await cm.connect("alice@co.com", "new_hire")
        await cm.disconnect(c1.id)
        await cm.disconnect(c2.id)

        assert cm.get_user_connections("alice@co.com") == []


# ---------------------------------------------------------------------------
# Heartbeat and tab focus
# ---------------------------------------------------------------------------


class TestHeartbeat:
    async def test_update_heartbeat(self, cm):
        conn = await cm.connect("alice@co.com", "new_hire")
        old_hb = conn.last_heartbeat

        await cm.update_heartbeat(conn.id, tab_focused=False)

        assert conn.last_heartbeat >= old_hb
        assert conn.tab_focused is False

    async def test_tab_focused_tracking(self, cm):
        c1 = await cm.connect("alice@co.com", "new_hire")
        c2 = await cm.connect("alice@co.com", "new_hire")

        # Both start focused
        assert cm.is_tab_focused("alice@co.com") is True

        # Unfocus both
        await cm.update_heartbeat(c1.id, tab_focused=False)
        await cm.update_heartbeat(c2.id, tab_focused=False)
        assert cm.is_tab_focused("alice@co.com") is False

        # Focus one back
        await cm.update_heartbeat(c1.id, tab_focused=True)
        assert cm.is_tab_focused("alice@co.com") is True

    async def test_is_tab_focused_no_connections(self, cm):
        assert cm.is_tab_focused("nobody@co.com") is False

    async def test_check_heartbeat_timeouts(self):
        cfg._settings = cfg.RealtimeSettings(ws_heartbeat_timeout_s=60)
        cm = ConnectionManager()

        conn = await cm.connect("alice@co.com", "new_hire")
        # Manually backdate the heartbeat
        conn.last_heartbeat = datetime.now(timezone.utc) - timedelta(seconds=120)

        timed_out = await cm.check_heartbeat_timeouts()
        assert conn.id in timed_out

    async def test_check_heartbeat_timeouts_none_expired(self, cm):
        await cm.connect("alice@co.com", "new_hire")
        timed_out = await cm.check_heartbeat_timeouts()
        assert timed_out == []


# ---------------------------------------------------------------------------
# Count properties
# ---------------------------------------------------------------------------


class TestCountProperties:
    async def test_active_count(self, cm):
        assert cm.active_count == 0
        await cm.connect("alice@co.com", "new_hire")
        assert cm.active_count == 1
        c2 = await cm.connect("bob@co.com", "new_hire")
        assert cm.active_count == 2
        await cm.disconnect(c2.id)
        assert cm.active_count == 1

    async def test_websocket_count(self, cm):
        await cm.connect("alice@co.com", "new_hire", TransportType.WEBSOCKET)
        await cm.connect("bob@co.com", "new_hire", TransportType.SSE)
        assert cm.websocket_count == 1

    async def test_sse_count(self, cm):
        await cm.connect("alice@co.com", "new_hire", TransportType.WEBSOCKET)
        await cm.connect("bob@co.com", "new_hire", TransportType.SSE)
        assert cm.sse_count == 1

    async def test_mixed_counts(self, cm):
        await cm.connect("a@co.com", "new_hire", TransportType.WEBSOCKET)
        await cm.connect("b@co.com", "new_hire", TransportType.WEBSOCKET)
        await cm.connect("c@co.com", "new_hire", TransportType.SSE)
        assert cm.active_count == 3
        assert cm.websocket_count == 2
        assert cm.sse_count == 1
