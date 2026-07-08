"""Unit tests for DigestProcessor (src/email/digest.py)."""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.email.digest import DigestProcessor
from src.email.queue import EmailQueueItem


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_notification(
    event_type: str = "approval_request",
    subject: str = "Test Subject",
    template_id: str = "approval_request",
    created_at: datetime | None = None,
    notification_id: uuid.UUID | None = None,
) -> MagicMock:
    """Create a mock notification object resembling a DB row."""
    n = MagicMock()
    n.id = notification_id or uuid.uuid4()
    n.event_type = event_type
    n.subject = subject
    n.template_id = template_id
    n.created_at = created_at or datetime.now(timezone.utc)
    return n


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def digest_deps():
    """Return the four mock dependencies for DigestProcessor."""
    email_repo = AsyncMock()
    pref_repo = AsyncMock()
    renderer = MagicMock()
    queue = AsyncMock()

    # Mock the _db.pool.fetch path used by _process_pending_digests
    email_repo._db = MagicMock()
    email_repo._db.pool = MagicMock()
    email_repo._db.pool.fetch = AsyncMock(return_value=[])

    return email_repo, pref_repo, renderer, queue


@pytest.fixture
def processor(digest_deps):
    """Return a DigestProcessor wired to mock dependencies with a short poll interval."""
    email_repo, pref_repo, renderer, queue = digest_deps
    return DigestProcessor(
        email_repo=email_repo,
        pref_repo=pref_repo,
        renderer=renderer,
        queue=queue,
        poll_interval=0.05,  # very short for tests
    )


# ---------------------------------------------------------------------------
# 1. start() creates a task
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_start_creates_task(digest_deps):
    """start() should set _running=True and create a background task."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue, poll_interval=60.0)

    await proc.start()

    assert proc._running is True
    assert proc._task is not None
    assert not proc._task.done()

    await proc.stop()


# ---------------------------------------------------------------------------
# 2. start() is idempotent
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_start_idempotent(digest_deps):
    """Calling start() twice should not create a second task."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue, poll_interval=60.0)

    await proc.start()
    first_task = proc._task

    await proc.start()  # second call — should be a no-op
    assert proc._task is first_task

    await proc.stop()


# ---------------------------------------------------------------------------
# 3. stop() cancels the task
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_stop_cancels_task(digest_deps):
    """After stop(), _running should be False and _task should be None."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue, poll_interval=60.0)

    await proc.start()
    assert proc._running is True
    assert proc._task is not None

    await proc.stop()

    assert proc._running is False
    assert proc._task is None


# ---------------------------------------------------------------------------
# 4. stop() when not started is safe
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_stop_when_not_started(digest_deps):
    """Calling stop() without a prior start() should not raise."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    # Should complete without error
    await proc.stop()

    assert proc._running is False
    assert proc._task is None


# ---------------------------------------------------------------------------
# 5. _poll_loop calls _process_pending_digests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_poll_loop_calls_process_pending(digest_deps):
    """The polling loop should invoke _process_pending_digests at least once."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue, poll_interval=0.01)

    with patch.object(proc, "_process_pending_digests", new_callable=AsyncMock) as mock_ppd:
        await proc.start()
        # Give the loop time to run at least once
        await asyncio.sleep(0.1)
        await proc.stop()

    assert mock_ppd.call_count >= 1


# ---------------------------------------------------------------------------
# 6. _poll_loop handles exceptions without dying
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_poll_loop_handles_exception(digest_deps):
    """If _process_pending_digests raises, the loop should continue running."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue, poll_interval=0.01)

    call_count = 0

    async def _flaky():
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError("transient error")
        # second call succeeds

    with patch.object(proc, "_process_pending_digests", side_effect=_flaky):
        await proc.start()
        await asyncio.sleep(0.15)
        await proc.stop()

    # Should have been called more than once (survived the first error)
    assert call_count >= 2


