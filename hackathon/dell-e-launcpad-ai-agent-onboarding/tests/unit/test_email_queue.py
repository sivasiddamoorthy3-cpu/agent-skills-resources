import asyncio
import time
from unittest.mock import AsyncMock

import pytest

from src.email.queue import EmailQueue, EmailQueueItem, TokenBucket


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_item(notification_id: str = "n1", recipient: str = "a@b.com") -> EmailQueueItem:
    return EmailQueueItem(
        notification_id=notification_id,
        recipient=recipient,
        subject="subj",
        body_html="<p>hi</p>",
        body_text="hi",
    )


# ---------------------------------------------------------------------------
# 1. FIFO ordering
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fifo_ordering():
    """Enqueue 3 items and verify they are delivered to the callback in order."""
    delivered: list[str] = []

    async def _track(item: EmailQueueItem) -> None:
        delivered.append(item.notification_id)

    queue = EmailQueue(send_callback=_track, rate_limit=1000.0, max_queue_size=100)

    items = [_make_item(f"msg-{i}") for i in range(3)]
    for item in items:
        await queue.enqueue(item)

    await queue.start()
    # Wait until all items have been consumed.
    await asyncio.wait_for(queue._queue.join(), timeout=2.0)
    await queue.stop()

    assert delivered == ["msg-0", "msg-1", "msg-2"]


# ---------------------------------------------------------------------------
# 2. Token bucket rate limiting
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_token_bucket_starts_full():
    """Bucket initialised with *rate* tokens; acquiring that many should succeed instantly."""
    bucket = TokenBucket(rate=3.0)
    for _ in range(3):
        await bucket.acquire()
    # All 3 tokens consumed; internal count should be ~0
    assert bucket._tokens < 1.0


@pytest.mark.asyncio
async def test_token_bucket_blocks_when_empty():
    """After exhausting tokens, the next acquire must wait (i.e. takes measurable time)."""
    bucket = TokenBucket(rate=5.0)
    # Drain all tokens instantly.
    for _ in range(5):
        await bucket.acquire()

    start = time.monotonic()
    await bucket.acquire()  # must wait for a refill
    elapsed = time.monotonic() - start

    # At 5 tokens/s the minimum wait for 1 token is ~0.2 s.
    assert elapsed >= 0.1, f"Expected noticeable wait, but elapsed={elapsed:.4f}s"


@pytest.mark.asyncio
async def test_token_bucket_refills_over_time():
    """After draining, sleeping long enough should allow further acquires."""
    bucket = TokenBucket(rate=10.0)
    for _ in range(10):
        await bucket.acquire()

    # Sleep just enough to accumulate ~1 token (0.1 s at 10/s).
    await asyncio.sleep(0.15)

    start = time.monotonic()
    await bucket.acquire()
    elapsed = time.monotonic() - start
    # Should succeed almost instantly because a token accumulated.
    assert elapsed < 0.1


# ---------------------------------------------------------------------------
# 3. Enqueue / dequeue — queue_depth bookkeeping
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_enqueue_increases_queue_depth():
    """Each enqueue should increase queue_depth by 1."""
    queue = EmailQueue(send_callback=AsyncMock(), rate_limit=100.0)
    assert queue.queue_depth == 0

    await queue.enqueue(_make_item("a"))
    assert queue.queue_depth == 1

    await queue.enqueue(_make_item("b"))
    assert queue.queue_depth == 2


@pytest.mark.asyncio
async def test_dequeue_decreases_queue_depth():
    """After consumer processes items, queue_depth should drop."""
    callback = AsyncMock()
    queue = EmailQueue(send_callback=callback, rate_limit=1000.0)

    await queue.enqueue(_make_item("x"))
    await queue.enqueue(_make_item("y"))
    assert queue.queue_depth == 2

    await queue.start()
    await asyncio.wait_for(queue._queue.join(), timeout=2.0)
    await queue.stop()

    assert queue.queue_depth == 0
    assert callback.call_count == 2


