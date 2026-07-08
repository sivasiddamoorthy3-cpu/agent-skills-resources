"""Real-time event system for onboarding status updates (Feature 003).

Public API:
    EventBus           – async pub/sub with topic-based routing
    EventType          – enum of all event categories
    OnboardingEvent    – single event data model
    EventBatch         – batched event delivery
    ConnectionManager  – WebSocket/SSE connection lifecycle
    SubscriptionManager – topic subscription management
    ConnectionMetrics  – aggregated metrics for System Health Panel
"""
from src.events.bus import BatchedEventDelivery, EventBus
from src.events.connection import (
    Connection,
    ConnectionLimitError,
    ConnectionManager,
    ConnectionStatus,
    TransportType,
)
from src.events.metrics import ConnectionMetrics, ConnectionMetricsSnapshot
from src.events.models import EventBatch, EventType, OnboardingEvent
from src.events.push import send_push_notification, send_push_to_user
from src.events.subscriptions import (
    ForbiddenTopicError,
    InvalidTopicError,
    MaxSubscriptionsError,
    Subscription,
    SubscriptionManager,
)

__all__ = [
    "BatchedEventDelivery",
    "Connection",
    "ConnectionLimitError",
    "ConnectionManager",
    "ConnectionMetrics",
    "ConnectionMetricsSnapshot",
    "ConnectionStatus",
    "EventBatch",
    "EventBus",
    "EventType",
    "ForbiddenTopicError",
    "InvalidTopicError",
    "MaxSubscriptionsError",
    "OnboardingEvent",
    "Subscription",
    "SubscriptionManager",
    "TransportType",
    "send_push_notification",
    "send_push_to_user",
]
