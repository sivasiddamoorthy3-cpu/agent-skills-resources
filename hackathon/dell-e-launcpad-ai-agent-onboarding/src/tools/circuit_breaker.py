from __future__ import annotations

import asyncio
import time
from enum import Enum
from typing import Callable, Any


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(Exception):
    def __init__(self, system: str):
        super().__init__(f"Circuit breaker OPEN for system '{system}' — calls blocked")
        self.system = system


class CircuitBreaker:
    def __init__(
        self,
        system: str,
        failure_threshold: int = 5,
        recovery_timeout: float = 60.0,
    ):
        self.system = system
        self._failure_threshold = failure_threshold
        self._recovery_timeout = recovery_timeout
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time: float = 0.0

    @property
    def state(self) -> CircuitState:
        if self._state == CircuitState.OPEN:
            if time.monotonic() - self._last_failure_time >= self._recovery_timeout:
                self._state = CircuitState.HALF_OPEN
        return self._state

    async def call(self, func: Callable, *args: Any, **kwargs: Any) -> Any:
        current = self.state
        if current == CircuitState.OPEN:
            raise CircuitOpenError(self.system)

        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as exc:
            self._on_failure()
            raise exc

    def _on_success(self) -> None:
        self._failure_count = 0
        self._state = CircuitState.CLOSED

    def _on_failure(self) -> None:
        self._failure_count += 1
        self._last_failure_time = time.monotonic()
        if self._failure_count >= self._failure_threshold:
            self._state = CircuitState.OPEN

    def reset(self) -> None:
        self._failure_count = 0
        self._state = CircuitState.CLOSED

    def __repr__(self) -> str:
        return f"CircuitBreaker(system={self.system!r}, state={self.state.value}, failures={self._failure_count})"


_breakers: dict[str, CircuitBreaker] = {}


def get_circuit_breaker(system: str) -> CircuitBreaker:
    if system not in _breakers:
        _breakers[system] = CircuitBreaker(system)
    return _breakers[system]
