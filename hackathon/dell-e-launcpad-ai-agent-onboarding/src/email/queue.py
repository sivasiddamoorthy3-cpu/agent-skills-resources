from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


@dataclass
class EmailQueueItem:
    """An item in the outbound email queue."""

    notification_id: str
    recipient: str
    subject: str
    body_html: str
    body_text: str
    max_retries: int = 3
    metadata: dict[str, Any] = field(default_factory=dict)


class TokenBucket:
    """Simple token bucket rate limiter.

    Replenishes tokens at a fixed rate (tokens_per_second).
    Each send consumes one token. If no tokens available, waits.
    """

    def __init__(self, rate: float = 10.0):
        if rate <= 0:
            raise ValueError(f"Token bucket rate must be positive, got {rate}")
        self._rate = rate
        self._tokens = rate
        self._max_tokens = rate
        self._last_refill = time.monotonic()

    async def acquire(self) -> None:
        """Wait until a token is available, then consume it."""
        while True:
            self._refill()
            if self._tokens >= 1.0:
                self._tokens -= 1.0
                return
            wait_time = (1.0 - self._tokens) / self._rate
            await asyncio.sleep(wait_time)

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(self._max_tokens, self._tokens + elapsed * self._rate)
        self._last_refill = now


class EmailQueue:
    """Async email outbound queue with token bucket rate limiting.

    Producers enqueue EmailQueueItem objects. A single consumer task
    dequeues and sends emails via the provided send_callback, respecting
    the global rate limit (default 10/sec).
    """

    def __init__(
        self,
        send_callback: Callable,
        rate_limit: float = 10.0,
        max_queue_size: int = 10000,
    ):
        self._queue: asyncio.Queue[EmailQueueItem] = asyncio.Queue(maxsize=max_queue_size)
        self._bucket = TokenBucket(rate=rate_limit)
        self._send_callback = send_callback
        self._running = False
        self._consumer_task: Optional[asyncio.Task] = None

    @property
    def queue_depth(self) -> int:
        return self._queue.qsize()

    @property
    def is_running(self) -> bool:
        return self._running

    async def enqueue(self, item: EmailQueueItem) -> None:
        """Add an email to the outbound queue (FIFO)."""
        await self._queue.put(item)
        logger.debug("Enqueued email %s to %s (queue depth: %d)", item.notification_id, item.recipient, self.queue_depth)

    async def start(self) -> None:
        """Start the consumer loop as a background task."""
        if self._running:
            return
        self._running = True
        self._consumer_task = asyncio.create_task(self._consumer_loop())
        logger.info("Email queue consumer started (rate limit: %.0f/sec)", self._bucket._rate)

    async def stop(self) -> None:
        """Gracefully stop the consumer loop."""
        self._running = False
        if self._consumer_task:
            self._consumer_task.cancel()
            try:
                await self._consumer_task
            except asyncio.CancelledError:
                pass
            self._consumer_task = None
        logger.info("Email queue consumer stopped")

    async def _consumer_loop(self) -> None:
        """Main consumer loop: dequeue → rate limit → send."""
        while self._running:
            try:
                item = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break

            try:
                await self._bucket.acquire()
                await self._send_callback(item)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.error("Error processing email %s", item.notification_id, exc_info=True)
            finally:
                self._queue.task_done()