# ---------------------------------------------------------------------------
# 7. _process_pending_digests queries recipients
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_pending_digests_queries_recipients(digest_deps):
    """_process_pending_digests should execute the SQL query on _db.pool.fetch."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    email_repo._db.pool.fetch.return_value = []

    await proc._process_pending_digests()

    email_repo._db.pool.fetch.assert_called_once()
    sql_arg = email_repo._db.pool.fetch.call_args[0][0]
    assert "digest_pending" in sql_arg
    assert "recipient_email" in sql_arg


# ---------------------------------------------------------------------------
# 8. _process_pending_digests processes each recipient
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_pending_digests_processes_each_recipient(digest_deps):
    """Each distinct recipient row should trigger _process_recipient_digest."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    email_repo._db.pool.fetch.return_value = [
        {"recipient_email": "alice@example.com"},
        {"recipient_email": "bob@example.com"},
    ]

    with patch.object(proc, "_process_recipient_digest", new_callable=AsyncMock) as mock_prd:
        await proc._process_pending_digests()

    assert mock_prd.call_count == 2
    mock_prd.assert_any_call("alice@example.com")
    mock_prd.assert_any_call("bob@example.com")


# ---------------------------------------------------------------------------
# 9. _process_pending_digests handles per-recipient errors
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_pending_digests_handles_recipient_error(digest_deps):
    """If one recipient fails, the other should still be processed."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    email_repo._db.pool.fetch.return_value = [
        {"recipient_email": "alice@example.com"},
        {"recipient_email": "bob@example.com"},
    ]

    processed = []

    async def _process_side_effect(recipient_email: str):
        if recipient_email == "alice@example.com":
            raise RuntimeError("alice failed")
        processed.append(recipient_email)

    with patch.object(proc, "_process_recipient_digest", side_effect=_process_side_effect):
        await proc._process_pending_digests()

    # Bob should still have been processed
    assert "bob@example.com" in processed


# ---------------------------------------------------------------------------
# 10. _process_recipient_digest — no pending returns early
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_recipient_digest_no_pending_returns_early(digest_deps):
    """When list_digest_pending returns [], no further action is taken."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    email_repo.list_digest_pending.return_value = []

    await proc._process_recipient_digest("nobody@example.com")

    # Renderer should not be consulted, no notifications created
    renderer.has_template.assert_not_called()
    renderer.render.assert_not_called()
    email_repo.create_notification.assert_not_called()
    queue.enqueue.assert_not_called()


# ---------------------------------------------------------------------------
# 11. _process_recipient_digest — no template falls back
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_recipient_digest_no_template_falls_back(digest_deps):
    """When renderer lacks digest_summary template, mark pending as 'queued'."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    n1 = make_notification()
    n2 = make_notification()
    email_repo.list_digest_pending.return_value = [n1, n2]
    renderer.has_template.return_value = False

    await proc._process_recipient_digest("user@example.com")

    renderer.has_template.assert_called_once_with("digest_summary")
    email_repo.mark_digest_batch.assert_called_once_with(
        [n1.id, n2.id], "queued"
    )
    # No render or enqueue should happen
    renderer.render.assert_not_called()
    email_repo.create_notification.assert_not_called()
    queue.enqueue.assert_not_called()


# ---------------------------------------------------------------------------
# 12. Happy path — renders, creates notification, enqueues, marks as sent
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_recipient_digest_renders_and_enqueues(digest_deps):
    """Full happy path: render template, create notification, enqueue, mark sent."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    n1 = make_notification(event_type="approval_request", subject="Approval needed")
    n2 = make_notification(event_type="welcome", subject="Welcome aboard")
    email_repo.list_digest_pending.return_value = [n1, n2]
    renderer.has_template.return_value = True
    renderer.render.return_value = ("<html>digest</html>", "digest plain text")

    created_notification = MagicMock()
    created_notification.id = uuid.uuid4()
    created_notification.subject = "LaunchPad Digest: 2 notification(s)"
    email_repo.create_notification.return_value = created_notification

    await proc._process_recipient_digest("user@example.com")

    # 1. Template checked
    renderer.has_template.assert_called_once_with("digest_summary")

    # 2. Template rendered with correct template name
    renderer.render.assert_called_once()
    render_args = renderer.render.call_args
    assert render_args[0][0] == "digest_summary"

    # 3. Notification created
    email_repo.create_notification.assert_called_once()
    create_kwargs = email_repo.create_notification.call_args[1]
    assert create_kwargs["recipient_email"] == "user@example.com"
    assert "2 notification(s)" in create_kwargs["subject"]
    assert create_kwargs["body_html"] == "<html>digest</html>"
    assert create_kwargs["body_text"] == "digest plain text"
    assert create_kwargs["template_id"] == "digest_summary"
    assert create_kwargs["event_type"] == "onboarding_summary"
    assert create_kwargs["status"] == "queued"
    assert create_kwargs["idempotency_key"].startswith("digest:user@example.com:")

    # 4. Enqueued
    queue.enqueue.assert_called_once()
    enqueued_item = queue.enqueue.call_args[0][0]
    assert isinstance(enqueued_item, EmailQueueItem)
    assert enqueued_item.notification_id == str(created_notification.id)
    assert enqueued_item.recipient == "user@example.com"
    assert enqueued_item.body_html == "<html>digest</html>"
    assert enqueued_item.body_text == "digest plain text"

    # 5. Original notifications marked as sent
    email_repo.mark_digest_batch.assert_called_once_with(
        [n1.id, n2.id], "sent"
    )


