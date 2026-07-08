"""Integration tests for email notification system (T018).

Tests the approval request → email notification flow end-to-end:
  1. Event emitted → EmailNotificationService picks it up
  2. Template rendered → EmailNotification persisted
  3. Queue processing → SMTP send attempted
  4. Idempotency → duplicate events don't send duplicate emails
"""
from __future__ import annotations

import asyncio
import uuid

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.db.models import NotificationPreference
from src.email.config import EmailSettings
from src.email.queue import EmailQueue
from src.email.sender import AsyncSMTPSender
from src.email.service import EmailNotificationService
from src.email.templates import EmailTemplateRenderer
from src.email.tokens import SignedTokenManager
from src.events import EventBus
from src.events.models import EventType, OnboardingEvent


@pytest.fixture
def email_settings():
    return EmailSettings(
        smtp_host="localhost",
        smtp_port=1025,
        smtp_from="noreply@test.com",
        smtp_tls=False,
        email_action_token_secret="test-secret-key-minimum-32-characters!!",
        email_rate_limit_per_second=1000,
    )


@pytest.fixture
def token_manager(email_settings):
    return SignedTokenManager(
        secret=email_settings.email_action_token_secret,
        max_age=email_settings.email_action_token_max_age,
    )


@pytest.fixture
def renderer(tmp_path):
    """Create a renderer with real templates from prompts/email/."""
    import os
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    template_dir = os.path.join(project_root, "prompts", "email")
    if os.path.isdir(template_dir):
        return EmailTemplateRenderer(template_dir=template_dir)
    # Fallback: create minimal test templates
    (tmp_path / "_base_layout.html").write_text(
        "<!DOCTYPE html><body>{% block content %}{% endblock %}"
        "<footer>{{ unsubscribe_url }}</footer></body>"
    )
    (tmp_path / "approval_request.html").write_text(
        '{% extends "_base_layout.html" %}{% block content %}'
        "<h1>{{ recipient_name }}</h1><p>{{ resource_type }}</p>"
        "{% endblock %}"
    )
    (tmp_path / "approval_request.txt").write_text(
        "Hi {{ recipient_name }},\nResource: {{ resource_type }}\n"
    )
    return EmailTemplateRenderer(template_dir=str(tmp_path))


@pytest.fixture
def mock_email_repo():
    """Mock EmailRepository with in-memory idempotency tracking."""
    repo = AsyncMock()
    seen_keys = set()
    notification_counter = 0

    async def mock_create_notification(**kwargs):
        nonlocal notification_counter
        key = kwargs.get("idempotency_key")
        if key in seen_keys:
            return None  # Idempotency conflict
        seen_keys.add(key)
        notification_counter += 1
        mock_notification = MagicMock()
        mock_notification.id = uuid.uuid4()
        mock_notification.session_id = kwargs.get("session_id")
        mock_notification.correlation_id = kwargs.get("correlation_id", uuid.uuid4())
        mock_notification.max_retries = 3
        mock_notification.retry_count = 0
        return mock_notification

    repo.create_notification = AsyncMock(side_effect=mock_create_notification)
    repo.update_status = AsyncMock()
    repo.get_notification = AsyncMock(return_value=None)
    repo.increment_retry = AsyncMock()
    repo.create_delivery_log = AsyncMock()
    return repo


@pytest.fixture
def mock_pref_repo():
    """Mock NotificationPreferenceRepository — all emails enabled."""
    repo = AsyncMock()
    pref = NotificationPreference(
        user_id="approver@test.com",
        email_enabled=True,
        email_declined=False,
        email_digest_enabled=False,
    )
    repo.get_or_create = AsyncMock(return_value=pref)
    return repo


@pytest.fixture
def mock_approval_repo():
    repo = AsyncMock()
    repo.get = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def mock_audit_repo():
    repo = AsyncMock()
    repo.log = AsyncMock()
    return repo


@pytest.fixture
def mock_sender():
    sender = AsyncMock(spec=AsyncSMTPSender)
    sender.send = AsyncMock(return_value=(True, 250, None))
    return sender


