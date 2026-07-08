"""Connection metrics for the System Health Panel (FR-019).

Per data-model.md §7: aggregated real-time metrics exposed via REST API.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.events.bus import EventBus
    from src.events.connection import ConnectionManager


@dataclass
class ConnectionMetricsSnapshot:
    """Point-in-time snapshot of connection metrics."""

    active_connections: int = 0
    active_websocket: int = 0
    active_sse: int = 0
    event_delivery_latency_p95_ms: float = 0.0
    connection_error_rate: float = 0.0
    total_events_emitted: int = 0
    total_events_delivered: int = 0
    total_events_dropped: int = 0
    uptime_seconds: float = 0.0

    def to_dict(self) -> dict:
        return {
            "active_connections": self.active_connections,
            "active_websocket": self.active_websocket,
            "active_sse": self.active_sse,
            "event_delivery_latency_p95_ms": round(self.event_delivery_latency_p95_ms, 2),
            "connection_error_rate": round(self.connection_error_rate, 4),
            "total_events_emitted": self.total_events_emitted,
            "total_events_delivered": self.total_events_delivered,
            "total_events_dropped": self.total_events_dropped,
            "uptime_seconds": round(self.uptime_seconds, 1),
        }


class ConnectionMetrics:
    """Collects and exposes aggregated real-time connection metrics."""

    def __init__(self) -> None:
        self._start_time = time.time()
        self._connection_errors = 0
        # Cap at 10k entries to prevent unbounded growth; 5-min window typically <<10k
        self._error_timestamps: deque[float] = deque(maxlen=10_000)

    def record_connection_error(self) -> None:
        """Record a connection error for error rate calculation."""
        now = time.time()
        self._connection_errors += 1
        self._error_timestamps.append(now)

    def get_error_rate(self) -> float:
        """Connection errors per minute over a 5-minute rolling window."""
        now = time.time()
        cutoff = now - 300
        # Prune old entries from the left (deque is ordered chronologically)
        while self._error_timestamps and self._error_timestamps[0] <= cutoff:
            self._error_timestamps.popleft()
        if not self._error_timestamps:
            return 0.0
        return len(self._error_timestamps) / 5.0  # per minute over 5 min window

    def snapshot(
        self,
        connection_manager: ConnectionManager,
        event_bus: EventBus,
    ) -> ConnectionMetricsSnapshot:
        """Create a point-in-time metrics snapshot."""
        return ConnectionMetricsSnapshot(
            active_connections=connection_manager.active_count,
            active_websocket=connection_manager.websocket_count,
            active_sse=connection_manager.sse_count,
            event_delivery_latency_p95_ms=event_bus.get_p95_latency_ms(),
            connection_error_rate=self.get_error_rate(),
            total_events_emitted=event_bus.total_emitted,
            total_events_delivered=event_bus.total_delivered,
            total_events_dropped=event_bus.total_dropped,
            uptime_seconds=time.time() - self._start_time,
        )