# ---------------------------------------------------------------------------
# 13. Render failure — logged but no crash
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_recipient_digest_render_failure(digest_deps):
    """If renderer.render raises, log and return without creating notification."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    n1 = make_notification()
    email_repo.list_digest_pending.return_value = [n1]
    renderer.has_template.return_value = True
    renderer.render.side_effect = RuntimeError("template engine exploded")

    await proc._process_recipient_digest("user@example.com")

    # No notification created, nothing enqueued, no batch marked
    email_repo.create_notification.assert_not_called()
    queue.enqueue.assert_not_called()
    email_repo.mark_digest_batch.assert_not_called()


# ---------------------------------------------------------------------------
# 14. create_notification returns None (idempotency conflict) — no enqueue
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_recipient_digest_idempotency_conflict(digest_deps):
    """If create_notification returns None, skip enqueue but still mark batch."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    n1 = make_notification()
    n2 = make_notification()
    email_repo.list_digest_pending.return_value = [n1, n2]
    renderer.has_template.return_value = True
    renderer.render.return_value = ("<html>d</html>", "d")
    email_repo.create_notification.return_value = None  # idempotency conflict

    await proc._process_recipient_digest("user@example.com")

    # Enqueue should NOT be called since notification is None
    queue.enqueue.assert_not_called()

    # But the original pending items should still be marked as sent
    email_repo.mark_digest_batch.assert_called_once_with(
        [n1.id, n2.id], "sent"
    )


# ---------------------------------------------------------------------------
# 15. events_summary / context built correctly
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_recipient_digest_event_context_built_correctly(digest_deps):
    """Verify the events_summary structure and context passed to renderer."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    ts1 = datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)
    ts2 = datetime(2024, 1, 15, 11, 0, 0, tzinfo=timezone.utc)
    n1 = make_notification(
        event_type="approval_request",
        subject="Approve access",
        template_id="approval_tpl",
        created_at=ts1,
    )
    n2 = make_notification(
        event_type="welcome",
        subject="Welcome!",
        template_id="welcome_tpl",
        created_at=ts2,
    )
    email_repo.list_digest_pending.return_value = [n1, n2]
    renderer.has_template.return_value = True
    renderer.render.return_value = ("<html></html>", "text")

    created_notif = MagicMock()
    created_notif.id = uuid.uuid4()
    created_notif.subject = "LaunchPad Digest: 2 notification(s)"
    email_repo.create_notification.return_value = created_notif

    await proc._process_recipient_digest("ctx@example.com")

    # Inspect the context passed to renderer.render
    context = renderer.render.call_args[0][1]

    assert context["recipient_name"] == "ctx@example.com"
    assert context["recipient_email"] == "ctx@example.com"
    assert context["event_count"] == 2
    assert context["digest_period"] == "2 events"
    assert context["unsubscribe_url"] == ""
    assert context["portal_url"] == ""
    assert "timestamp" in context  # ISO string

    events = context["events"]
    assert len(events) == 2

    assert events[0]["event_type"] == "approval_request"
    assert events[0]["subject"] == "Approve access"
    assert events[0]["template_id"] == "approval_tpl"
    assert events[0]["created_at"] == ts1.isoformat()

    assert events[1]["event_type"] == "welcome"
    assert events[1]["subject"] == "Welcome!"
    assert events[1]["template_id"] == "welcome_tpl"
    assert events[1]["created_at"] == ts2.isoformat()


# ---------------------------------------------------------------------------
# Edge-case: notification with created_at=None produces empty string
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_recipient_digest_none_created_at(digest_deps):
    """Notifications with created_at=None should produce '' in the event summary."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    n = make_notification()
    n.created_at = None
    email_repo.list_digest_pending.return_value = [n]
    renderer.has_template.return_value = True
    renderer.render.return_value = ("<html></html>", "text")

    created_notif = MagicMock()
    created_notif.id = uuid.uuid4()
    created_notif.subject = "LaunchPad Digest: 1 notification(s)"
    email_repo.create_notification.return_value = created_notif

    await proc._process_recipient_digest("user@example.com")

    context = renderer.render.call_args[0][1]
    assert context["events"][0]["created_at"] == ""