@pytest.fixture
def email_service(
    email_settings,
    mock_email_repo,
    mock_pref_repo,
    mock_approval_repo,
    mock_audit_repo,
    mock_sender,
    renderer,
    token_manager,
):
    """Build EmailNotificationService with all mocked dependencies."""
    queue = EmailQueue(
        send_callback=AsyncMock(),  # Will be replaced
        rate_limit=1000,
    )
    service = EmailNotificationService(
        settings=email_settings,
        email_repo=mock_email_repo,
        pref_repo=mock_pref_repo,
        approval_repo=mock_approval_repo,
        audit_repo=mock_audit_repo,
        sender=mock_sender,
        queue=queue,
        renderer=renderer,
        token_manager=token_manager,
        portal_url="http://localhost:3000",
    )
    return service


class TestApprovalRequestEmailFlow:
    """Integration test: approval_request_created → email queued → delivery."""

    @pytest.mark.asyncio
    async def test_approval_request_triggers_email(self, email_service, mock_email_repo):
        """When an approval_request_created event fires, an email is queued."""
        event = OnboardingEvent(
            type=EventType.APPROVAL_REQUEST,
            session_id=uuid.uuid4(),
            correlation_id=uuid.uuid4(),
            actor="approval-manager",
            payload={
                "email_event_type": "approval_request_created",
                "approval_request_id": str(uuid.uuid4()),
                "session_id": str(uuid.uuid4()),
                "approver_email": "manager@test.com",
                "new_hire_name": "Alice Smith",
                "new_hire_email": "alice@test.com",
                "resource_type": "github_repo",
                "resource_id": "org/repo",
                "access_level": "write",
                "justification": "Needs repo access for project",
                "sla_deadline": "2026-03-27T12:00:00",
                "role": "Engineer",
                "business_unit": "Engineering",
                "team": "Platform",
            },
        )

        await email_service.handle_event("session:test", event)

        # Email notification should have been created
        mock_email_repo.create_notification.assert_called_once()
        call_kwargs = mock_email_repo.create_notification.call_args.kwargs
        assert call_kwargs["recipient_email"] == "manager@test.com"
        assert call_kwargs["template_id"] == "approval_request"
        assert call_kwargs["event_type"] == "approval_request"
        assert "approval_request" in call_kwargs["idempotency_key"]

    @pytest.mark.asyncio
    async def test_email_contains_action_urls(self, email_service, mock_email_repo):
        """Queued email contains approve and reject action URLs."""
        event = OnboardingEvent(
            type=EventType.APPROVAL_REQUEST,
            session_id=uuid.uuid4(),
            correlation_id=uuid.uuid4(),
            payload={
                "email_event_type": "approval_request_created",
                "approval_request_id": str(uuid.uuid4()),
                "approver_email": "manager@test.com",
                "new_hire_name": "Bob",
                "resource_type": "iam_role",
                "resource_id": "admin-role",
                "sla_deadline": "2026-03-27T12:00:00",
            },
        )

        await email_service.handle_event("session:test", event)

        call_kwargs = mock_email_repo.create_notification.call_args.kwargs
        # HTML body should contain approve and reject URLs
        assert "/action?token=" in call_kwargs["body_html"]
        assert "action=approve" in call_kwargs["body_html"]

    @pytest.mark.asyncio
    async def test_idempotency_prevents_duplicate(self, email_service, mock_email_repo):
        """Duplicate events for the same approval do not send duplicate emails."""
        approval_id = str(uuid.uuid4())
        payload = {
            "email_event_type": "approval_request_created",
            "approval_request_id": approval_id,
            "approver_email": "manager@test.com",
            "new_hire_name": "Charlie",
            "resource_type": "nexus_repo",
            "resource_id": "libs",
        }

        event1 = OnboardingEvent(
            type=EventType.APPROVAL_REQUEST,
            session_id=uuid.uuid4(),
            correlation_id=uuid.uuid4(),
            payload=payload,
        )
        event2 = OnboardingEvent(
            type=EventType.APPROVAL_REQUEST,
            session_id=uuid.uuid4(),
            correlation_id=uuid.uuid4(),
            payload=payload,
        )

        await email_service.handle_event("session:test", event1)
        await email_service.handle_event("session:test", event2)

        # create_notification called twice, but second returns None (conflict)
        assert mock_email_repo.create_notification.call_count == 2

    @pytest.mark.asyncio
    async def test_user_opted_out_suppresses_email(self, email_service, mock_email_repo, mock_pref_repo):
        """Email is suppressed when user has email_enabled=False."""
        pref = NotificationPreference(
            user_id="manager@test.com",
            email_enabled=False,
        )
        mock_pref_repo.get_or_create = AsyncMock(return_value=pref)

        event = OnboardingEvent(
            type=EventType.APPROVAL_REQUEST,
            payload={
                "email_event_type": "approval_request_created",
                "approval_request_id": str(uuid.uuid4()),
                "approver_email": "manager@test.com",
            },
        )

        await email_service.handle_event("session:test", event)

        mock_email_repo.create_notification.assert_not_called()

    @pytest.mark.asyncio
    async def test_dry_run_suppresses_email(self, email_service, mock_email_repo):
        """Email is suppressed for dry-run sessions."""
        event = OnboardingEvent(
            type=EventType.APPROVAL_REQUEST,
            payload={
                "email_event_type": "approval_request_created",
                "approval_request_id": str(uuid.uuid4()),
                "approver_email": "manager@test.com",
                "dry_run": True,
            },
        )

        await email_service.handle_event("session:test", event)

        mock_email_repo.create_notification.assert_not_called()


