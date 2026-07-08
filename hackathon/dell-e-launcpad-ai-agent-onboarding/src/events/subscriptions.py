"""Subscription management with topic validation and role-based authorization.

Per data-model.md §3 and research.md §R-010.
"""
from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from src.events.config import get_realtime_settings

logger = logging.getLogger(__name__)

# Valid topic format per data-model.md §Validation Rules
TOPIC_PATTERN = re.compile(
    r"^(session:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    r"|approvals:[^@]+@[^@]+"
    r"|system:(health|audit))$"
)


@dataclass
class Subscription:
    """A client subscription to a topic."""

    id: uuid.UUID = field(default_factory=uuid.uuid4)
    connection_id: uuid.UUID = field(default_factory=uuid.uuid4)
    topic: str = ""
    user_id: str = ""
    role: str = "new_hire"
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class SubscriptionError(Exception):
    """Base subscription error."""
    pass


class InvalidTopicError(SubscriptionError):
    """Topic format does not match the expected pattern."""
    pass


class ForbiddenTopicError(SubscriptionError):
    """User role does not have permission for this topic."""
    pass


class MaxSubscriptionsError(SubscriptionError):
    """Connection has reached its subscription limit."""
    pass


class SubscriptionManager:
    """Manages subscriptions with validation and role-based authorization."""

    def __init__(self) -> None:
        self._settings = get_realtime_settings()
        # connection_id → list of Subscription
        self._subscriptions: dict[uuid.UUID, list[Subscription]] = {}

    def validate_topic(self, topic: str) -> None:
        """Validate topic format. Raises InvalidTopicError on failure."""
        if not TOPIC_PATTERN.match(topic):
            raise InvalidTopicError(f"Invalid topic format: {topic}")

    def authorize(
        self,
        topic: str,
        user_id: str,
        role: str,
        user_session_id: Optional[str] = None,
        team_session_ids: Optional[set[str]] = None,
    ) -> None:
        """Check role-based authorization for a topic.

        Authorization rules per websocket-api.md:
        - new_hire: only own session
        - manager: team member sessions + own approvals
        - admin: any topic
        """
        if role == "admin":
            return  # admins can subscribe to anything

        if topic.startswith("session:"):
            session_id = topic.split(":", 1)[1]
            if role == "new_hire":
                if user_session_id and session_id != user_session_id:
                    raise ForbiddenTopicError("New hires can only subscribe to their own session")
            elif role == "manager":
                allowed = set()
                if user_session_id:
                    allowed.add(user_session_id)
                if team_session_ids:
                    allowed.update(team_session_ids)
                if session_id not in allowed:
                    raise ForbiddenTopicError("Managers can only subscribe to team member sessions")
        elif topic.startswith("approvals:"):
            email = topic.split(":", 1)[1]
            if role == "new_hire":
                raise ForbiddenTopicError("New hires cannot subscribe to approval topics")
            if role == "manager" and email != user_id:
                raise ForbiddenTopicError("Managers can only subscribe to their own approvals")
        elif topic.startswith("system:"):
            subtopic = topic.split(":", 1)[1]
            if subtopic == "audit" and role != "admin":
                raise ForbiddenTopicError("Only admins can subscribe to system:audit")
            # system:health — managers and admins allowed
            if role == "new_hire":
                raise ForbiddenTopicError("New hires cannot subscribe to system topics")

    def subscribe(
        self,
        connection_id: uuid.UUID,
        topic: str,
        user_id: str,
        role: str,
        user_session_id: Optional[str] = None,
        team_session_ids: Optional[set[str]] = None,
    ) -> Subscription:
        """Create a new subscription after validation and authorization."""
        self.validate_topic(topic)
        self.authorize(topic, user_id, role, user_session_id, team_session_ids)

        conn_subs = self._subscriptions.get(connection_id, [])
        if len(conn_subs) >= self._settings.ws_max_subscriptions:
            raise MaxSubscriptionsError(
                f"Maximum subscriptions ({self._settings.ws_max_subscriptions}) exceeded"
            )

        # Check for duplicate subscription
        for sub in conn_subs:
            if sub.topic == topic:
                return sub  # already subscribed, return existing

        sub = Subscription(
            connection_id=connection_id,
            topic=topic,
            user_id=user_id,
            role=role,
        )
        if connection_id not in self._subscriptions:
            self._subscriptions[connection_id] = []
        self._subscriptions[connection_id].append(sub)

        logger.info("Subscription created: conn=%s topic=%s user=%s", connection_id, topic, user_id)
        return sub

    def unsubscribe(self, connection_id: uuid.UUID, topic: str) -> bool:
        """Remove a subscription. Returns True if found and removed."""
        conn_subs = self._subscriptions.get(connection_id, [])
        for i, sub in enumerate(conn_subs):
            if sub.topic == topic:
                conn_subs.pop(i)
                logger.info("Subscription removed: conn=%s topic=%s", connection_id, topic)
                return True
        return False

    def unsubscribe_all(self, connection_id: uuid.UUID) -> list[str]:
        """Remove all subscriptions for a connection. Returns the removed topics."""
        subs = self._subscriptions.pop(connection_id, [])
        return [s.topic for s in subs]

    def get_subscriptions(self, connection_id: uuid.UUID) -> list[Subscription]:
        """Get all subscriptions for a connection."""
        return self._subscriptions.get(connection_id, [])

    def get_topics(self, connection_id: uuid.UUID) -> list[str]:
        """Get all topic strings for a connection."""
        return [s.topic for s in self.get_subscriptions(connection_id)]
