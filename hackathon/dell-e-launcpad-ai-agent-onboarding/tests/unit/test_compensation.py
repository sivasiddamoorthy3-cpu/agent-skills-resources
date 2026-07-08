import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.db.models import AuditLog, ProvisioningTask
from src.saga.compensation import SagaCompensator


def _make_task(**overrides) -> ProvisioningTask:
    defaults = {
        "id": uuid.uuid4(),
        "session_id": uuid.uuid4(),
        "task_type": "iam_group",
        "target_system": "iam",
        "target_resource": "cloud-engineers",
        "status": "completed",
        "is_critical": True,
        "idempotency_key": str(uuid.uuid4()),
        "retry_count": 0,
        "max_retries": 3,
        "compensation_action": {"action": "remove_from_group", "group": "cloud-engineers"},
    }
    defaults.update(overrides)
    return ProvisioningTask(**defaults)


def _make_audit_entry(**overrides) -> AuditLog:
    defaults = {
        "id": 1,
        "session_id": uuid.uuid4(),
        "action": "iam_group_provision",
        "actor": "provisioner",
        "actor_type": "agent",
        "target_resource": "cloud-engineers",
        "target_system": "iam",
        "status": "success",
        "correlation_id": uuid.uuid4(),
    }
    defaults.update(overrides)
    return AuditLog(**defaults)


@pytest.fixture
def mock_task_repo():
    repo = MagicMock()
    repo.get_completed_by_session = AsyncMock(return_value=[])
    repo.update_status = AsyncMock()
    return repo


@pytest.fixture
def mock_audit_repo():
    repo = MagicMock()
    repo.log = AsyncMock()
    repo.get_by_session = AsyncMock(return_value=[])
    return repo


@pytest.fixture
def mock_actions():
    actions = MagicMock()
    actions.execute = AsyncMock(return_value={"ok": True})
    return actions


@pytest.fixture
def compensator(mock_task_repo, mock_audit_repo, mock_actions):
    return SagaCompensator(mock_task_repo, mock_audit_repo, mock_actions)


@pytest.mark.asyncio
async def test_execute_compensation_no_tasks(compensator, mock_task_repo):
    session_id = uuid.uuid4()
    correlation_id = uuid.uuid4()

    results = await compensator.execute_compensation(session_id, correlation_id)

    assert results == []
    mock_task_repo.get_completed_by_session.assert_awaited_once_with(session_id)


@pytest.mark.asyncio
async def test_execute_compensation_with_tasks(
    compensator, mock_task_repo, mock_actions, mock_audit_repo,
):
    session_id = uuid.uuid4()
    correlation_id = uuid.uuid4()

    task1 = _make_task(session_id=session_id, task_type="iam_group", target_resource="grp-a")
    task2 = _make_task(session_id=session_id, task_type="github_repo", target_resource="repo-b")
    mock_task_repo.get_completed_by_session = AsyncMock(return_value=[task1, task2])
    mock_audit_repo.get_by_session = AsyncMock(return_value=[])

    results = await compensator.execute_compensation(session_id, correlation_id)

    assert len(results) == 2
    assert results[0]["status"] == "rolled_back"
    assert results[1]["status"] == "rolled_back"
    assert mock_task_repo.update_status.await_count == 2
    assert mock_actions.execute.await_count == 2


@pytest.mark.asyncio
async def test_compensate_task_without_action_skipped(compensator):
    task = _make_task(compensation_action=None)
    correlation_id = uuid.uuid4()

    result = await compensator._compensate_task(task, correlation_id)

    assert result["status"] == "skipped"
    assert result["reason"] == "no compensation action"


@pytest.mark.asyncio
async def test_compensate_task_successful_rollback(
    compensator, mock_task_repo, mock_audit_repo, mock_actions,
):
    session_id = uuid.uuid4()
    correlation_id = uuid.uuid4()
    task = _make_task(session_id=session_id)

    audit_entry = _make_audit_entry(
        session_id=session_id,
        target_resource=task.target_resource,
        status="success",
    )
    mock_audit_repo.get_by_session = AsyncMock(return_value=[audit_entry])

    result = await compensator._compensate_task(task, correlation_id)

    assert result["status"] == "rolled_back"
    assert result["task_type"] == "iam_group"
    mock_actions.execute.assert_awaited_once_with(task.compensation_action)
    mock_task_repo.update_status.assert_awaited_once_with(task.id, "rolled_back")
    mock_audit_repo.log.assert_awaited_once()

    logged = mock_audit_repo.log.call_args[0][0]
    assert logged.action == "iam_group_compensation"
    assert logged.status == "rolled_back"
    assert logged.rollback_ref == audit_entry.id


@pytest.mark.asyncio
async def test_compensate_task_action_fails(
    compensator, mock_actions, mock_audit_repo, mock_task_repo,
):
    task = _make_task()
    correlation_id = uuid.uuid4()
    mock_actions.execute = AsyncMock(side_effect=RuntimeError("API timeout"))

    result = await compensator._compensate_task(task, correlation_id)

    assert result["status"] == "compensation_failed"
    assert result["error"] == "API timeout"
    mock_task_repo.update_status.assert_not_awaited()
    mock_audit_repo.log.assert_awaited_once()

    logged = mock_audit_repo.log.call_args[0][0]
    assert logged.status == "failed"
    assert "API timeout" in logged.details["error"]


@pytest.mark.asyncio
async def test_get_original_audit_id_found(compensator, mock_audit_repo):
    session_id = uuid.uuid4()
    correlation_id = uuid.uuid4()
    task = _make_task(session_id=session_id, target_resource="cloud-engineers")

    matching = _make_audit_entry(
        id=42,
        session_id=session_id,
        target_resource="cloud-engineers",
        status="success",
    )
    non_matching = _make_audit_entry(
        id=99,
        session_id=session_id,
        target_resource="other-resource",
        status="success",
    )
    mock_audit_repo.get_by_session = AsyncMock(return_value=[non_matching, matching])

    result = await compensator._get_original_audit_id(task, correlation_id)

    assert result == 42


@pytest.mark.asyncio
async def test_get_original_audit_id_not_found(compensator, mock_audit_repo):
    session_id = uuid.uuid4()
    correlation_id = uuid.uuid4()
    task = _make_task(session_id=session_id, target_resource="cloud-engineers")

    unrelated = _make_audit_entry(
        session_id=session_id,
        target_resource="different-resource",
        status="success",
    )
    mock_audit_repo.get_by_session = AsyncMock(return_value=[unrelated])

    result = await compensator._get_original_audit_id(task, correlation_id)

    assert result is None
