"""T032 -- Unit tests for SubscriptionManager (topic validation, RBAC, lifecycle)."""
import uuid

import pytest

import src.events.config as cfg
from src.events.subscriptions import (
    ForbiddenTopicError,
    InvalidTopicError,
    MaxSubscriptionsError,
    SubscriptionManager,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

VALID_UUID = "550e8400-e29b-41d4-a716-446655440000"


@pytest.fixture(autouse=True)
def reset_settings():
    cfg._settings = None
    yield
    cfg._settings = None


@pytest.fixture
def mgr() -> SubscriptionManager:
    return SubscriptionManager()


# ---------------------------------------------------------------------------
# Topic format validation
# ---------------------------------------------------------------------------


class TestTopicValidation:
    @pytest.mark.parametrize(
        "topic",
        [
            f"session:{VALID_UUID}",
            "approvals:user@co.com",
            "approvals:alice+tag@some-domain.org",
            "system:health",
            "system:audit",
        ],
    )
    def test_valid_topics_pass(self, mgr, topic):
        mgr.validate_topic(topic)  # should not raise

    @pytest.mark.parametrize(
        "topic",
        [
            "foo",
            "session:notauuid",
            "session:",
            "system:invalid",
            "system:",
            "approvals:",
            "approvals:noatsign",
            "",
            "SESSION:" + VALID_UUID,  # case-sensitive
        ],
    )
    def test_invalid_topics_raise(self, mgr, topic):
        with pytest.raises(InvalidTopicError):
            mgr.validate_topic(topic)


# ---------------------------------------------------------------------------
# Role-based authorization
# ---------------------------------------------------------------------------


class TestAuthorization:
    """Authorization rules per websocket-api.md."""

    # -- admin ---------------------------------------------------------

    def test_admin_can_subscribe_to_anything(self, mgr):
        for topic in [
            f"session:{VALID_UUID}",
            "approvals:someone@co.com",
            "system:health",
            "system:audit",
        ]:
            mgr.authorize(topic, user_id="admin@co.com", role="admin")

    # -- new_hire ------------------------------------------------------

    def test_new_hire_own_session_allowed(self, mgr):
        mgr.authorize(
            f"session:{VALID_UUID}",
            user_id="hire@co.com",
            role="new_hire",
            user_session_id=VALID_UUID,
        )

    def test_new_hire_other_session_forbidden(self, mgr):
        other = str(uuid.uuid4())
        with pytest.raises(ForbiddenTopicError):
            mgr.authorize(
                f"session:{other}",
                user_id="hire@co.com",
                role="new_hire",
                user_session_id=VALID_UUID,
            )

    def test_new_hire_approvals_forbidden(self, mgr):
        with pytest.raises(ForbiddenTopicError):
            mgr.authorize(
                "approvals:hire@co.com",
                user_id="hire@co.com",
                role="new_hire",
            )

    def test_new_hire_system_health_forbidden(self, mgr):
        with pytest.raises(ForbiddenTopicError):
            mgr.authorize(
                "system:health",
                user_id="hire@co.com",
                role="new_hire",
            )

    def test_new_hire_system_audit_forbidden(self, mgr):
        with pytest.raises(ForbiddenTopicError):
            mgr.authorize(
                "system:audit",
                user_id="hire@co.com",
                role="new_hire",
            )

    # -- manager -------------------------------------------------------

    def test_manager_own_session_allowed(self, mgr):
        mgr.authorize(
            f"session:{VALID_UUID}",
            user_id="mgr@co.com",
            role="manager",
            user_session_id=VALID_UUID,
        )

    def test_manager_team_session_allowed(self, mgr):
        team_sid = str(uuid.uuid4())
        mgr.authorize(
            f"session:{team_sid}",
            user_id="mgr@co.com",
            role="manager",
            user_session_id=VALID_UUID,
            team_session_ids={team_sid},
        )

    def test_manager_unrelated_session_forbidden(self, mgr):
        with pytest.raises(ForbiddenTopicError):
            mgr.authorize(
                f"session:{uuid.uuid4()}",
                user_id="mgr@co.com",
                role="manager",
                user_session_id=VALID_UUID,
                team_session_ids=set(),
            )

    def test_manager_own_approvals_allowed(self, mgr):
        mgr.authorize(
            "approvals:mgr@co.com",
            user_id="mgr@co.com",
            role="manager",
        )

    def test_manager_others_approvals_forbidden(self, mgr):
        with pytest.raises(ForbiddenTopicError):
            mgr.authorize(
                "approvals:other@co.com",
                user_id="mgr@co.com",
                role="manager",
            )

    def test_manager_system_health_allowed(self, mgr):
        mgr.authorize("system:health", user_id="mgr@co.com", role="manager")

    def test_manager_system_audit_forbidden(self, mgr):
        with pytest.raises(ForbiddenTopicError):
            mgr.authorize("system:audit", user_id="mgr@co.com", role="manager")


# ---------------------------------------------------------------------------
# Subscription lifecycle
# ---------------------------------------------------------------------------


class TestSubscriptionLifecycle:
    def test_subscribe_creates_subscription(self, mgr):
        conn = uuid.uuid4()
        sub = mgr.subscribe(
            connection_id=conn,
            topic=f"session:{VALID_UUID}",
            user_id="hire@co.com",
            role="new_hire",
            user_session_id=VALID_UUID,
        )
        assert sub.topic == f"session:{VALID_UUID}"
        assert sub.user_id == "hire@co.com"
        assert sub.role == "new_hire"
        assert sub.connection_id == conn

    def test_duplicate_subscription_returns_existing(self, mgr):
        conn = uuid.uuid4()
        topic = f"session:{VALID_UUID}"
        sub1 = mgr.subscribe(
            connection_id=conn,
            topic=topic,
            user_id="hire@co.com",
            role="new_hire",
            user_session_id=VALID_UUID,
        )
        sub2 = mgr.subscribe(
            connection_id=conn,
            topic=topic,
            user_id="hire@co.com",
            role="new_hire",
            user_session_id=VALID_UUID,
        )
        assert sub1.id == sub2.id

    def test_unsubscribe_removes(self, mgr):
        conn = uuid.uuid4()
        topic = f"session:{VALID_UUID}"
        mgr.subscribe(
            connection_id=conn,
            topic=topic,
            user_id="hire@co.com",
            role="new_hire",
            user_session_id=VALID_UUID,
        )
        assert mgr.unsubscribe(conn, topic) is True
        assert mgr.get_topics(conn) == []

    def test_unsubscribe_missing_returns_false(self, mgr):
        assert mgr.unsubscribe(uuid.uuid4(), "system:health") is False

    def test_unsubscribe_all(self, mgr):
        conn = uuid.uuid4()
        mgr.subscribe(
            connection_id=conn,
            topic=f"session:{VALID_UUID}",
            user_id="admin@co.com",
            role="admin",
        )
        mgr.subscribe(
            connection_id=conn,
            topic="system:health",
            user_id="admin@co.com",
            role="admin",
        )
        removed = mgr.unsubscribe_all(conn)
        assert len(removed) == 2
        assert mgr.get_subscriptions(conn) == []

    def test_get_topics(self, mgr):
        conn = uuid.uuid4()
        mgr.subscribe(
            connection_id=conn,
            topic=f"session:{VALID_UUID}",
            user_id="admin@co.com",
            role="admin",
        )
        mgr.subscribe(
            connection_id=conn,
            topic="system:health",
            user_id="admin@co.com",
            role="admin",
        )
        topics = mgr.get_topics(conn)
        assert set(topics) == {f"session:{VALID_UUID}", "system:health"}


# ---------------------------------------------------------------------------
# Max-subscriptions enforcement
# ---------------------------------------------------------------------------


class TestMaxSubscriptions:
    def test_exceeds_limit_raises(self, mgr):
        conn = uuid.uuid4()
        # Default limit is 10 subscriptions per connection
        for i in range(10):
            sid = uuid.UUID(int=i + 1)
            mgr.subscribe(
                connection_id=conn,
                topic=f"session:{sid}",
                user_id="admin@co.com",
                role="admin",
            )

        with pytest.raises(MaxSubscriptionsError):
            mgr.subscribe(
                connection_id=conn,
                topic=f"session:{uuid.UUID(int=999)}",
                user_id="admin@co.com",
                role="admin",
            )

    def test_duplicate_does_not_count_toward_limit(self, mgr):
        """Subscribing to the same topic twice should not increment the count."""
        conn = uuid.uuid4()
        topic = f"session:{VALID_UUID}"
        for _ in range(15):
            mgr.subscribe(
                connection_id=conn,
                topic=topic,
                user_id="admin@co.com",
                role="admin",
            )
        # Only 1 unique subscription exists
        assert len(mgr.get_subscriptions(conn)) == 1