# ---------------------------------------------------------------------------
# 4. Consumer start / stop
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_start_sets_running_flag():
    queue = EmailQueue(send_callback=AsyncMock(), rate_limit=100.0)
    assert not queue.is_running

    await queue.start()
    assert queue.is_running

    await queue.stop()
    assert not queue.is_running


@pytest.mark.asyncio
async def test_start_is_idempotent():
    """Calling start twice should not create a second consumer task."""
    queue = EmailQueue(send_callback=AsyncMock(), rate_limit=100.0)
    await queue.start()
    first_task = queue._consumer_task

    await queue.start()  # second call — should be no-op
    assert queue._consumer_task is first_task

    await queue.stop()


@pytest.mark.asyncio
async def test_consumer_invokes_callback():
    """Start consumer, enqueue an item, verify callback called with that item."""
    callback = AsyncMock()
    queue = EmailQueue(send_callback=callback, rate_limit=1000.0)

    await queue.start()
    item = _make_item("cb-test")
    await queue.enqueue(item)

    await asyncio.wait_for(queue._queue.join(), timeout=2.0)
    await queue.stop()

    callback.assert_called_once_with(item)


# ---------------------------------------------------------------------------
# 5. Queue overflow — maxsize boundary
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_queue_overflow_blocks():
    """When the queue is full, enqueue should block (not complete instantly)."""
    queue = EmailQueue(send_callback=AsyncMock(), rate_limit=100.0, max_queue_size=2)

    # Fill the queue to capacity.
    await queue.enqueue(_make_item("fill-1"))
    await queue.enqueue(_make_item("fill-2"))
    assert queue.queue_depth == 2

    # The third enqueue must block because the queue is full and no consumer
    # is running to drain it. We use wait_for to prove it doesn't complete.
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(queue.enqueue(_make_item("overflow")), timeout=0.3)

    # Depth unchanged — item was not enqueued.
    assert queue.queue_depth == 2


@pytest.mark.asyncio
async def test_queue_accepts_after_drain():
    """After a full queue is partially drained, enqueue should succeed."""
    callback = AsyncMock()
    queue = EmailQueue(send_callback=callback, rate_limit=1000.0, max_queue_size=1)

    await queue.enqueue(_make_item("sole"))
    assert queue.queue_depth == 1

    # Start consumer to drain the queue.
    await queue.start()
    await asyncio.wait_for(queue._queue.join(), timeout=2.0)

    # Now there is room — enqueue should succeed without blocking.
    await asyncio.wait_for(queue.enqueue(_make_item("after-drain")), timeout=1.0)
    await asyncio.wait_for(queue._queue.join(), timeout=2.0)
    await queue.stop()

    assert callback.call_count == 2


# ---------------------------------------------------------------------------
# 6. Consumer error handling — continues after callback exception
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_consumer_continues_after_callback_error():
    """If send_callback raises, the consumer should log and process the next item."""
    delivered: list[str] = []

    async def _flaky(item: EmailQueueItem) -> None:
        if item.notification_id == "bad":
            raise RuntimeError("send failed")
        delivered.append(item.notification_id)

    queue = EmailQueue(send_callback=_flaky, rate_limit=1000.0)

    await queue.enqueue(_make_item("good-1"))
    await queue.enqueue(_make_item("bad"))
    await queue.enqueue(_make_item("good-2"))

    await queue.start()
    await asyncio.wait_for(queue._queue.join(), timeout=2.0)
    await queue.stop()

    # The "bad" item raised, but good-1 and good-2 should still be delivered.
    assert delivered == ["good-1", "good-2"]
    assert queue.queue_depth == 0


@pytest.mark.asyncio
async def test_consumer_running_after_multiple_errors():
    """Consumer should remain running even after several consecutive errors."""
    callback = AsyncMock(side_effect=[RuntimeError("err1"), RuntimeError("err2"), None])
    queue = EmailQueue(send_callback=callback, rate_limit=1000.0)

    for i in range(3):
        await queue.enqueue(_make_item(f"item-{i}"))

    await queue.start()
    await asyncio.wait_for(queue._queue.join(), timeout=2.0)

    assert queue.is_running
    assert callback.call_count == 3

    await queue.stop()
