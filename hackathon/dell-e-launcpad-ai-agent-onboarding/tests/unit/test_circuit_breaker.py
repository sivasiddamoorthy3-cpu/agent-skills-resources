import asyncio
import time
from unittest.mock import AsyncMock

import pytest

from src.tools.circuit_breaker import CircuitBreaker, CircuitOpenError, CircuitState


@pytest.fixture
def cb():
    return CircuitBreaker(system="test", failure_threshold=3, recovery_timeout=0.1)


@pytest.mark.asyncio
async def test_circuit_starts_closed(cb):
    assert cb.state == CircuitState.CLOSED


@pytest.mark.asyncio
async def test_successful_call_keeps_circuit_closed(cb):
    result = await cb.call(AsyncMock(return_value="ok"))
    assert result == "ok"
    assert cb.state == CircuitState.CLOSED


@pytest.mark.asyncio
async def test_circuit_opens_after_threshold_failures(cb):
    failing = AsyncMock(side_effect=RuntimeError("fail"))
    for _ in range(3):
        with pytest.raises(RuntimeError):
            await cb.call(failing)
    assert cb.state == CircuitState.OPEN


@pytest.mark.asyncio
async def test_open_circuit_raises_circuit_open_error(cb):
    failing = AsyncMock(side_effect=RuntimeError("fail"))
    for _ in range(3):
        with pytest.raises(RuntimeError):
            await cb.call(failing)

    with pytest.raises(CircuitOpenError) as exc_info:
        await cb.call(AsyncMock(return_value="ok"))
    assert exc_info.value.system == "test"


@pytest.mark.asyncio
async def test_circuit_enters_half_open_after_recovery_timeout(cb):
    failing = AsyncMock(side_effect=RuntimeError("fail"))
    for _ in range(3):
        with pytest.raises(RuntimeError):
            await cb.call(failing)

    await asyncio.sleep(0.15)
    assert cb.state == CircuitState.HALF_OPEN


@pytest.mark.asyncio
async def test_successful_call_in_half_open_closes_circuit(cb):
    failing = AsyncMock(side_effect=RuntimeError("fail"))
    for _ in range(3):
        with pytest.raises(RuntimeError):
            await cb.call(failing)

    await asyncio.sleep(0.15)
    result = await cb.call(AsyncMock(return_value="recovered"))
    assert result == "recovered"
    assert cb.state == CircuitState.CLOSED


@pytest.mark.asyncio
async def test_reset_clears_failure_count(cb):
    failing = AsyncMock(side_effect=RuntimeError("fail"))
    for _ in range(2):
        with pytest.raises(RuntimeError):
            await cb.call(failing)
    cb.reset()
    assert cb.state == CircuitState.CLOSED
    assert cb._failure_count == 0


@pytest.mark.asyncio
async def test_success_after_failure_resets_count(cb):
    failing = AsyncMock(side_effect=RuntimeError("fail"))
    with pytest.raises(RuntimeError):
        await cb.call(failing)

    await cb.call(AsyncMock(return_value="ok"))
    assert cb._failure_count == 0
    assert cb.state == CircuitState.CLOSED
