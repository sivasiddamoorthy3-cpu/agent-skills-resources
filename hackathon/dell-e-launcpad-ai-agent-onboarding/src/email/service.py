"""EmailNotificationService — orchestrator for the email notification system.

Handles event dispatch routing, template rendering, queue submission,
idempotency checks, preference checks, dry-run suppression, pre-send
approval status validation, and audit logging.

All email operations are fire-and-forget (FR-010) — errors are logged
but never block the onboarding pipeline.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Optional

from opentelemetry import trace

from src.db.models import AuditLog, EmailNotification
from src.email.queue import EmailQueueItem

if TYPE_CHECKING:
    from src.db.repository import (
        ApprovalRepository,
        AuditRepository,
        EmailRepository,
        NotificationPreferenceRepository,
    )
    from src.email.config import EmailSettings
    from src.email.queue import EmailQueue
    from src.email.sender import AsyncSMTPSender
    from src.email.templates import EmailTemplateRenderer
    from src.email.tokens import SignedTokenManager

logger = logging.getLogger(__name__)
tracer = trace.get_tracer("email.service")

# Valid event types for routing
VALID_EVENT_TYPES = frozenset({
    "approval_request",
    "approval_decision",
    "escalation",
    "expiration",
    "status_update",
    "onboarding_summary",
})

# Maps event types to template IDs
EVENT_TEMPLATE_MAP: dict[str, str] = {
    "approval_request": "approval_request",
    "escalation_l2": "escalation_l2",
    "escalation_l3": "escalation_l3",
    "expiration": "expiration",
    "approval_approved": "approval_approved",
    "approval_rejected": "approval_rejected",
    "status_pending": "status_pending",
    "onboarding_summary": "onboarding_summary",
}


class EmailNotificationService:
    """Orchestrator for email notification lifecycle.

    Responsibilities:
      1. Receive events from the EventBus
      2. Check user email preferences (email_enabled, per-event opt-out)
      3. Check idempotency (prevent duplicate sends)
      4. Check dry-run mode (suppress emails for dry-run sessions)
      5. Pre-send approval status validation (FR-014)
      6. Render email templates
      7. Persist EmailNotification record
      8. Enqueue for async delivery
      9. Log audit trail entries
    """

    def __init__(
        self,
        settings: EmailSettings,
        email_repo: EmailRepository,
        pref_repo: NotificationPreferenceRepository,
        approval_repo: ApprovalRepository,
        audit_repo: AuditRepository,
        sender: AsyncSMTPSender,
        queue: EmailQueue,
        renderer: EmailTemplateRenderer,
        token_manager: SignedTokenManager,
        portal_url: str = "http://localhost:3000",
    ):
        self._settings = settings
        self._email_repo = email_repo
        self._pref_repo = pref_repo
        self._approval_repo = approval_repo
        self._audit_repo = audit_repo
        self._sender = sender
        self._queue = queue
        self._renderer = renderer
        self._token_manager = token_manager
        self._portal_url = portal_url

    # ── Public: Event Bus Callback ───────────────────────────────

    async def handle_event(self, topic: str, event: Any) -> None:
        """EventBus delivery callback. Routes events to the appropriate handler.

        This is fire-and-forget (FR-010): errors are logged, never raised.
        """
        if not self._queue:
            return

        try:
            payload = event.payload if hasattr(event, "payload") else {}
            event_type = payload.get("email_event_type") or topic

            if event_type == "approval_request_created":
                await self._handle_approval_request(event, payload)
            elif event_type == "approval_escalated":
                await self._handle_escalation(event, payload)
            elif event_type == "approval_expired":
                await self._handle_expiration(event, payload)
            elif event_type == "approval_status_pending":
                await self._handle_status_pending(event, payload)
            elif event_type == "approval_decided":
                await self._handle_approval_decided(event, payload)
            elif event_type == "session_completed":
                await self._handle_session_completed(event, payload)
            # Ignore events we don't handle
        except Exception:
            logger.exception("Email notification handler failed for topic=%s", topic)

    # ── Internal: Event Handlers ─────────────────────────────────

    async def _handle_approval_request(self, event: Any, payload: dict) -> None:
        """US1: Manager receives email when approval is requested."""
        recipient_email = payload.get("approver_email", "")
        approval_id = payload.get("approval_request_id", "")
        session_id = payload.get("session_id")
        correlation_id = getattr(event, "correlation_id", uuid.uuid4())

        if not recipient_email or not approval_id:
            logger.warning("approval_request_created missing approver_email or approval_request_id")
            return

        idempotency_key = f"{approval_id}:approval_request:1"

        await self._send_email(
            recipient_email=recipient_email,
            template_id="approval_request",
            event_type="approval_request",
            idempotency_key=idempotency_key,
            approval_request_id=self._to_uuid(approval_id),
            session_id=self._to_uuid(session_id),
            correlation_id=correlation_id,
            context=self._build_approval_context(payload, recipient_email),
            subject_template="Action Required: Approval needed for {new_hire_name}",
            payload=payload,
        )

    async def _handle_escalation(self, event: Any, payload: dict) -> None:
        """US2: Escalation recipient gets email at each level."""
        recipient_email = payload.get("new_approver_email", "")
        approval_id = payload.get("approval_request_id", "")
        escalation_level = payload.get("escalation_level", 2)
        session_id = payload.get("session_id")
        correlation_id = getattr(event, "correlation_id", uuid.uuid4())

        if not recipient_email or not approval_id:
            return

        template_id = f"escalation_l{escalation_level}"
        idempotency_key = f"{approval_id}:escalation:{escalation_level}"

        await self._send_email(
            recipient_email=recipient_email,
            template_id=template_id,
            event_type="escalation",
            idempotency_key=idempotency_key,
            approval_request_id=self._to_uuid(approval_id),
            session_id=self._to_uuid(session_id),
            correlation_id=correlation_id,
            context=self._build_escalation_context(payload, recipient_email),
            subject_template="Escalation (L{escalation_level}): Approval pending for {new_hire_name}",
            payload=payload,
        )

    async def _handle_expiration(self, event: Any, payload: dict) -> None:
        """US2: All parties notified on approval expiration."""
        approval_id = payload.get("approval_request_id", "")
        session_id = payload.get("session_id")
        recipients = payload.get("recipients", [])
        correlation_id = getattr(event, "correlation_id", uuid.uuid4())

        for recipient_email in recipients:
            idempotency_key = f"{approval_id}:expiration:{recipient_email}"
            await self._send_email(
                recipient_email=recipient_email,
                template_id="expiration",
                event_type="expiration",
                idempotency_key=idempotency_key,
                approval_request_id=self._to_uuid(approval_id),
                session_id=self._to_uuid(session_id),
                correlation_id=correlation_id,
                context=self._build_expiration_context(payload, recipient_email),
                subject_template="Approval Expired: {resource_type} for {new_hire_name}",
                payload=payload,
            )

    async def _handle_status_pending(self, event: Any, payload: dict) -> None:
        """US3: New hire notified that approval is pending."""
        recipient_email = payload.get("new_hire_email", "")
        approval_id = payload.get("approval_request_id", "")
        session_id = payload.get("session_id")
        correlation_id = getattr(event, "correlation_id", uuid.uuid4())

        if not recipient_email:
            return

        idempotency_key = f"{approval_id}:status_update:pending"

        await self._send_email(
            recipient_email=recipient_email,
            template_id="status_pending",
            event_type="status_update",
            idempotency_key=idempotency_key,
            approval_request_id=self._to_uuid(approval_id),
            session_id=self._to_uuid(session_id),
            correlation_id=correlation_id,
            context=self._build_status_context(payload, recipient_email),
            subject_template="Your onboarding is pending approval",
            payload=payload,
        )

    async def _handle_approval_decided(self, event: Any, payload: dict) -> None:
        """US3: New hire notified of approval decision."""
        recipient_email = payload.get("new_hire_email", "")
        approval_id = payload.get("approval_request_id", "")
        decision = payload.get("decision", "")
        session_id = payload.get("session_id")
        correlation_id = getattr(event, "correlation_id", uuid.uuid4())

        if not recipient_email or not decision:
            return

        template_id = f"approval_{decision}"
        idempotency_key = f"{approval_id}:approval_decision:{decision}"

        subject_map = {
            "approved": "Good news: Your {resource_type} access has been approved",
            "rejected": "Update: Your {resource_type} access request was not approved",
        }
        subject_template = subject_map.get(decision, "Approval update for your onboarding")

        await self._send_email(
            recipient_email=recipient_email,
            template_id=template_id,
            event_type="approval_decision",
            idempotency_key=idempotency_key,
            approval_request_id=self._to_uuid(approval_id),
            session_id=self._to_uuid(session_id),
            correlation_id=correlation_id,
            context=self._build_decision_context(payload, recipient_email),
            subject_template=subject_template,
            payload=payload,
        )

    async def _handle_session_completed(self, event: Any, payload: dict) -> None:
        """US3: New hire receives onboarding summary."""
        recipient_email = payload.get("new_hire_email", "")
        session_id = payload.get("session_id")
        correlation_id = getattr(event, "correlation_id", uuid.uuid4())

        if not recipient_email:
            return

        idempotency_key = f"{session_id}:onboarding_summary:1"

        await self._send_email(
            recipient_email=recipient_email,
            template_id="onboarding_summary",
            event_type="onboarding_summary",
            idempotency_key=idempotency_key,
            approval_request_id=None,
            session_id=self._to_uuid(session_id),
            correlation_id=correlation_id,
            context=self._build_summary_context(payload, recipient_email),
            subject_template="Welcome aboard! Your onboarding is complete",
            payload=payload,
        )

    # ── Core: Send Email Pipeline ────────────────────────────────

    async def _send_email(
        self,
        recipient_email: str,
        template_id: str,
        event_type: str,
        idempotency_key: str,
        correlation_id: uuid.UUID,
        context: dict[str, Any],
        subject_template: str,
        payload: dict[str, Any],
        approval_request_id: Optional[uuid.UUID] = None,
        session_id: Optional[uuid.UUID] = None,
    ) -> None:
        """Core email pipeline: preference check → idempotency → render → persist → enqueue."""

        # 1. Check user email preferences
        with tracer.start_as_current_span("email.preference_check", attributes={
            "email.recipient": recipient_email, "email.event_type": event_type,
        }) as pref_span:
            if not await self._check_preferences(recipient_email, event_type):
                pref_span.set_attribute("email.suppressed", True)
                pref_span.set_attribute("email.suppressed_reason", "user_opted_out")
                await self._log_audit(
                    session_id, "email_suppressed", correlation_id,
                    {"reason": "user_opted_out", "recipient": recipient_email, "event_type": event_type},
                )
                return

        # 2. Check dry-run mode (FR-009)
        if payload.get("dry_run", False):
            await self._log_audit(
                session_id, "email_suppressed", correlation_id,
                {"reason": "dry_run", "recipient": recipient_email, "template_id": template_id},
            )
            logger.info("Email suppressed (dry-run): %s → %s", template_id, recipient_email)
            return

        # 3. Pre-send approval status check (FR-014)
        if approval_request_id and event_type in ("approval_request", "escalation"):
            request = await self._approval_repo.get(approval_request_id)
            if request and request.status not in ("pending",):
                await self._log_audit(
                    session_id, "email_suppressed", correlation_id,
                    {"reason": "stale_approval_status", "current_status": request.status,
                     "recipient": recipient_email},
                )
                logger.info("Email suppressed (stale status %s): %s", request.status, idempotency_key)
                return

        # 4. Check digest mode
        pref = await self._pref_repo.get_or_create(recipient_email)
        initial_status = "digest_pending" if pref.email_digest_enabled else "queued"

        # 5. Render template
        with tracer.start_as_current_span("email.render", attributes={
            "email.template_id": template_id, "email.recipient": recipient_email,
        }) as render_span:
            try:
                subject = subject_template.format(**{k: v for k, v in context.items() if isinstance(v, str)})
            except (KeyError, IndexError):
                subject = subject_template

            try:
                body_html, body_text = self._renderer.render(template_id, context)
                render_span.set_attribute("email.render_success", True)
            except Exception:
                logger.exception("Template render failed for %s", template_id)
                render_span.set_attribute("email.render_success", False)
                await self._log_audit(
                    session_id, "email_failed", correlation_id,
                    {"reason": "template_render_error", "template_id": template_id},
                )
                return

        # 6. Persist to DB (idempotency handled by UNIQUE constraint)
        notification = await self._email_repo.create_notification(
            idempotency_key=idempotency_key,
            recipient_email=recipient_email,
            subject=subject,
            body_html=body_html,
            body_text=body_text,
            template_id=template_id,
            event_type=event_type,
            correlation_id=correlation_id,
            approval_request_id=approval_request_id,
            session_id=session_id,
            status=initial_status,
        )

        if notification is None:
            # Idempotency conflict — duplicate event, skip
            logger.debug("Duplicate email suppressed: %s", idempotency_key)
            return

        await self._log_audit(
            session_id, "email_queued", correlation_id,
            {"notification_id": str(notification.id), "recipient": recipient_email,
             "template_id": template_id, "event_type": event_type},
        )

        # 7. Enqueue for delivery (unless digest mode)
        if initial_status == "queued":
            item = EmailQueueItem(
                notification_id=str(notification.id),
                recipient=recipient_email,
                subject=subject,
                body_html=body_html,
                body_text=body_text,
                max_retries=notification.max_retries,
                metadata={"event_type": event_type, "template_id": template_id},
            )
            await self._queue.enqueue(item)

    # ── Queue Consumer Callback ──────────────────────────────────

    async def process_queued_email(self, item: EmailQueueItem) -> None:
        """Called by EmailQueue consumer to send an email through SMTP."""
        notification_id = uuid.UUID(item.notification_id)

        with tracer.start_as_current_span("email.delivery", attributes={
            "email.notification_id": str(notification_id),
            "email.recipient": item.recipient,
        }) as delivery_span:
            # Update status to 'sending'
            await self._email_repo.update_status(notification_id, "sending")

            # Attempt SMTP send
            success, smtp_code, error_msg = await self._sender.send(
                recipient=item.recipient,
                subject=item.subject,
                body_html=item.body_html,
                body_text=item.body_text,
                max_retries=item.max_retries,
            )

            now = datetime.now(timezone.utc)
            notification = await self._email_repo.get_notification(notification_id)
            attempt_number = (notification.retry_count if notification else 0) + 1

            if success:
                await self._email_repo.update_status(notification_id, "sent", sent_at=now)
                await self._email_repo.create_delivery_log(
                    notification_id=notification_id,
                    attempt_number=attempt_number,
                    status="sent",
                    smtp_response_code=smtp_code,
                )
                delivery_span.set_attribute("email.delivery_status", "sent")
                delivery_span.set_attribute("email.smtp_code", smtp_code or 250)
                await self._log_audit(
                    notification.session_id if notification else None,
                    "email_sent",
                    notification.correlation_id if notification else uuid.uuid4(),
                    {"notification_id": str(notification_id), "recipient": item.recipient},
                )
            else:
                # Determine if permanent or transient failure
                is_bounce = smtp_code is not None and smtp_code >= 500
                log_status = "bounced_hard" if is_bounce else "failed"

                await self._email_repo.create_delivery_log(
                    notification_id=notification_id,
                    attempt_number=attempt_number,
                    status=log_status,
                    smtp_response_code=smtp_code,
                    error_message=error_msg,
                )
                await self._email_repo.increment_retry(notification_id)

                final_status = "bounced" if is_bounce else "failed"
                await self._email_repo.update_status(notification_id, final_status)

                delivery_span.set_attribute("email.delivery_status", final_status)
                if smtp_code:
                    delivery_span.set_attribute("email.smtp_code", smtp_code)
                if is_bounce:
                    delivery_span.add_event("email.bounce", {
                        "smtp_code": smtp_code or 0,
                        "error": error_msg or "",
                    })

                audit_action = "email_bounced" if is_bounce else "email_failed"
                await self._log_audit(
                    notification.session_id if notification else None,
                    audit_action,
                    notification.correlation_id if notification else uuid.uuid4(),
                    {"notification_id": str(notification_id), "recipient": item.recipient,
                     "smtp_code": smtp_code, "error": error_msg},
                )

    # ── Helpers: Preference Checking ─────────────────────────────

    async def _check_preferences(self, recipient_email: str, event_type: str) -> bool:
        """Check if the user has email enabled and has not opted out of this event type."""
        pref = await self._pref_repo.get_or_create(recipient_email)

        if not pref.email_enabled:
            return False

        if pref.email_declined:
            return False

        # Per-event-type check (null = all enabled, opt-out model per FR-015)
        if pref.email_event_types is not None:
            return pref.email_event_types.get(event_type, True)

        return True

    # ── Helpers: Context Builders ─────────────────────────────────

    def _build_approval_context(self, payload: dict, recipient_email: str) -> dict[str, Any]:
        """Build template context for approval_request email."""
        approval_id = payload.get("approval_request_id", "")
        return {
            "recipient_name": payload.get("approver_name", recipient_email),
            "recipient_email": recipient_email,
            "new_hire_name": payload.get("new_hire_name", "New Hire"),
            "new_hire_email": payload.get("new_hire_email", ""),
            "role": payload.get("role", ""),
            "business_unit": payload.get("business_unit", ""),
            "team": payload.get("team", ""),
            "resource_type": payload.get("resource_type", ""),
            "resource_id": payload.get("resource_id", ""),
            "access_level": payload.get("access_level", ""),
            "justification": payload.get("justification", ""),
            "sla_deadline": payload.get("sla_deadline", ""),
            "approve_url": self._build_action_url(approval_id, "approve", recipient_email),
            "reject_url": self._build_action_url(approval_id, "reject", recipient_email),
            "unsubscribe_url": self._build_unsubscribe_url(recipient_email),
            "portal_url": self._portal_url,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def _build_escalation_context(self, payload: dict, recipient_email: str) -> dict[str, Any]:
        approval_id = payload.get("approval_request_id", "")
        escalation_level = payload.get("escalation_level", 2)
        return {
            "recipient_name": payload.get("approver_name", recipient_email),
            "recipient_email": recipient_email,
            "new_hire_name": payload.get("new_hire_name", "New Hire"),
            "new_hire_email": payload.get("new_hire_email", ""),
            "resource_type": payload.get("resource_type", ""),
            "resource_id": payload.get("resource_id", ""),
            "access_level": payload.get("access_level", ""),
            "escalation_level": escalation_level,
            "hours_pending": payload.get("hours_pending", 0),
            "original_approver": payload.get("original_approver", ""),
            "previous_approver": payload.get("previous_approver", ""),
            "escalation_history": payload.get("escalation_history", []),
            "sla_deadline": payload.get("sla_deadline", ""),
            "approve_url": self._build_action_url(approval_id, "approve", recipient_email, escalation_level),
            "reject_url": self._build_action_url(approval_id, "reject", recipient_email, escalation_level),
            "unsubscribe_url": self._build_unsubscribe_url(recipient_email),
            "portal_url": self._portal_url,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def _build_expiration_context(self, payload: dict, recipient_email: str) -> dict[str, Any]:
        return {
            "recipient_name": recipient_email,
            "recipient_email": recipient_email,
            "new_hire_name": payload.get("new_hire_name", "New Hire"),
            "resource_type": payload.get("resource_type", ""),
            "resource_id": payload.get("resource_id", ""),
            "total_hours_pending": payload.get("total_hours_pending", 0),
            "escalation_history": payload.get("escalation_history", []),
            "unsubscribe_url": self._build_unsubscribe_url(recipient_email),
            "portal_url": self._portal_url,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def _build_status_context(self, payload: dict, recipient_email: str) -> dict[str, Any]:
        return {
            "recipient_name": payload.get("new_hire_name", recipient_email),
            "recipient_email": recipient_email,
            "resource_type": payload.get("resource_type", ""),
            "resource_id": payload.get("resource_id", ""),
            "estimated_timeline": payload.get("estimated_timeline", ""),
            "unsubscribe_url": self._build_unsubscribe_url(recipient_email),
            "portal_url": self._portal_url,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def _build_decision_context(self, payload: dict, recipient_email: str) -> dict[str, Any]:
        return {
            "recipient_name": payload.get("new_hire_name", recipient_email),
            "recipient_email": recipient_email,
            "resource_type": payload.get("resource_type", ""),
            "resource_id": payload.get("resource_id", ""),
            "access_level": payload.get("access_level", ""),
            "decision": payload.get("decision", ""),
            "approved_by": payload.get("decided_by", ""),
            "rejected_by": payload.get("decided_by", ""),
            "rejection_reason": payload.get("rejection_reason", ""),
            "unsubscribe_url": self._build_unsubscribe_url(recipient_email),
            "portal_url": self._portal_url,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def _build_summary_context(self, payload: dict, recipient_email: str) -> dict[str, Any]:
        return {
            "recipient_name": payload.get("new_hire_name", recipient_email),
            "recipient_email": recipient_email,
            "provisioned_resources": payload.get("provisioned_resources", []),
            "rejected_items": payload.get("rejected_items", []),
            "time_to_ready": payload.get("time_to_ready", ""),
            "unsubscribe_url": self._build_unsubscribe_url(recipient_email),
            "portal_url": self._portal_url,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    # ── Helpers: URL Builders ────────────────────────────────────

    def _build_action_url(
        self,
        approval_id: str,
        action: str,
        approver_email: str,
        escalation_level: int = 1,
    ) -> str:
        token = self._token_manager.create_action_token(
            approval_id=str(approval_id),
            action=action,
            approver_email=approver_email,
            escalation_level=escalation_level,
        )
        return f"{self._portal_url}/api/approvals/{approval_id}/action?token={token}&action={action}"

    def _build_unsubscribe_url(self, email: str) -> str:
        token = self._token_manager.create_unsubscribe_token(email)
        return f"{self._portal_url}/api/email/unsubscribe?token={token}"

    # ── Helpers: Audit & Utils ───────────────────────────────────

    async def _log_audit(
        self,
        session_id: Optional[uuid.UUID],
        action: str,
        correlation_id: uuid.UUID,
        details: dict[str, Any],
    ) -> None:
        """Log an audit entry for email operations."""
        try:
            await self._audit_repo.log(AuditLog(
                session_id=session_id,
                action=action,
                actor="email-notification-service",
                actor_type="system",
                target_resource=details.get("notification_id", ""),
                target_system="email",
                status="success" if "sent" in action or "queued" in action else "info",
                details=details,
                correlation_id=correlation_id,
            ))
        except Exception:
            logger.exception("Failed to log audit entry for %s", action)

    @staticmethod
    def _to_uuid(value: Any) -> Optional[uuid.UUID]:
        """Safely convert a string or UUID to UUID, returning None on failure."""
        if value is None:
            return None
        if isinstance(value, uuid.UUID):
            return value
        try:
            return uuid.UUID(str(value))
        except (ValueError, AttributeError):
            return None
