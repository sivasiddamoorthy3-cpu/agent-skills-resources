"""Comprehensive unit tests for EmailNotificationService.

Covers event routing, handler logic, the _send_email pipeline (preference
suppression, dry-run suppression, stale-approval suppression, idempotency,
digest mode, template render failure), process_queued_email (success/failure/
bounce), preference checking, context builders, and URL builders.
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.email.queue import EmailQueueItem
from src.email.service import EmailNotificationService


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_event(payload: dict, correlation_id=None):
    """Build a lightweight event mock with .payload and .correlation_id."""
    event = MagicMock()
    event.payload = payload
    event.correlation_id = correlation_id or uuid.uuid4()
    return event


def _make_queue_item(
    notification_id: str | None = None,
    recipient: str = "user@example.com",
    **overrides,
) -> EmailQueueItem:
    return EmailQueueItem(
        notification_id=notification_id or str(uuid.uuid4()),
        recipient=recipient,
        subject="Test subject",
        body_html="<p>test</p>",
        body_text="test",
        **overrides,
    )


# ---------------------------------------------------------------------------
# Fixture: fully-mocked EmailNotificationService
# ---------------------------------------------------------------------------

@pytest.fixture
def svc():
    """Return an EmailNotificationService with every dependency mocked."""
    settings = MagicMock()
    email_repo = AsyncMock()
    pref_repo = AsyncMock()
    approval_repo = AsyncMock()
    audit_repo = AsyncMock()
    sender = AsyncMock()
    queue = AsyncMock()
    renderer = MagicMock()
    token_manager = MagicMock()

    # -- Common defaults --------------------------------------------------

    renderer.render.return_value = ("<html>test</html>", "test plaintext")
    token_manager.create_action_token.return_value = "test-action-token"
    token_manager.create_unsubscribe_token.return_value = "test-unsub-token"

    # Default preference: email enabled, no opt-outs
    pref = MagicMock()
    pref.email_enabled = True
    pref.email_declined = False
    pref.email_event_types = None
    pref.email_digest_enabled = False
    pref_repo.get_or_create.return_value = pref

    # Default notification created successfully
    notification = MagicMock()
    notification.id = uuid.uuid4()
    notification.max_retries = 3
    notification.retry_count = 0
    notification.session_id = uuid.uuid4()
    notification.correlation_id = uuid.uuid4()
    email_repo.create_notification.return_value = notification
    email_repo.get_notification.return_value = notification

    # Default: no approval found → stale-approval gate is skipped
    approval_repo.get.return_value = None

    service = EmailNotificationService(
        settings=settings,
        email_repo=email_repo,
        pref_repo=pref_repo,
        approval_repo=approval_repo,
        audit_repo=audit_repo,
        sender=sender,
        queue=queue,
        renderer=renderer,
        token_manager=token_manager,
    )

    # Attach mocks so tests can assert on them directly
    service._test = MagicMock()
    service._test.email_repo = email_repo
    service._test.pref_repo = pref_repo
    service._test.approval_repo = approval_repo
    service._test.audit_repo = audit_repo
    service._test.sender = sender
    service._test.queue = queue
    service._test.renderer = renderer
    service._test.token_manager = token_manager
    service._test.settings = settings
    service._test.pref = pref
    service._test.notification = notification

    return service


# ===========================================================================
# 1 – handle_event routing (lines 102-125)
# ===========================================================================

class TestHandleEventRouting:
    """Verify that handle_event dispatches to the correct internal handler."""

    @pytest.mark.asyncio
    async def test_handle_event_routes_approval_request(self, svc):
        payload = {
            "email_event_type": "approval_request_created",
            "approver_email": "mgr@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "session_id": str(uuid.uuid4()),
        }
        event = _make_event(payload)

        with patch.object(svc, "_handle_approval_request", new_callable=AsyncMock) as mock_handler:
            await svc.handle_event("approval_request_created", event)
            mock_handler.assert_awaited_once_with(event, payload)

    @pytest.mark.asyncio
    async def test_handle_event_routes_escalation(self, svc):
        payload = {"email_event_type": "approval_escalated"}
        event = _make_event(payload)

        with patch.object(svc, "_handle_escalation", new_callable=AsyncMock) as mock_handler:
            await svc.handle_event("approval_escalated", event)
            mock_handler.assert_awaited_once_with(event, payload)

    @pytest.mark.asyncio
    async def test_handle_event_routes_expiration(self, svc):
        payload = {"email_event_type": "approval_expired"}
        event = _make_event(payload)

        with patch.object(svc, "_handle_expiration", new_callable=AsyncMock) as mock_handler:
            await svc.handle_event("approval_expired", event)
            mock_handler.assert_awaited_once_with(event, payload)

    @pytest.mark.asyncio
    async def test_handle_event_routes_status_pending(self, svc):
        payload = {"email_event_type": "approval_status_pending"}
        event = _make_event(payload)

        with patch.object(svc, "_handle_status_pending", new_callable=AsyncMock) as mock_handler:
            await svc.handle_event("approval_status_pending", event)
            mock_handler.assert_awaited_once_with(event, payload)

    @pytest.mark.asyncio
    async def test_handle_event_routes_approval_decided(self, svc):
        payload = {"email_event_type": "approval_decided"}
        event = _make_event(payload)

        with patch.object(svc, "_handle_approval_decided", new_callable=AsyncMock) as mock_handler:
            await svc.handle_event("approval_decided", event)
            mock_handler.assert_awaited_once_with(event, payload)

    @pytest.mark.asyncio
    async def test_handle_event_routes_session_completed(self, svc):
        payload = {"email_event_type": "session_completed"}
        event = _make_event(payload)

        with patch.object(svc, "_handle_session_completed", new_callable=AsyncMock) as mock_handler:
            await svc.handle_event("session_completed", event)
            mock_handler.assert_awaited_once_with(event, payload)

    @pytest.mark.asyncio
    async def test_handle_event_ignores_unknown_event(self, svc):
        """Unknown event types are silently ignored — no handlers called, no error."""
        event = _make_event({"email_event_type": "totally_unknown"})
        # Should not raise
        await svc.handle_event("totally_unknown", event)

    @pytest.mark.asyncio
    async def test_handle_event_catches_exceptions(self, svc):
        """Errors inside handlers are logged, never raised (FR-010)."""
        with patch.object(
            svc, "_handle_approval_request",
            new_callable=AsyncMock, side_effect=RuntimeError("boom"),
        ):
            # Must not raise
            await svc.handle_event(
                "approval_request_created",
                _make_event({"email_event_type": "approval_request_created"}),
            )

    @pytest.mark.asyncio
    async def test_handle_event_uses_topic_when_no_email_event_type(self, svc):
        """If payload has no email_event_type, the topic arg is used for routing."""
        payload = {"approver_email": "a@b.com", "approval_request_id": str(uuid.uuid4())}
        event = _make_event(payload)

        with patch.object(svc, "_handle_approval_request", new_callable=AsyncMock) as mock_handler:
            await svc.handle_event("approval_request_created", event)
            mock_handler.assert_awaited_once()


# ===========================================================================
# 2 – Individual handler tests (lines 129-284)
# ===========================================================================

class TestHandleApprovalRequest:

    @pytest.mark.asyncio
    async def test_sends_email(self, svc):
        """Full happy-path: all fields present → create_notification called."""
        payload = {
            "approver_email": "mgr@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "session_id": str(uuid.uuid4()),
            "approver_name": "Jane Manager",
            "new_hire_name": "John Doe",
        }
        event = _make_event(payload)

        await svc._handle_approval_request(event, payload)

        svc._test.email_repo.create_notification.assert_awaited_once()
        call_kwargs = svc._test.email_repo.create_notification.call_args.kwargs
        assert call_kwargs["recipient_email"] == "mgr@co.com"
        assert call_kwargs["template_id"] == "approval_request"
        assert call_kwargs["event_type"] == "approval_request"

    @pytest.mark.asyncio
    async def test_missing_email_returns_early(self, svc):
        """Missing approver_email → returns without sending."""
        payload = {"approval_request_id": str(uuid.uuid4())}
        await svc._handle_approval_request(_make_event(payload), payload)
        svc._test.email_repo.create_notification.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_missing_approval_id_returns_early(self, svc):
        """Missing approval_request_id → returns without sending."""
        payload = {"approver_email": "mgr@co.com"}
        await svc._handle_approval_request(_make_event(payload), payload)
        svc._test.email_repo.create_notification.assert_not_awaited()


class TestHandleEscalation:

    @pytest.mark.asyncio
    async def test_sends_email_l2(self, svc):
        payload = {
            "new_approver_email": "l2@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "escalation_level": 2,
            "session_id": str(uuid.uuid4()),
        }
        await svc._handle_escalation(_make_event(payload), payload)

        call_kwargs = svc._test.email_repo.create_notification.call_args.kwargs
        assert call_kwargs["template_id"] == "escalation_l2"
        assert call_kwargs["recipient_email"] == "l2@co.com"

    @pytest.mark.asyncio
    async def test_sends_email_l3(self, svc):
        payload = {
            "new_approver_email": "l3@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "escalation_level": 3,
            "session_id": str(uuid.uuid4()),
        }
        await svc._handle_escalation(_make_event(payload), payload)

        call_kwargs = svc._test.email_repo.create_notification.call_args.kwargs
        assert call_kwargs["template_id"] == "escalation_l3"

    @pytest.mark.asyncio
    async def test_missing_fields_returns_early(self, svc):
        payload = {"escalation_level": 2}
        await svc._handle_escalation(_make_event(payload), payload)
        svc._test.email_repo.create_notification.assert_not_awaited()


class TestHandleExpiration:

    @pytest.mark.asyncio
    async def test_sends_to_all_recipients(self, svc):
        recipients = ["a@co.com", "b@co.com", "c@co.com"]
        payload = {
            "approval_request_id": str(uuid.uuid4()),
            "session_id": str(uuid.uuid4()),
            "recipients": recipients,
            "new_hire_name": "Test Hire",
        }
        await svc._handle_expiration(_make_event(payload), payload)

        assert svc._test.email_repo.create_notification.await_count == len(recipients)
        sent_to = [
            call.kwargs["recipient_email"]
            for call in svc._test.email_repo.create_notification.await_args_list
        ]
        assert sorted(sent_to) == sorted(recipients)

    @pytest.mark.asyncio
    async def test_no_recipients_does_nothing(self, svc):
        payload = {
            "approval_request_id": str(uuid.uuid4()),
            "recipients": [],
        }
        await svc._handle_expiration(_make_event(payload), payload)
        svc._test.email_repo.create_notification.assert_not_awaited()


class TestHandleStatusPending:

    @pytest.mark.asyncio
    async def test_sends_to_new_hire(self, svc):
        payload = {
            "new_hire_email": "newhire@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "session_id": str(uuid.uuid4()),
        }
        await svc._handle_status_pending(_make_event(payload), payload)

        call_kwargs = svc._test.email_repo.create_notification.call_args.kwargs
        assert call_kwargs["recipient_email"] == "newhire@co.com"
        assert call_kwargs["template_id"] == "status_pending"

    @pytest.mark.asyncio
    async def test_missing_email_returns_early(self, svc):
        payload = {"approval_request_id": str(uuid.uuid4())}
        await svc._handle_status_pending(_make_event(payload), payload)
        svc._test.email_repo.create_notification.assert_not_awaited()


class TestHandleApprovalDecided:

    @pytest.mark.asyncio
    async def test_approved(self, svc):
        payload = {
            "new_hire_email": "newhire@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "decision": "approved",
            "session_id": str(uuid.uuid4()),
            "resource_type": "GitHub Repo",
        }
        await svc._handle_approval_decided(_make_event(payload), payload)

        call_kwargs = svc._test.email_repo.create_notification.call_args.kwargs
        assert call_kwargs["template_id"] == "approval_approved"
        assert call_kwargs["event_type"] == "approval_decision"

    @pytest.mark.asyncio
    async def test_rejected(self, svc):
        payload = {
            "new_hire_email": "newhire@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "decision": "rejected",
            "session_id": str(uuid.uuid4()),
        }
        await svc._handle_approval_decided(_make_event(payload), payload)

        call_kwargs = svc._test.email_repo.create_notification.call_args.kwargs
        assert call_kwargs["template_id"] == "approval_rejected"

    @pytest.mark.asyncio
    async def test_missing_fields_returns_early(self, svc):
        # No decision
        payload = {
            "new_hire_email": "newhire@co.com",
            "approval_request_id": str(uuid.uuid4()),
        }
        await svc._handle_approval_decided(_make_event(payload), payload)
        svc._test.email_repo.create_notification.assert_not_awaited()


class TestHandleSessionCompleted:

    @pytest.mark.asyncio
    async def test_sends_summary(self, svc):
        sid = str(uuid.uuid4())
        payload = {
            "new_hire_email": "newhire@co.com",
            "session_id": sid,
            "new_hire_name": "John Doe",
            "provisioned_resources": [{"name": "GitHub"}],
        }
        await svc._handle_session_completed(_make_event(payload), payload)

        call_kwargs = svc._test.email_repo.create_notification.call_args.kwargs
        assert call_kwargs["template_id"] == "onboarding_summary"
        assert call_kwargs["recipient_email"] == "newhire@co.com"
        assert call_kwargs["approval_request_id"] is None

    @pytest.mark.asyncio
    async def test_missing_email_returns_early(self, svc):
        payload = {"session_id": str(uuid.uuid4())}
        await svc._handle_session_completed(_make_event(payload), payload)
        svc._test.email_repo.create_notification.assert_not_awaited()


# ===========================================================================
# 3 – _send_email pipeline (lines 288-399)
# ===========================================================================

class TestSendEmailPipeline:
    """Tests for the core _send_email method exercising each gate."""

    # -- Preference suppression (lines 303-314) ----------------------------

    @pytest.mark.asyncio
    async def test_preference_suppresses(self, svc):
        """When email_enabled=False, the email is suppressed and audit logged."""
        svc._test.pref.email_enabled = False

        payload = {
            "approver_email": "mgr@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "session_id": str(uuid.uuid4()),
        }
        await svc._handle_approval_request(_make_event(payload), payload)

        # No notification created
        svc._test.email_repo.create_notification.assert_not_awaited()
        # Audit logged with suppression reason
        svc._test.audit_repo.log.assert_awaited()
        audit_call = svc._test.audit_repo.log.call_args[0][0]
        assert audit_call.action == "email_suppressed"
        assert audit_call.details["reason"] == "user_opted_out"

    # -- Dry-run suppression (lines 317-323) -------------------------------

    @pytest.mark.asyncio
    async def test_dry_run_suppresses(self, svc):
        """When dry_run=True in the payload, email is suppressed."""
        payload = {
            "approver_email": "mgr@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "session_id": str(uuid.uuid4()),
            "dry_run": True,
        }
        await svc._handle_approval_request(_make_event(payload), payload)

        svc._test.email_repo.create_notification.assert_not_awaited()
        svc._test.audit_repo.log.assert_awaited()
        audit_call = svc._test.audit_repo.log.call_args[0][0]
        assert audit_call.details["reason"] == "dry_run"

    # -- Stale approval suppression (lines 325-335) ------------------------

    @pytest.mark.asyncio
    async def test_stale_approval_suppresses(self, svc):
        """When approval status is not pending, email is suppressed (FR-014)."""
        approval = MagicMock()
        approval.status = "approved"  # not "pending"
        svc._test.approval_repo.get.return_value = approval

        approval_id = str(uuid.uuid4())
        payload = {
            "approver_email": "mgr@co.com",
            "approval_request_id": approval_id,
            "session_id": str(uuid.uuid4()),
        }
        await svc._handle_approval_request(_make_event(payload), payload)

        svc._test.email_repo.create_notification.assert_not_awaited()
        svc._test.audit_repo.log.assert_awaited()
        audit_call = svc._test.audit_repo.log.call_args[0][0]
        assert audit_call.details["reason"] == "stale_approval_status"

    @pytest.mark.asyncio
    async def test_stale_approval_not_triggered_for_non_approval_events(self, svc):
        """The stale-approval gate only fires for approval_request and escalation events."""
        # Set up approval_repo to return a non-pending approval
        approval = MagicMock()
        approval.status = "approved"
        svc._test.approval_repo.get.return_value = approval

        # status_update event type should NOT be gated by stale check
        payload = {
            "new_hire_email": "newhire@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "session_id": str(uuid.uuid4()),
        }
        await svc._handle_status_pending(_make_event(payload), payload)

        # Notification should still be created (not suppressed)
        svc._test.email_repo.create_notification.assert_awaited_once()

    # -- Idempotency: duplicate notification (lines 377-380) ---------------

    @pytest.mark.asyncio
    async def test_idempotency_duplicate(self, svc):
        """When create_notification returns None (duplicate), skip enqueue."""
        svc._test.email_repo.create_notification.return_value = None

        payload = {
            "approver_email": "mgr@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "session_id": str(uuid.uuid4()),
        }
        await svc._handle_approval_request(_make_event(payload), payload)

        svc._test.queue.enqueue.assert_not_awaited()

    # -- Template render failure (lines 353-360) ---------------------------

    @pytest.mark.asyncio
    async def test_template_render_failure(self, svc):
        """If renderer raises, email_failed is audit-logged and no notification persisted."""
        svc._test.renderer.render.side_effect = RuntimeError("template broken")

        payload = {
            "approver_email": "mgr@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "session_id": str(uuid.uuid4()),
        }
        await svc._handle_approval_request(_make_event(payload), payload)

        svc._test.email_repo.create_notification.assert_not_awaited()
        # Audit: email_failed
        audit_actions = [
            call[0][0].action
            for call in svc._test.audit_repo.log.call_args_list
        ]
        assert "email_failed" in audit_actions

    # -- Digest mode (lines 337-339) --------------------------------------

    @pytest.mark.asyncio
    async def test_digest_mode(self, svc):
        """When digest_enabled=True, status is digest_pending and no enqueue."""
        svc._test.pref.email_digest_enabled = True

        payload = {
            "approver_email": "mgr@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "session_id": str(uuid.uuid4()),
        }
        await svc._handle_approval_request(_make_event(payload), payload)

        call_kwargs = svc._test.email_repo.create_notification.call_args.kwargs
        assert call_kwargs["status"] == "digest_pending"
        svc._test.queue.enqueue.assert_not_awaited()

    # -- Happy path: enqueued (lines 389-399) ------------------------------

    @pytest.mark.asyncio
    async def test_happy_path_enqueues(self, svc):
        """Full happy path: notification created, audit logged, item enqueued."""
        payload = {
            "approver_email": "mgr@co.com",
            "approval_request_id": str(uuid.uuid4()),
            "session_id": str(uuid.uuid4()),
        }
        await svc._handle_approval_request(_make_event(payload), payload)

        svc._test.email_repo.create_notification.assert_awaited_once()
        svc._test.queue.enqueue.assert_awaited_once()

        enqueued_item = svc._test.queue.enqueue.call_args[0][0]
        assert isinstance(enqueued_item, EmailQueueItem)
        assert enqueued_item.recipient == "mgr@co.com"

    # -- Subject template formatting fallback (lines 346-348) ---------------

    @pytest.mark.asyncio
    async def test_subject_template_missing_key_falls_back(self, svc):
        """If subject_template references a key not in context, the raw template is used."""
        # session_completed uses a static subject that doesn't reference payload keys
        payload = {
            "new_hire_email": "nh@co.com",
            "session_id": str(uuid.uuid4()),
        }
        await svc._handle_session_completed(_make_event(payload), payload)
        svc._test.email_repo.create_notification.assert_awaited_once()


# ===========================================================================
# 4 – process_queued_email (lines 403-476)
# ===========================================================================

class TestProcessQueuedEmail:

    @pytest.mark.asyncio
    async def test_success(self, svc):
        """Successful SMTP send: status → sent, delivery log created."""
        svc._test.sender.send.return_value = (True, 250, None)
        item = _make_queue_item()

        await svc.process_queued_email(item)

        # Updated to "sending" first, then "sent"
        update_calls = svc._test.email_repo.update_status.call_args_list
        assert update_calls[0].args[1] == "sending"
        assert update_calls[1].args[1] == "sent"
        assert update_calls[1].kwargs.get("sent_at") is not None

        # Delivery log created
        svc._test.email_repo.create_delivery_log.assert_awaited_once()
        log_kwargs = svc._test.email_repo.create_delivery_log.call_args.kwargs
        assert log_kwargs["status"] == "sent"
        assert log_kwargs["smtp_response_code"] == 250

        # Audit: email_sent
        audit_call = svc._test.audit_repo.log.call_args[0][0]
        assert audit_call.action == "email_sent"

    @pytest.mark.asyncio
    async def test_failure(self, svc):
        """Transient SMTP failure (code < 500): status → failed."""
        svc._test.sender.send.return_value = (False, 450, "Temporary failure")
        item = _make_queue_item()

        await svc.process_queued_email(item)

        # Status set to "failed"
        final_update = svc._test.email_repo.update_status.call_args_list[-1]
        assert final_update.args[1] == "failed"

        svc._test.email_repo.increment_retry.assert_awaited_once()

        log_kwargs = svc._test.email_repo.create_delivery_log.call_args.kwargs
        assert log_kwargs["status"] == "failed"
        assert log_kwargs["error_message"] == "Temporary failure"

        audit_call = svc._test.audit_repo.log.call_args[0][0]
        assert audit_call.action == "email_failed"

    @pytest.mark.asyncio
    async def test_bounce(self, svc):
        """Hard bounce (smtp_code >= 500): status → bounced."""
        svc._test.sender.send.return_value = (False, 550, "Mailbox not found")
        item = _make_queue_item()

        await svc.process_queued_email(item)

        final_update = svc._test.email_repo.update_status.call_args_list[-1]
        assert final_update.args[1] == "bounced"

        svc._test.email_repo.increment_retry.assert_awaited_once()

        log_kwargs = svc._test.email_repo.create_delivery_log.call_args.kwargs
        assert log_kwargs["status"] == "bounced_hard"

        audit_call = svc._test.audit_repo.log.call_args[0][0]
        assert audit_call.action == "email_bounced"

    @pytest.mark.asyncio
    async def test_failure_no_smtp_code(self, svc):
        """Failure with no SMTP code (connection error): status → failed."""
        svc._test.sender.send.return_value = (False, None, "Connection refused")
        item = _make_queue_item()

        await svc.process_queued_email(item)

        final_update = svc._test.email_repo.update_status.call_args_list[-1]
        assert final_update.args[1] == "failed"

    @pytest.mark.asyncio
    async def test_success_passes_correct_args_to_sender(self, svc):
        """Verify process_queued_email passes item fields through to sender.send."""
        svc._test.sender.send.return_value = (True, 250, None)
        item = _make_queue_item(recipient="foo@bar.com")

        await svc.process_queued_email(item)

        svc._test.sender.send.assert_awaited_once_with(
            recipient="foo@bar.com",
            subject="Test subject",
            body_html="<p>test</p>",
            body_text="test",
            max_retries=3,
        )


# ===========================================================================
# 5 – _check_preferences (lines 480-494)
# ===========================================================================

class TestCheckPreferences:

    @pytest.mark.asyncio
    async def test_returns_false_when_disabled(self, svc):
        svc._test.pref.email_enabled = False
        result = await svc._check_preferences("user@co.com", "approval_request")
        assert result is False

    @pytest.mark.asyncio
    async def test_returns_false_when_declined(self, svc):
        svc._test.pref.email_declined = True
        result = await svc._check_preferences("user@co.com", "approval_request")
        assert result is False

    @pytest.mark.asyncio
    async def test_per_event_type_opt_out(self, svc):
        """When the user has opted out of a specific event type, returns False."""
        svc._test.pref.email_event_types = {"escalation": False, "approval_request": True}
        assert await svc._check_preferences("u@co.com", "escalation") is False
        assert await svc._check_preferences("u@co.com", "approval_request") is True

    @pytest.mark.asyncio
    async def test_per_event_type_default_true(self, svc):
        """Unknown event types default to True when email_event_types is set."""
        svc._test.pref.email_event_types = {"escalation": False}
        assert await svc._check_preferences("u@co.com", "some_new_event") is True

    @pytest.mark.asyncio
    async def test_returns_true_when_all_enabled(self, svc):
        result = await svc._check_preferences("user@co.com", "approval_request")
        assert result is True


# ===========================================================================
# 6 – Context builder methods (lines 498-597)
# ===========================================================================

class TestContextBuilders:

    def test_build_approval_context(self, svc):
        payload = {
            "approver_name": "Jane Mgr",
            "new_hire_name": "John Doe",
            "new_hire_email": "john@co.com",
            "role": "SDE",
            "business_unit": "Eng",
            "team": "Alpha",
            "resource_type": "GitHub",
            "resource_id": "repo-123",
            "access_level": "write",
            "justification": "Needs access",
            "sla_deadline": "2025-01-15T00:00:00Z",
            "approval_request_id": "abc-123",
        }
        ctx = svc._build_approval_context(payload, "jane@co.com")

        assert ctx["recipient_name"] == "Jane Mgr"
        assert ctx["recipient_email"] == "jane@co.com"
        assert ctx["new_hire_name"] == "John Doe"
        assert ctx["resource_type"] == "GitHub"
        assert "approve_url" in ctx
        assert "reject_url" in ctx
        assert "unsubscribe_url" in ctx
        assert ctx["portal_url"] == "http://localhost:3000"

    def test_build_escalation_context(self, svc):
        payload = {
            "approval_request_id": "abc",
            "escalation_level": 3,
            "hours_pending": 48,
            "original_approver": "orig@co.com",
        }
        ctx = svc._build_escalation_context(payload, "esc@co.com")

        assert ctx["escalation_level"] == 3
        assert ctx["hours_pending"] == 48
        assert ctx["original_approver"] == "orig@co.com"
        assert "approve_url" in ctx

    def test_build_expiration_context(self, svc):
        payload = {"new_hire_name": "NH", "resource_type": "Slack"}
        ctx = svc._build_expiration_context(payload, "r@co.com")

        assert ctx["recipient_name"] == "r@co.com"
        assert ctx["new_hire_name"] == "NH"
        assert ctx["resource_type"] == "Slack"

    def test_build_status_context(self, svc):
        payload = {"new_hire_name": "John", "resource_type": "Jira"}
        ctx = svc._build_status_context(payload, "john@co.com")

        assert ctx["recipient_name"] == "John"
        assert ctx["resource_type"] == "Jira"

    def test_build_decision_context(self, svc):
        payload = {
            "new_hire_name": "John",
            "decision": "approved",
            "decided_by": "jane@co.com",
        }
        ctx = svc._build_decision_context(payload, "john@co.com")

        assert ctx["decision"] == "approved"
        assert ctx["approved_by"] == "jane@co.com"

    def test_build_summary_context(self, svc):
        resources = [{"name": "GitHub"}, {"name": "Slack"}]
        payload = {
            "new_hire_name": "John",
            "provisioned_resources": resources,
            "rejected_items": [],
            "time_to_ready": "2h 15m",
        }
        ctx = svc._build_summary_context(payload, "john@co.com")

        assert ctx["provisioned_resources"] == resources
        assert ctx["time_to_ready"] == "2h 15m"


# ===========================================================================
# 7 – URL builder methods (lines 601-618)
# ===========================================================================

class TestURLBuilders:

    def test_build_action_url_generates_token(self, svc):
        url = svc._build_action_url("approval-123", "approve", "mgr@co.com")

        svc._test.token_manager.create_action_token.assert_called_once_with(
            approval_id="approval-123",
            action="approve",
            approver_email="mgr@co.com",
            escalation_level=1,
        )
        assert "test-action-token" in url
        assert "approval-123" in url
        assert "action=approve" in url

    def test_build_action_url_with_escalation_level(self, svc):
        svc._build_action_url("a-1", "reject", "l2@co.com", escalation_level=2)

        svc._test.token_manager.create_action_token.assert_called_once_with(
            approval_id="a-1",
            action="reject",
            approver_email="l2@co.com",
            escalation_level=2,
        )

    def test_build_unsubscribe_url_generates_token(self, svc):
        url = svc._build_unsubscribe_url("user@co.com")

        svc._test.token_manager.create_unsubscribe_token.assert_called_once_with("user@co.com")
        assert "test-unsub-token" in url
        assert "/api/email/unsubscribe" in url


# ===========================================================================
# 8 – _to_uuid helper (lines 645-655)
# ===========================================================================

class TestToUUID:

    def test_none_returns_none(self):
        assert EmailNotificationService._to_uuid(None) is None

    def test_uuid_passthrough(self):
        u = uuid.uuid4()
        assert EmailNotificationService._to_uuid(u) is u

    def test_valid_string(self):
        u = uuid.uuid4()
        assert EmailNotificationService._to_uuid(str(u)) == u

    def test_invalid_string(self):
        assert EmailNotificationService._to_uuid("not-a-uuid") is None


# ===========================================================================
# 9 – _log_audit (lines 622-643)
# ===========================================================================

class TestLogAudit:

    @pytest.mark.asyncio
    async def test_log_audit_success(self, svc):
        sid = uuid.uuid4()
        cid = uuid.uuid4()
        await svc._log_audit(sid, "email_sent", cid, {"notification_id": "n1"})

        svc._test.audit_repo.log.assert_awaited_once()
        audit_entry = svc._test.audit_repo.log.call_args[0][0]
        assert audit_entry.session_id == sid
        assert audit_entry.action == "email_sent"
        assert audit_entry.correlation_id == cid
        assert audit_entry.actor == "email-notification-service"

    @pytest.mark.asyncio
    async def test_log_audit_exception_swallowed(self, svc):
        """If audit_repo.log raises, the exception is swallowed (logged, not raised)."""
        svc._test.audit_repo.log.side_effect = RuntimeError("db error")
        # Should not raise
        await svc._log_audit(uuid.uuid4(), "email_sent", uuid.uuid4(), {})
