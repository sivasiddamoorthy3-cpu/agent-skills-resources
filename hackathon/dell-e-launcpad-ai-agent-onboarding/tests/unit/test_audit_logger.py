import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.audit.logger import AuditLogger
from src.db.models import AuditLog


def _make_audit_log(**overrides) -> AuditLog:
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
def mock_audit_repo():
    repo = MagicMock()
    repo.log = AsyncMock(side_effect=lambda entry: entry)
    repo.get_by_session = AsyncMock(return_value=[])
    repo.get_by_correlation = AsyncMock(return_value=[])
    return repo


@pytest.fixture
def logger(mock_audit_repo):
    return AuditLogger(mock_audit_repo)


@pytest.mark.asyncio
async def test_log_creates_audit_entry(logger, mock_audit_repo):
    session_id = uuid.uuid4()
    correlation_id = uuid.uuid4()

    result = await logger.log(
        session_id=session_id,
        correlation_id=correlation_id,
        action="test_action",
        actor="test-agent",
        actor_type="agent",
        target_resource="some-resource",
        target_system="iam",
        status="success",
        details={"key": "value"},
    )

    mock_audit_repo.log.assert_awaited_once()
    logged_entry = mock_audit_repo.log.call_args[0][0]
    assert isinstance(logged_entry, AuditLog)
    assert logged_entry.session_id == session_id
    assert logged_entry.correlation_id == correlation_id
    assert logged_entry.action == "test_action"
    assert logged_entry.actor == "test-agent"
    assert logged_entry.actor_type == "agent"
    assert logged_entry.target_resource == "some-resource"
    assert logged_entry.target_system == "iam"
    assert logged_entry.status == "success"
    assert logged_entry.details == {"key": "value"}


@pytest.mark.asyncio
async def test_log_with_rollback_ref(logger, mock_audit_repo):
    session_id = uuid.uuid4()
    correlation_id = uuid.uuid4()

    await logger.log(
        session_id=session_id,
        correlation_id=correlation_id,
        action="compensation",
        actor="saga-compensator",
        actor_type="agent",
        target_resource="cloud-engineers",
        target_system="iam",
        status="rolled_back",
        rollback_ref=42,
    )

    logged_entry = mock_audit_repo.log.call_args[0][0]
    assert logged_entry.rollback_ref == 42


@pytest.mark.asyncio
async def test_log_with_no_details(logger, mock_audit_repo):
    session_id = uuid.uuid4()
    correlation_id = uuid.uuid4()

    await logger.log(
        session_id=session_id,
        correlation_id=correlation_id,
        action="simple_action",
        actor="system",
        actor_type="system",
        target_resource="resource",
        target_system="session",
        status="success",
    )

    logged_entry = mock_audit_repo.log.call_args[0][0]
    assert logged_entry.details is None
    assert logged_entry.rollback_ref is None


@pytest.mark.asyncio
async def test_get_session_log_delegates_to_repo(logger, mock_audit_repo):
    session_id = uuid.uuid4()
    sentinel = [_make_audit_log(), _make_audit_log()]
    mock_audit_repo.get_by_session = AsyncMock(return_value=sentinel)

    result = await logger.get_session_log(session_id)

    mock_audit_repo.get_by_session.assert_awaited_once_with(session_id)
    assert result is sentinel


@pytest.mark.asyncio
async def test_get_by_correlation_delegates_to_repo(logger, mock_audit_repo):
    correlation_id = uuid.uuid4()
    sentinel = [_make_audit_log()]
    mock_audit_repo.get_by_correlation = AsyncMock(return_value=sentinel)

    result = await logger.get_by_correlation(correlation_id)

    mock_audit_repo.get_by_correlation.assert_awaited_once_with(correlation_id)
    assert result is sentinel
