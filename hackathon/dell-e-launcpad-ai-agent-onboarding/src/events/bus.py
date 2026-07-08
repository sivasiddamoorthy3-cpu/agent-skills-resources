"""In-process async event bus with topic-based pub/sub.

Implements R-002 (in-process asyncio bus), R-003 (server-side 500ms batching),
and R-004 (per-session monotonic sequence numbers).
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections import defaultdict
from typing import Any, AsyncIterator, Callable, Optional

from src.events.config import get_realtime_settings
from src.events.models import EventBatch, EventType, OnboardingEvent

logger = logging.getLogger(__name__)


class EventBus:
    """Async pub/sub event bus with topic-based routing and batching."""

    def __init__(self) -> None:
        self._settings = get_realtime_settings()
        # topic → set of subscriber ids
        self._topic_subscribers: dict[str, set[str]] = defaultdict(set)
        # subscriber_id → asyncio.Queue
        self._subscriber_queues: dict[str, asyncio.Queue] = {}
        # subscriber_id → set of subscribed topics
        self._subscriber_topics: dict[str, set[str]] = defaultdict(set)
        # Per-session monotonic sequence counters
        self._seq_counters: dict[uuid.UUID, int] = defaultdict(int)
        self._seq_lock = asyncio.Lock()
        # Metrics counters
        self.total_emitted = 0
        self.total_delivered = 0
        self.total_dropped = 0
        # Delivery latency tracking (list of (timestamp, latency_ms) tuples)
        self._latencies: list[tuple[float, float]] = []
        # Callbacks for delivery (used by push notification sender)
        self._delivery_callbacks: list[Callable] = []
        self._lock = asyncio.Lock()

    async def _next_seq(self, session_id: uuid.UUID) -> int:
        """Get next monotonically increasing sequence number for a session."""
        async with self._seq_lock:
            self._seq_counters[session_id] += 1
            return self._seq_counters[session_id]

    def get_current_seq(self, session_id: uuid.UUID) -> int:
        """Return current sequence number for a session (0 if no events yet)."""
        return self._seq_counters.get(session_id, 0)

    async def emit(self, topic: str, event: OnboardingEvent) -> None:
        """Emit an event to all subscribers of a topic. Fire-and-forget per FR-020."""
        try:
            # Assign sequence number for session-scoped events
            if event.session_id:
                event.seq = await self._next_seq(event.session_id)

            self.total_emitted += 1
            emit_time = time.monotonic()

            async with self._lock:
                subscriber_ids = set(self._topic_subscribers.get(topic, set()))

            for sub_id in subscriber_ids:
                queue = self._subscriber_queues.get(sub_id)
                if queue is None:
                    continue
                try:
                    if queue.full():
                        # Drop oldest event (queue overflow per data-model.md §Validation Rules)
                        try:
                            queue.get_nowait()
                            self.total_dropped += 1
                            logger.warning(
                                "Queue overflow for subscriber %s on topic %s, dropping oldest event",
                                sub_id,
                                topic,
                            )
                        except asyncio.QueueEmpty:
                            pass
                    queue.put_nowait(event)
                    self.total_delivered += 1
                    latency_ms = (time.monotonic() - emit_time) * 1000
                    self._latencies.append((time.time(), latency_ms))
                except Exception:
                    self.total_dropped += 1
                    logger.exception("Failed to deliver event to subscriber %s", sub_id)

            # Fire delivery callbacks (for push notifications, etc.)
            for cb in self._delivery_callbacks:
                try:
                    await cb(topic, event)
                except Exception:
                    logger.exception("Delivery callback failed")

        except Exception:
            logger.exception("EventBus.emit failed for topic=%s", topic)

    async def subscribe(self, subscriber_id: str, topic: str) -> asyncio.Queue:
        """Subscribe to a topic. Returns a queue that will receive events."""
        async with self._lock:
            if subscriber_id not in self._subscriber_queues:
                self._subscriber_queues[subscriber_id] = asyncio.Queue(
                    maxsize=self._settings.ws_queue_max_size
                )
            self._topic_subscribers[topic].add(subscriber_id)
            self._subscriber_topics[subscriber_id].add(topic)
        return self._subscriber_queues[subscriber_id]

    async def unsubscribe(self, subscriber_id: str, topic: str) -> None:
        """Remove a subscriber from a topic."""
        async with self._lock:
            self._topic_subscribers[topic].discard(subscriber_id)
            self._subscriber_topics[subscriber_id].discard(topic)

    async def unsubscribe_all(self, subscriber_id: str) -> None:
        """Remove a subscriber from all topics and clean up its queue."""
        async with self._lock:
            topics = self._subscriber_topics.pop(subscriber_id, set())
            for topic in topics:
                self._topic_subscribers[topic].discard(subscriber_id)
            self._subscriber_queues.pop(subscriber_id, None)

    def get_subscriber_queue(self, subscriber_id: str) -> Optional[asyncio.Queue]:
        """Get the event queue for a subscriber."""
        return self._subscriber_queues.get(subscriber_id)

    def add_delivery_callback(self, callback: Callable) -> None:
        """Register a callback invoked after each event emission."""
        self._delivery_callbacks.append(callback)

    def get_p95_latency_ms(self) -> float:
        """Calculate p95 delivery latency over a 5-minute rolling window."""
        now = time.time()
        cutoff = now - 300  # 5 minutes
        # Prune old entries
        self._latencies = [(t, l) for t, l in self._latencies if t > cutoff]
        if not self._latencies:
            return 0.0
        sorted_latencies = sorted(l for _, l in self._latencies)
        idx = int(len(sorted_latencies) * 0.95)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)]

    async def cleanup(self) -> None:
        """Shutdown: drain all queues and clean up resources."""
        async with self._lock:
            self._topic_subscribers.clear()
            self._subscriber_queues.clear()
            self._subscriber_topics.clear()
            self._seq_counters.clear()
            self._latencies.clear()


class BatchedEventDelivery:
    """Accumulates events for a subscriber, delivering in batches.

    Per R-003 / FR-018: events within a 500ms window are grouped.
    Single events are delivered immediately when no burst is active.
    """

    def __init__(
        self,
        source_queue: asyncio.Queue,
        send_fn: Callable,
        batch_window_ms: int = 500,
        max_batch_size: int = 20,
    ):
        self._source = source_queue
        self._send = send_fn
        self._window_s = batch_window_ms / 1000.0
        self._max_batch = max_batch_size
        self._task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        """Start the delivery loop."""
        self._task = asyncio.create_task(self._delivery_loop())

    async def stop(self) -> None:
        """Stop the delivery loop."""
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _delivery_loop(self) -> None:
        """Main loop: wait for first event, then batch for the window period."""
        while True:
            try:
                # Wait for the first event (blocks until available)
                first_event = await self._source.get()
                batch = [first_event]

                # Collect more events within the batching window
                deadline = asyncio.get_event_loop().time() + self._window_s
                while len(batch) < self._max_batch:
                    remaining = deadline - asyncio.get_event_loop().time()
                    if remaining <= 0:
                        break
                    try:
                        event = await asyncio.wait_for(
                            self._source.get(), timeout=remaining
                        )
                        batch.append(event)
                    except asyncio.TimeoutError:
                        break

                # Deliver
                if len(batch) == 1:
                    await self._send({"type": "event", "event": batch[0].to_ws_payload()})
                else:
                    eb = EventBatch(events=batch)
                    await self._send(eb.to_ws_payload())

            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("BatchedEventDelivery error")
                await asyncio.sleep(0.1)
