import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.db.models import ProvisioningTask
from src.saga.idempotency import IdempotencyManager


def make_task(status: str, idempotency_key: str) -> ProvisioningTask:
    return ProvisioningTask(
        id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        task_type="iam_group",
        target_system="iam",
        target_resource="cloud-engineers",
        status=status,
        is_critical=True,
        idempotency_key=idempotency_key,
        retry_count=0,
        max_retries=3,
    )


@pytest.fixture
def session_id():
    return uuid.uuid4()


@pytest.fixture
def mock_task_repo():
    repo = MagicMock()
    repo.get_by_idempotency_key = AsyncMock(return_value=None)
    repo.create = AsyncMock()
    repo.update_status = AsyncMock()
    repo.increment_retry = AsyncMock()
    return repo


@pytest.fixture
def idempotency(mock_task_repo):
    return IdempotencyManager(mock_task_repo)


def test_build_key_format(idempotency, session_id):
    key = idempotency.build_key(session_id, "iam_group", "cloud-engineers")
    assert key == f"{session_id}:iam_group:cloud-engineers"


@pytest.mark.asyncio
async def test_new_task_created_when_no_existing(idempotency, mock_task_repo, session_id):
    new_task = make_task("pending", f"{session_id}:iam_group:cloud-engineers")
    mock_task_repo.create = AsyncMock(return_value=new_task)

    task, already_done = await idempotency.check_or_create(
        session_id=session_id,
        task_type="iam_group",
        target_system="iam",
        target_resource="cloud-engineers",
    )
    assert not already_done
    mock_task_repo.create.assert_called_once()


@pytest.mark.asyncio
async def test_completed_task_returns_cached(idempotency, mock_task_repo, session_id):
    key = f"{session_id}:iam_group:cloud-engineers"
    existing = make_task("completed", key)
    mock_task_repo.get_by_idempotency_key = AsyncMock(return_value=existing)

    task, already_done = await idempotency.check_or_create(
        session_id=session_id,
        task_type="iam_group",
        target_system="iam",
        target_resource="cloud-engineers",
    )
    assert already_done
    assert task.status == "completed"
    mock_task_repo.create.assert_not_called()


@pytest.mark.asyncio
async def test_failed_task_resets_and_retries(idempotency, mock_task_repo, session_id):
    key = f"{session_id}:iam_group:cloud-engineers"
    existing = make_task("failed", key)
    refreshed = make_task("pending", key)
    mock_task_repo.get_by_idempotency_key = AsyncMock(side_effect=[existing, refreshed])

    task, already_done = await idempotency.check_or_create(
        session_id=session_id,
        task_type="iam_group",
        target_system="iam",
        target_resource="cloud-engineers",
    )
    assert not already_done
    mock_task_repo.update_status.assert_called_once_with(existing.id, "pending")
    mock_task_repo.increment_retry.assert_called_once_with(existing.id)