# ---------------------------------------------------------------------------
# Edge-case: no-template fallback skips notifications with id=None
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_recipient_digest_no_template_skips_none_ids(digest_deps):
    """When falling back, only non-None IDs should be passed to mark_digest_batch."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    n1 = make_notification()
    n2 = make_notification()
    n2.id = None  # simulate a notification without a persisted ID
    email_repo.list_digest_pending.return_value = [n1, n2]
    renderer.has_template.return_value = False

    await proc._process_recipient_digest("user@example.com")

    email_repo.mark_digest_batch.assert_called_once_with(
        [n1.id], "queued"
    )


# ---------------------------------------------------------------------------
# Edge-case: happy path filters None IDs from mark_digest_batch (sent)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_recipient_digest_sent_skips_none_ids(digest_deps):
    """In the sent path, only non-None IDs should be passed to mark_digest_batch."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    n1 = make_notification()
    n2 = make_notification()
    n2.id = None
    email_repo.list_digest_pending.return_value = [n1, n2]
    renderer.has_template.return_value = True
    renderer.render.return_value = ("<html></html>", "text")

    created_notif = MagicMock()
    created_notif.id = uuid.uuid4()
    created_notif.subject = "LaunchPad Digest: 2 notification(s)"
    email_repo.create_notification.return_value = created_notif

    await proc._process_recipient_digest("user@example.com")

    email_repo.mark_digest_batch.assert_called_once_with(
        [n1.id], "sent"
    )


# ---------------------------------------------------------------------------
# Edge-case: all pending have id=None — mark_digest_batch not called
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_recipient_digest_all_none_ids_no_mark(digest_deps):
    """If every pending notification has id=None, mark_digest_batch is not called."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    n1 = make_notification()
    n1.id = None
    email_repo.list_digest_pending.return_value = [n1]
    renderer.has_template.return_value = True
    renderer.render.return_value = ("<html></html>", "text")

    created_notif = MagicMock()
    created_notif.id = uuid.uuid4()
    created_notif.subject = "LaunchPad Digest: 1 notification(s)"
    email_repo.create_notification.return_value = created_notif

    await proc._process_recipient_digest("user@example.com")

    email_repo.mark_digest_batch.assert_not_called()


# ---------------------------------------------------------------------------
# Edge-case: create_notification returns obj with id=None — no enqueue
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_recipient_digest_notification_id_none_no_enqueue(digest_deps):
    """If create_notification returns a notification with id=None, skip enqueue."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    n1 = make_notification()
    email_repo.list_digest_pending.return_value = [n1]
    renderer.has_template.return_value = True
    renderer.render.return_value = ("<html></html>", "text")

    created_notif = MagicMock()
    created_notif.id = None  # truthy object but id is None
    email_repo.create_notification.return_value = created_notif

    await proc._process_recipient_digest("user@example.com")

    queue.enqueue.assert_not_called()
    # Batch should still be marked
    email_repo.mark_digest_batch.assert_called_once_with([n1.id], "sent")


# ---------------------------------------------------------------------------
# Edge-case: poll_interval defaults to 60
# ---------------------------------------------------------------------------

def test_default_poll_interval(digest_deps):
    """Default poll_interval should be 60 seconds."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)
    assert proc._poll_interval == 60.0


# ---------------------------------------------------------------------------
# Edge-case: no-template fallback with empty ids list — mark_digest_batch not called
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_recipient_digest_no_template_empty_ids_no_mark(digest_deps):
    """No-template path: if all ids are None, mark_digest_batch should not be called."""
    email_repo, pref_repo, renderer, queue = digest_deps
    proc = DigestProcessor(email_repo, pref_repo, renderer, queue)

    n1 = make_notification()
    n1.id = None
    email_repo.list_digest_pending.return_value = [n1]
    renderer.has_template.return_value = False

    await proc._process_recipient_digest("user@example.com")

    email_repo.mark_digest_batch.assert_not_called()
