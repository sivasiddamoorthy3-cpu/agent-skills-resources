"""WebSocket/SSE connection lifecycle management.

Manages Connection objects per data-model.md §4.
"""
from __future__ import annotations

import asyncio
import enum
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from src.events.config import get_realtime_settings

logger = logging.getLogger(__name__)


class TransportType(str, enum.Enum):
    WEBSOCKET = "websocket"
    SSE = "sse"


class ConnectionStatus(str, enum.Enum):
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    DISCONNECTED = "disconnected"


@dataclass
class Connection:
    """Represents an active WebSocket or SSE connection."""

    id: uuid.UUID = field(default_factory=uuid.uuid4)
    user_id: str = ""
    role: str = "new_hire"
    transport: TransportType = TransportType.WEBSOCKET
    status: ConnectionStatus = ConnectionStatus.CONNECTED
    last_heartbeat: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    tab_focused: bool = True
    connected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    subscriptions: list[str] = field(default_factory=list)  # topic strings
    queue: Optional[asyncio.Queue] = None
    last_seq: dict[str, int] = field(default_factory=dict)  # session_id → last_seq


class ConnectionManager:
    """Manages active WebSocket and SSE connections."""

    def __init__(self) -> None:
        self._settings = get_realtime_settings()
        self._connections: dict[uuid.UUID, Connection] = {}
        self._user_connections: dict[str, set[uuid.UUID]] = {}
        self._lock = asyncio.Lock()

    @property
    def active_count(self) -> int:
        return len(self._connections)

    @property
    def websocket_count(self) -> int:
        return sum(1 for c in self._connections.values() if c.transport == TransportType.WEBSOCKET)

    @property
    def sse_count(self) -> int:
        return sum(1 for c in self._connections.values() if c.transport == TransportType.SSE)

    async def connect(
        self,
        user_id: str,
        role: str,
        transport: TransportType = TransportType.WEBSOCKET,
    ) -> Connection:
        """Register a new connection. Raises if limits exceeded."""
        async with self._lock:
            if len(self._connections) >= self._settings.ws_max_connections:
                raise ConnectionLimitError("Server connection limit exceeded")

            user_conns = self._user_connections.get(user_id, set())
            if len(user_conns) >= self._settings.ws_max_connections_per_user:
                raise ConnectionLimitError(
                    f"Per-user connection limit exceeded ({self._settings.ws_max_connections_per_user})"
                )

            conn = Connection(
                user_id=user_id,
                role=role,
                transport=transport,
            )
            self._connections[conn.id] = conn
            if user_id not in self._user_connections:
                self._user_connections[user_id] = set()
            self._user_connections[user_id].add(conn.id)

        logger.info("Connection %s established for user=%s transport=%s", conn.id, user_id, transport.value)
        return conn

    async def disconnect(self, connection_id: uuid.UUID) -> Optional[Connection]:
        """Remove a connection and clean up."""
        async with self._lock:
            conn = self._connections.pop(connection_id, None)
            if conn:
                user_conns = self._user_connections.get(conn.user_id, set())
                user_conns.discard(connection_id)
                if not user_conns:
                    self._user_connections.pop(conn.user_id, None)
                conn.status = ConnectionStatus.DISCONNECTED
        if conn:
            logger.info("Connection %s disconnected for user=%s", connection_id, conn.user_id)
        return conn

    def get(self, connection_id: uuid.UUID) -> Optional[Connection]:
        """Get a connection by ID."""
        return self._connections.get(connection_id)

    def get_user_connections(self, user_id: str) -> list[Connection]:
        """Get all active connections for a user."""
        conn_ids = self._user_connections.get(user_id, set())
        return [self._connections[cid] for cid in conn_ids if cid in self._connections]

    async def update_heartbeat(self, connection_id: uuid.UUID, tab_focused: bool) -> None:
        """Update heartbeat timestamp and tab focus state."""
        async with self._lock:
            conn = self._connections.get(connection_id)
            if conn:
                conn.last_heartbeat = datetime.now(timezone.utc)
                conn.tab_focused = tab_focused

    def is_tab_focused(self, user_id: str) -> bool:
        """Check if any of the user's connections have a focused tab."""
        for conn in self.get_user_connections(user_id):
            if conn.tab_focused:
                return True
        return False

    async def check_heartbeat_timeouts(self) -> list[uuid.UUID]:
        """Return connection IDs that have exceeded the heartbeat timeout."""
        now = datetime.now(timezone.utc)
        timeout_s = self._settings.ws_heartbeat_timeout_s
        timed_out = []
        for conn_id, conn in list(self._connections.items()):
            elapsed = (now - conn.last_heartbeat).total_seconds()
            if elapsed > timeout_s:
                timed_out.append(conn_id)
        return timed_out


class ConnectionLimitError(Exception):
    """Raised when connection limits are exceeded."""
    pass
