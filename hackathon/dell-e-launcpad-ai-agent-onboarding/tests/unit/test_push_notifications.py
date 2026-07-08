"""Unit tests for push notification sender (T044/T045)."""
from __future__ import annotations

import json
import uuid

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

import src.events.config as cfg
from src.events.models import EventType, OnboardingEvent
from src.events.push import (
    _build_push_body,
    _describe_event,
    send_push_notification,
    send_push_to_user,
)


@pytest.fixture(autouse=True)
def reset_settings():
    cfg._settings = None
    yield
    cfg._settings = None


@pytest.fixture
def sample_event():
    return OnboardingEvent(
        type=EventType.STATE_CHANGE,
        session_id=uuid.uuid4(),
        actor="system",
        payload={"from_state": "INITIATED", "to_state": "PROFILING"},
    )


class TestBuildPushBody:
    """Test push notification payload construction."""

    def test_state_change_body(self, sample_event):
        body = _build_push_body(sample_event)
        assert body["title"] == "Onboarding Update"
        assert "INITIATED" in body["body"]
        assert "PROFILING" in body["body"]
        assert body["data"]["type"] == "state_change"

    def test_task_completed_body(self):
        event = OnboardingEvent(
            type=EventType.TASK_COMPLETED,
            session_id=uuid.uuid4(),
            payload={"task_type": "iam_group_add"},
        )
        body = _build_push_body(event)
        assert body["title"] == "Task Completed"
        assert "iam_group_add" in body["body"]

    def test_task_failed_body(self):
        event = OnboardingEvent(
            type=EventType.TASK_FAILED,
            session_id=uuid.uuid4(),
            payload={"task_type": "ad_sync", "error": "timeout"},
        )
        body = _build_push_body(event)
        assert body["title"] == "Task Failed"
        assert "ad_sync" in body["body"]
        assert "timeout" in body["body"]

    def test_approval_request_body(self):
        event = OnboardingEvent(
            type=EventType.APPROVAL_REQUEST,
            session_id=uuid.uuid4(),
            payload={"resource_id": "prod-admin"},
        )
        body = _build_push_body(event)
        assert body["title"] == "Approval Needed"
        assert "prod-admin" in body["body"]

    def test_approval_decision_body(self):
        event = OnboardingEvent(
            type=EventType.APPROVAL_DECISION,
            session_id=uuid.uuid4(),
            payload={"decision": "approved"},
        )
        body = _build_push_body(event)
        assert body["title"] == "Approval Decision"
        assert "approved" in body["body"]

    def test_checklist_update_body(self):
        event = OnboardingEvent(
            type=EventType.CHECKLIST_UPDATE,
            session_id=uuid.uuid4(),
            payload={"item_name": "VPN access", "status": "completed"},
        )
        body = _build_push_body(event)
        assert body["title"] == "Checklist Updated"
        assert "VPN access" in body["body"]

    def test_tag_includes_session_id(self, sample_event):
        body = _build_push_body(sample_event)
        assert str(sample_event.session_id) in body["tag"]

    def test_data_url_points_to_session(self, sample_event):
        body = _build_push_body(sample_event)
        assert f"/sessions/{sample_event.session_id}" == body["data"]["url"]


class TestDescribeEvent:
    """Test human-readable event descriptions."""

    def test_unknown_event_type(self):
        event = OnboardingEvent(
            type=EventType.HEALTH_CHANGE,
            session_id=uuid.uuid4(),
            payload={"cpu": 80},
        )
        desc = _describe_event(event)
        assert isinstance(desc, str)
        assert len(desc) > 0


