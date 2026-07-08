"""Real-time event system configuration (Feature 003).

All settings read from environment variables with sensible defaults
per research.md §R-006.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class RealtimeSettings:
    """WebSocket / SSE / Push notification configuration."""

    # VAPID keys for Web Push
    vapid_private_key: str = ""
    vapid_public_key: str = ""
    vapid_contact_email: str = "admin@company.com"

    # WebSocket limits
    ws_max_connections: int = 200
    ws_max_connections_per_user: int = 5
    ws_heartbeat_interval_s: int = 30
    ws_heartbeat_timeout_s: int = 90
    ws_batch_window_ms: int = 500
    ws_max_batch_size: int = 20
    ws_max_subscriptions: int = 10
    ws_queue_max_size: int = 100

    # SSE
    sse_keepalive_s: int = 30

    @classmethod
    def from_env(cls) -> RealtimeSettings:
        """Build settings from environment variables."""
        return cls(
            vapid_private_key=os.getenv("VAPID_PRIVATE_KEY", ""),
            vapid_public_key=os.getenv("VAPID_PUBLIC_KEY", ""),
            vapid_contact_email=os.getenv("VAPID_CONTACT_EMAIL", "admin@company.com"),
            ws_max_connections=int(os.getenv("WS_MAX_CONNECTIONS", "200")),
            ws_max_connections_per_user=int(os.getenv("WS_MAX_CONNECTIONS_PER_USER", "5")),
            ws_heartbeat_interval_s=int(os.getenv("WS_HEARTBEAT_INTERVAL_S", "30")),
            ws_heartbeat_timeout_s=int(os.getenv("WS_HEARTBEAT_TIMEOUT_S", "90")),
            ws_batch_window_ms=int(os.getenv("WS_BATCH_WINDOW_MS", "500")),
            ws_max_batch_size=int(os.getenv("WS_MAX_BATCH_SIZE", "20")),
            ws_max_subscriptions=int(os.getenv("WS_MAX_SUBSCRIPTIONS", "10")),
            ws_queue_max_size=int(os.getenv("WS_QUEUE_MAX_SIZE", "100")),
            sse_keepalive_s=int(os.getenv("SSE_KEEPALIVE_S", "30")),
        )


_settings: RealtimeSettings | None = None


def get_realtime_settings() -> RealtimeSettings:
    """Singleton accessor for real-time settings."""
    global _settings
    if _settings is None:
        _settings = RealtimeSettings.from_env()
    return _settings
