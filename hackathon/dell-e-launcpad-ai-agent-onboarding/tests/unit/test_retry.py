import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from src.tools.retry import BACKOFF_DELAYS, retryable, with_retry


@pytest.mark.asyncio
async def test_with_retry_succeeds_first_attempt():
    func = AsyncMock(return_value="ok")
    result = await with_retry(func, max_retries=3)
    assert result == "ok"
    func.assert_awaited_once()


@pytest.mark.asyncio
async def test_with_retry_succeeds_after_failures():
    func = AsyncMock(side_effect=[RuntimeError("fail"), RuntimeError("fail"), "ok"])
    with patch("src.tools.retry.asyncio.sleep", new_callable=AsyncMock):
        result = await with_retry(func, max_retries=3)
    assert result == "ok"
    assert func.await_count == 3


@pytest.mark.asyncio
async def test_with_retry_raises_after_exhaustion():
    func = AsyncMock(side_effect=RuntimeError("persistent"))
    with patch("src.tools.retry.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(RuntimeError, match="persistent"):
            await with_retry(func, max_retries=2)
    assert func.await_count == 3  # initial + 2 retries


@pytest.mark.asyncio
async def test_with_retry_uses_backoff_delays():
    func = AsyncMock(side_effect=[RuntimeError("fail"), RuntimeError("fail"), "ok"])
    sleep_mock = AsyncMock()
    with patch("src.tools.retry.asyncio.sleep", sleep_mock):
        await with_retry(func, max_retries=3)
    assert sleep_mock.await_count == 2
    # With jitter, delays are base * (0.75..1.25)
    actual_delay_0 = sleep_mock.await_args_list[0][0][0]
    actual_delay_1 = sleep_mock.await_args_list[1][0][0]
    assert BACKOFF_DELAYS[0] * 0.75 <= actual_delay_0 <= BACKOFF_DELAYS[0] * 1.25
    assert BACKOFF_DELAYS[1] * 0.75 <= actual_delay_1 <= BACKOFF_DELAYS[1] * 1.25


@pytest.mark.asyncio
async def test_with_retry_only_catches_specified_exceptions():
    func = AsyncMock(side_effect=ValueError("wrong"))
    with pytest.raises(ValueError, match="wrong"):
        await with_retry(func, max_retries=3, exceptions=(RuntimeError,))
    func.assert_awaited_once()


@pytest.mark.asyncio
async def test_with_retry_zero_retries():
    func = AsyncMock(side_effect=RuntimeError("fail"))
    with pytest.raises(RuntimeError, match="fail"):
        await with_retry(func, max_retries=0)
    func.assert_awaited_once()


@pytest.mark.asyncio
async def test_retryable_decorator():
    call_count = 0

    @retryable(max_retries=2, exceptions=(RuntimeError,))
    async def flaky():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise RuntimeError("not yet")
        return "done"

    with patch("src.tools.retry.asyncio.sleep", new_callable=AsyncMock):
        result = await flaky()
    assert result == "done"
    assert call_count == 3


@pytest.mark.asyncio
async def test_retryable_decorator_preserves_function_name():
    @retryable(max_retries=1)
    async def my_function():
        return "ok"

    assert my_function.__name__ == "my_function"