class TestSendPushNotification:
    """Test individual push notification sending."""

    @pytest.mark.asyncio
    async def test_no_vapid_keys_returns_false(self, sample_event):
        """Without VAPID keys configured, push should be skipped."""
        result = await send_push_notification(
            endpoint="https://push.example.com/sub",
            p256dh_key="test_key",
            auth_key="test_auth",
            event=sample_event,
        )
        assert result is False

    @pytest.mark.asyncio
    @patch.dict("os.environ", {
        "VAPID_PRIVATE_KEY": "test_private_key",
        "VAPID_PUBLIC_KEY": "test_public_key",
    })
    async def test_successful_push(self, sample_event):
        """Successful push returns True."""
        cfg._settings = None

        mock_webpush_fn = MagicMock(return_value=None)
        mock_module = MagicMock()
        mock_module.webpush = mock_webpush_fn
        mock_module.WebPushException = Exception

        with patch.dict("sys.modules", {"pywebpush": mock_module}):
            result = await send_push_notification(
                endpoint="https://push.example.com/sub",
                p256dh_key="test_key",
                auth_key="test_auth",
                event=sample_event,
            )
        assert result is True
        mock_webpush_fn.assert_called_once()

    @pytest.mark.asyncio
    @patch.dict("os.environ", {
        "VAPID_PRIVATE_KEY": "test_private_key",
        "VAPID_PUBLIC_KEY": "test_public_key",
    })
    async def test_failed_push_returns_false(self, sample_event):
        """Failed push returns False without raising."""
        cfg._settings = None

        mock_webpush_fn = MagicMock(side_effect=Exception("Network error"))
        mock_module = MagicMock()
        mock_module.webpush = mock_webpush_fn
        mock_module.WebPushException = Exception

        with patch.dict("sys.modules", {"pywebpush": mock_module}):
            result = await send_push_notification(
                endpoint="https://push.example.com/sub",
                p256dh_key="test_key",
                auth_key="test_auth",
                event=sample_event,
            )
        assert result is False


class TestSendPushToUser:
    """Test user-level push notification sending."""

    @pytest.mark.asyncio
    async def test_disabled_push_returns_zero(self, sample_event):
        """When push is disabled for a user, no notifications are sent."""
        mock_pref_repo = AsyncMock()
        mock_push_repo = AsyncMock()

        pref = MagicMock()
        pref.push_enabled = False
        pref.push_declined = False
        mock_pref_repo.get_or_create = AsyncMock(return_value=pref)

        count = await send_push_to_user(
            "user@co.com", sample_event, mock_push_repo, mock_pref_repo
        )
        assert count == 0

    @pytest.mark.asyncio
    async def test_declined_push_returns_zero(self, sample_event):
        """When user declined push, no notifications are sent."""
        mock_pref_repo = AsyncMock()
        mock_push_repo = AsyncMock()

        pref = MagicMock()
        pref.push_enabled = True
        pref.push_declined = True
        mock_pref_repo.get_or_create = AsyncMock(return_value=pref)

        count = await send_push_to_user(
            "user@co.com", sample_event, mock_push_repo, mock_pref_repo
        )
        assert count == 0

    @pytest.mark.asyncio
    async def test_no_subscriptions_returns_zero(self, sample_event):
        """When user has no active subscriptions, returns 0."""
        mock_pref_repo = AsyncMock()
        mock_push_repo = AsyncMock()

        pref = MagicMock()
        pref.push_enabled = True
        pref.push_declined = False
        mock_pref_repo.get_or_create = AsyncMock(return_value=pref)
        mock_push_repo.get_by_user = AsyncMock(return_value=[])

        count = await send_push_to_user(
            "user@co.com", sample_event, mock_push_repo, mock_pref_repo
        )
        assert count == 0

    @pytest.mark.asyncio
    async def test_repo_error_returns_zero(self, sample_event):
        """If repo throws, returns 0 (fire-and-forget)."""
        mock_pref_repo = AsyncMock()
        mock_push_repo = AsyncMock()

        mock_pref_repo.get_or_create = AsyncMock(side_effect=RuntimeError("DB down"))

        count = await send_push_to_user(
            "user@co.com", sample_event, mock_push_repo, mock_pref_repo
        )
        assert count == 0
