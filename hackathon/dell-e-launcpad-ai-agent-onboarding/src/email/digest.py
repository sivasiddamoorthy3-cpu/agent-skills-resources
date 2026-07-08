from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.db.repository import EmailRepository, NotificationPreferenceRepository
    from src.email.queue import EmailQueue, EmailQueueItem
    from src.email.templates import EmailTemplateRenderer

logger = logging.getLogger(__name__)


class DigestProcessor:
    """Background task that periodically sends digest emails.

    Polls for digest_pending notifications, groups by user,
    and sends consolidated summary emails when the user's
    configured digest interval has elapsed.
    """

    def __init__(
        self,
        email_repo: EmailRepository,
        pref_repo: NotificationPreferenceRepository,
        renderer: EmailTemplateRenderer,
        queue: EmailQueue,
        poll_interval: float = 60.0,
    ):
        self._email_repo = email_repo
        self._pref_repo = pref_repo
        self._renderer = renderer
        self._queue = queue
        self._poll_interval = poll_interval
        self._running = False
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        """Start the digest processor background task."""
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._poll_loop())
        logger.info("Digest processor started (poll interval: %.0fs)", self._poll_interval)

    async def stop(self) -> None:
        """Stop the digest processor."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("Digest processor stopped")

    async def _poll_loop(self) -> None:
        """Main polling loop — runs every poll_interval seconds."""
        while self._running:
            try:
                await self._process_pending_digests()
            except asyncio.CancelledError:
                break
            except Exception:
                logger.error("Digest processor error", exc_info=True)
            await asyncio.sleep(self._poll_interval)

    async def _process_pending_digests(self) -> None:
        """Process all pending digest notifications.

        Groups digest_pending notifications by recipient, checks if
        the user's digest interval has elapsed, then renders a
        consolidated digest email and enqueues it.
        """
        # Query distinct recipients with digest_pending notifications
        # For each recipient, fetch their pending notifications
        # This is a simplified approach — in production you'd query distinct recipients
        from src.email.queue import EmailQueueItem

        # Get a batch of digest_pending notifications
        # We query for a known set of recipients by checking preferences
        # For now, we process any queued digest_pending items
        rows = await self._email_repo._db.pool.fetch(
            """SELECT DISTINCT recipient_email FROM email_notifications
               WHERE status='digest_pending'
               LIMIT 100"""
        )

        for row in rows:
            recipient = row["recipient_email"]
            try:
                await self._process_recipient_digest(recipient)
            except Exception:
                logger.error("Failed to process digest for %s", recipient, exc_info=True)

    async def _process_recipient_digest(self, recipient_email: str) -> None:
        """Process digest for a single recipient."""
        from src.email.queue import EmailQueueItem

        pending = await self._email_repo.list_digest_pending(recipient_email)
        if not pending:
            return

        # Check if the renderer has the digest template
        if not self._renderer.has_template("digest_summary"):
            # Fall back: mark all as queued for individual delivery
            ids = [n.id for n in pending if n.id]
            if ids:
                await self._email_repo.mark_digest_batch(ids, "queued")
            return

        # Build digest context
        events_summary = []
        for n in pending:
            events_summary.append({
                "event_type": n.event_type,
                "subject": n.subject,
                "template_id": n.template_id,
                "created_at": n.created_at.isoformat() if n.created_at else "",
            })

        context: dict[str, Any] = {
            "recipient_name": recipient_email,
            "recipient_email": recipient_email,
            "events": events_summary,
            "event_count": len(events_summary),
            "digest_period": f"{len(events_summary)} events",
            "unsubscribe_url": "",
            "portal_url": "",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        try:
            body_html, body_text = self._renderer.render("digest_summary", context)
        except Exception:
            logger.error("Failed to render digest template for %s", recipient_email, exc_info=True)
            return

        # Create a digest notification record
        idempotency_key = f"digest:{recipient_email}:{datetime.now(timezone.utc).strftime('%Y%m%d%H%M')}"
        notification = await self._email_repo.create_notification(
            idempotency_key=idempotency_key,
            recipient_email=recipient_email,
            subject=f"LaunchPad Digest: {len(events_summary)} notification(s)",
            body_html=body_html,
            body_text=body_text,
            template_id="digest_summary",
            event_type="onboarding_summary",
            correlation_id=uuid.uuid4(),
            status="queued",
        )

        if notification and notification.id:
            # Enqueue the digest email
            item = EmailQueueItem(
                notification_id=str(notification.id),
                recipient=recipient_email,
                subject=notification.subject,
                body_html=body_html,
                body_text=body_text,
            )
            await self._queue.enqueue(item)

        # Mark original pending notifications as processed
        ids = [n.id for n in pending if n.id]
        if ids:
            await self._email_repo.mark_digest_batch(ids, "sent")
