from __future__ import annotations

import asyncio
import functools
import logging
import random
from typing import Any, Callable, Type

logger = logging.getLogger(__name__)

BACKOFF_DELAYS = [1.0, 4.0, 16.0]


async def with_retry(
    func: Callable,
    *args: Any,
    max_retries: int = 3,
    exceptions: tuple[Type[Exception], ...] = (Exception,),
    **kwargs: Any,
) -> Any:
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            return await func(*args, **kwargs)
        except exceptions as exc:
            last_exc = exc
            if attempt < max_retries:
                base_delay = BACKOFF_DELAYS[min(attempt, len(BACKOFF_DELAYS) - 1)]
                # Add ±25% jitter to prevent thundering herd
                delay = base_delay * (0.75 + random.random() * 0.5)
                logger.warning(
                    "Retry attempt %d/%d for %s after %.1fs — %s",
                    attempt + 1, max_retries, func.__name__, delay, exc,
                )
                await asyncio.sleep(delay)
            else:
                logger.error(
                    "All %d retries exhausted for %s — %s",
                    max_retries, func.__name__, exc,
                )
    raise last_exc


def retryable(
    max_retries: int = 3,
    exceptions: tuple[Type[Exception], ...] = (Exception,),
) -> Callable:
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await with_retry(
                func, *args,
                max_retries=max_retries,
                exceptions=exceptions,
                **kwargs,
            )
        return wrapper
    return decorator