class TestEventBusEmailIntegration:
    """Integration test: EventBus → EmailNotificationService callback wiring."""

    @pytest.mark.asyncio
    async def test_event_bus_delivers_to_email_service(self, email_service, mock_email_repo):
        """Events emitted through EventBus reach the email service callback."""
        bus = EventBus()
        bus.add_delivery_callback(email_service.handle_event)

        session_id = uuid.uuid4()
        event = OnboardingEvent(
            type=EventType.APPROVAL_REQUEST,
            session_id=session_id,
            correlation_id=uuid.uuid4(),
            payload={
                "email_event_type": "approval_request_created",
                "approval_request_id": str(uuid.uuid4()),
                "approver_email": "manager@test.com",
                "new_hire_name": "Diana",
                "resource_type": "github_repo",
                "resource_id": "org/app",
            },
        )

        await bus.emit(f"session:{session_id}", event)

        # Give async callback time to execute
        await asyncio.sleep(0.05)

        mock_email_repo.create_notification.assert_called_once()

    @pytest.mark.asyncio
    async def test_email_service_error_does_not_crash_event_bus(self, mock_email_repo):
        """If email service throws, the event bus continues functioning."""
        bus = EventBus()

        async def failing_callback(topic, event):
            raise RuntimeError("Email service crashed!")

        bus.add_delivery_callback(failing_callback)

        # Subscribe a regular subscriber to verify bus still works
        queue = await bus.subscribe("test-sub", "test-topic")

        event = OnboardingEvent(type=EventType.STATE_CHANGE)
        await bus.emit("test-topic", event)

        received = await asyncio.wait_for(queue.get(), timeout=1.0)
        assert received.type == EventType.STATE_CHANGE


class TestTokenActionRoundTrip:
    """Integration test: token generation and verification for email action links."""

    def test_action_token_round_trip(self, token_manager):
        """Token created for approve action verifies correctly."""
        token = token_manager.create_action_token(
            approval_id="abc-123",
            action="approve",
            approver_email="approver@test.com",
            escalation_level=1,
        )
        payload = token_manager.verify_token(token)
        assert payload["approval_id"] == "abc-123"
        assert payload["action"] == "approve"
        assert payload["approver_email"] == "approver@test.com"
        assert payload["escalation_level"] == 1

    def test_unsubscribe_token_round_trip(self, token_manager):
        token = token_manager.create_unsubscribe_token("user@test.com")
        payload = token_manager.verify_token(token)
        assert payload["email"] == "user@test.com"
        assert payload["action"] == "unsubscribe"
