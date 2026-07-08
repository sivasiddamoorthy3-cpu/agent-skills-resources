import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.db.models import OnboardingSession
from src.session.manager import SessionManager
from src.session.state_machine import (
    InvalidStateTransitionError,
    SessionState,
)


def _make_session(**overrides) -> OnboardingSession:
    defaults = {
        "id": uuid.uuid4(),
        "employee_id": "EMP001",
        "email": "alice@example.com",
        "role": "engineer",
        "business_unit": "cloud",
        "team": "platform",
        "status": SessionState.INITIATED.value,
        "dry_run": False,
        "correlation_id": uuid.uuid4(),
        "created_by": "admin",
    }
    defaults.update(overrides)
    return OnboardingSession(**defaults)


@pytest.fixture
def mock_session_repo():
    repo = MagicMock()
    repo.get_active_by_employee = AsyncMock(return_value=None)
    repo.archive = AsyncMock()
    repo.create = AsyncMock(side_effect=lambda s: _make_session(
        employee_id=s.employee_id,
        email=s.email,
        role=s.role,
        business_unit=s.business_unit,
        team=s.team,
        status=s.status,
        dry_run=s.dry_run,
        created_by=s.created_by,
    ))
    repo.get_by_id = AsyncMock(return_value=None)
    repo.update_status = AsyncMock()
    return repo


@pytest.fixture
def mock_audit_repo():
    repo = MagicMock()
    repo.log = AsyncMock()
    return repo


@pytest.fixture
def manager(mock_session_repo, mock_audit_repo):
    return SessionManager(mock_session_repo, mock_audit_repo)


@pytest.mark.asyncio
async def test_create_new_session_when_no_existing(manager, mock_session_repo, mock_audit_repo):
    result = await manager.create_or_resume(
        employee_id="EMP001",
        email="alice@example.com",
        role="engineer",
        business_unit="cloud",
        team="platform",
        created_by="admin",
    )

    mock_session_repo.get_active_by_employee.assert_awaited_once_with("EMP001")
    mock_session_repo.create.assert_awaited_once()
    assert result.employee_id == "EMP001"
    assert result.status == SessionState.INITIATED.value
    mock_audit_repo.log.assert_awaited_once()


@pytest.mark.asyncio
async def test_resume_existing_session(manager, mock_session_repo, mock_audit_repo):
    existing = _make_session(status=SessionState.PROFILING.value)
    mock_session_repo.get_active_by_employee = AsyncMock(return_value=existing)

    result = await manager.create_or_resume(
        employee_id="EMP001",
        email="alice@example.com",
        role="engineer",
        business_unit="cloud",
        team="platform",
        created_by="admin",
    )

    assert result is existing
    mock_session_repo.create.assert_not_awaited()
    mock_audit_repo.log.assert_not_awaited()


@pytest.mark.asyncio
async def test_force_new_archives_existing_and_creates_new(
    manager, mock_session_repo, mock_audit_repo,
):
    existing = _make_session(status=SessionState.PROFILING.value)
    mock_session_repo.get_active_by_employee = AsyncMock(return_value=existing)

    result = await manager.create_or_resume(
        employee_id="EMP001",
        email="alice@example.com",
        role="engineer",
        business_unit="cloud",
        team="platform",
        created_by="admin",
        force_new=True,
    )

    mock_session_repo.archive.assert_awaited_once_with(existing.id)
    mock_session_repo.create.assert_awaited_once()
    assert result.employee_id == "EMP001"
    assert result.status == SessionState.INITIATED.value


@pytest.mark.asyncio
async def test_force_new_creates_when_no_existing(
    manager, mock_session_repo, mock_audit_repo,
):
    mock_session_repo.get_active_by_employee = AsyncMock(return_value=None)

    result = await manager.create_or_resume(
        employee_id="EMP002",
        email="bob@example.com",
        role="analyst",
        business_unit="finance",
        team=None,
        created_by="admin",
        force_new=True,
    )

    mock_session_repo.archive.assert_not_awaited()
    mock_session_repo.create.assert_awaited_once()
    assert result.employee_id == "EMP002"


@pytest.mark.asyncio
async def test_create_session_logs_initial_transition(
    manager, mock_session_repo, mock_audit_repo,
):
    await manager.create_or_resume(
        employee_id="EMP001",
        email="alice@example.com",
        role="engineer",
        business_unit="cloud",
        team="platform",
        created_by="admin",
    )

    mock_audit_repo.log.assert_awaited_once()
    logged_entry = mock_audit_repo.log.call_args[0][0]
    assert logged_entry.action == "state_transition:INITIATED"
    assert logged_entry.status == "success"
    assert logged_entry.details["from_state"] is None
    assert logged_entry.details["to_state"] == SessionState.INITIATED.value


@pytest.mark.asyncio
async def test_transition_valid_state(manager, mock_session_repo, mock_audit_repo):
    session_id = uuid.uuid4()
    original = _make_session(id=session_id, status=SessionState.INITIATED.value)
    updated = _make_session(id=session_id, status=SessionState.PROFILING.value)
    mock_session_repo.get_by_id = AsyncMock(side_effect=[original, updated])

    result = await manager.transition(session_id, SessionState.PROFILING, actor="admin")

    mock_session_repo.update_status.assert_awaited_once_with(session_id, SessionState.PROFILING.value)
    assert result.status == SessionState.PROFILING.value

    mock_audit_repo.log.assert_awaited_once()
    logged_entry = mock_audit_repo.log.call_args[0][0]
    assert logged_entry.action == "state_transition:PROFILING"
    assert logged_entry.details["from_state"] == SessionState.INITIATED.value
    assert logged_entry.details["to_state"] == SessionState.PROFILING.value
    assert logged_entry.actor == "admin"


@pytest.mark.asyncio
async def test_transition_raises_on_missing_session(manager, mock_session_repo):
    session_id = uuid.uuid4()
    mock_session_repo.get_by_id = AsyncMock(return_value=None)

    with pytest.raises(ValueError, match=f"Session {session_id} not found"):
        await manager.transition(session_id, SessionState.PROFILING)


@pytest.mark.asyncio
async def test_transition_raises_on_invalid_transition(manager, mock_session_repo):
    session_id = uuid.uuid4()
    session = _make_session(id=session_id, status=SessionState.INITIATED.value)
    mock_session_repo.get_by_id = AsyncMock(return_value=session)

    with pytest.raises(InvalidStateTransitionError):
        await manager.transition(session_id, SessionState.COMPLETED)


@pytest.mark.asyncio
async def test_get_delegates_to_repo(manager, mock_session_repo):
    session_id = uuid.uuid4()
    expected = _make_session(id=session_id)
    mock_session_repo.get_by_id = AsyncMock(return_value=expected)

    result = await manager.get(session_id)

    mock_session_repo.get_by_id.assert_awaited_once_with(session_id)
    assert result is expected
