import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.approval.manager import ApprovalManager, SLA_HOURS
from src.db.models import ApprovalRequest
from src.policy.engine import AccessGrant


def make_grant(**kwargs) -> AccessGrant:
    defaults = dict(
        resource_type="github_repo",
        resource_id="platform-prod-config",
        access_level="read",
        approval_required=True,
        duration_days=None,
        entitlement_id=3,
        justification="needs prod config access",
    )
    defaults.update(kwargs)
    return AccessGrant(**defaults)


@pytest.fixture
def session_id():
    return uuid.uuid4()


@pytest.fixture
def correlation_id():
    return uuid.uuid4()


@pytest.fixture
def mock_approval_repo():
    repo = MagicMock()
    repo.create = AsyncMock(return_value=ApprovalRequest(
        id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        resource_type="github_repo",
        resource_id="platform-prod-config",
        access_level="read",
        justification="needs prod config access",
        approver_email="manager@example.com",
        escalation_level=1,
        status="pending",
        expires_at=datetime.utcnow() + timedelta(hours=SLA_HOURS),
    ))
    repo.decide = AsyncMock()
    repo.get_pending_by_session = AsyncMock(return_value=[])
    repo.get_pending_by_approver = AsyncMock(return_value=[])
    return repo


@pytest.fixture
def mock_audit_repo():
    repo = MagicMock()
    repo.log = AsyncMock()
    return repo


@pytest.fixture
def manager(mock_approval_repo, mock_audit_repo):
    return ApprovalManager(mock_approval_repo, mock_audit_repo)


@pytest.mark.asyncio
async def test_create_request_creates_approval_and_logs_audit(
    manager, mock_approval_repo, mock_audit_repo, session_id, correlation_id,
):
    grant = make_grant()
    result = await manager.create_request(
        session_id=session_id,
        correlation_id=correlation_id,
        grant=grant,
        approver_email="manager@example.com",
    )
    mock_approval_repo.create.assert_called_once()
    created_arg = mock_approval_repo.create.call_args[0][0]
    assert isinstance(created_arg, ApprovalRequest)
    assert created_arg.resource_type == grant.resource_type
    assert created_arg.resource_id == grant.resource_id
    assert created_arg.access_level == grant.access_level
    assert created_arg.approver_email == "manager@example.com"
    assert created_arg.status == "pending"
    assert created_arg.escalation_level == 1

    mock_audit_repo.log.assert_called_once()
    audit_arg = mock_audit_repo.log.call_args[0][0]
    assert audit_arg.action == "approval_request_created"
    assert audit_arg.status == "success"

    assert result is not None


@pytest.mark.asyncio
async def test_create_request_sets_expiry_to_4_hours(
    manager, mock_approval_repo, session_id, correlation_id,
):
    grant = make_grant()
    before = datetime.now(timezone.utc)
    await manager.create_request(
        session_id=session_id,
        correlation_id=correlation_id,
        grant=grant,
        approver_email="manager@example.com",
    )
    after = datetime.now(timezone.utc)

    created_arg = mock_approval_repo.create.call_args[0][0]
    expected_min = before + timedelta(hours=SLA_HOURS)
    expected_max = after + timedelta(hours=SLA_HOURS)
    assert expected_min <= created_arg.expires_at <= expected_max


@pytest.mark.asyncio
async def test_approve_calls_decide_with_approved(
    manager, mock_approval_repo, mock_audit_repo, session_id, correlation_id,
):
    request_id = uuid.uuid4()
    await manager.approve(
        request_id=request_id,
        session_id=session_id,
        correlation_id=correlation_id,
        actor="approver@example.com",
    )
    mock_approval_repo.decide.assert_called_once_with(request_id, "approved", None)
    mock_audit_repo.log.assert_called_once()
    audit_arg = mock_audit_repo.log.call_args[0][0]
    assert audit_arg.action == "approval_decision"
    assert audit_arg.details["decision"] == "approved"


@pytest.mark.asyncio
async def test_reject_calls_decide_with_rejected(
    manager, mock_approval_repo, mock_audit_repo, session_id, correlation_id,
):
    request_id = uuid.uuid4()
    await manager.reject(
        request_id=request_id,
        session_id=session_id,
        correlation_id=correlation_id,
        actor="approver@example.com",
    )
    mock_approval_repo.decide.assert_called_once_with(request_id, "rejected", None)
    mock_audit_repo.log.assert_called_once()
    audit_arg = mock_audit_repo.log.call_args[0][0]
    assert audit_arg.action == "approval_decision"
    assert audit_arg.details["decision"] == "rejected"


@pytest.mark.asyncio
async def test_approve_with_note_logs_note_in_details(
    manager, mock_approval_repo, mock_audit_repo, session_id, correlation_id,
):
    request_id = uuid.uuid4()
    await manager.approve(
        request_id=request_id,
        session_id=session_id,
        correlation_id=correlation_id,
        actor="approver@example.com",
        note="Looks good, approved for Q3 project",
    )
    mock_approval_repo.decide.assert_called_once_with(
        request_id, "approved", "Looks good, approved for Q3 project",
    )
    audit_arg = mock_audit_repo.log.call_args[0][0]
    assert audit_arg.details["note"] == "Looks good, approved for Q3 project"


@pytest.mark.asyncio
async def test_get_pending_for_session_delegates_to_repo(
    manager, mock_approval_repo, session_id,
):
    sentinel = [MagicMock(), MagicMock()]
    mock_approval_repo.get_pending_by_session = AsyncMock(return_value=sentinel)

    result = await manager.get_pending_for_session(session_id)
    mock_approval_repo.get_pending_by_session.assert_called_once_with(session_id)
    assert result is sentinel


@pytest.mark.asyncio
async def test_get_pending_for_approver_delegates_to_repo(
    manager, mock_approval_repo,
):
    sentinel = [MagicMock()]
    mock_approval_repo.get_pending_by_approver = AsyncMock(return_value=sentinel)

    result = await manager.get_pending_for_approver("approver@example.com")
    mock_approval_repo.get_pending_by_approver.assert_called_once_with("approver@example.com")
    assert result is sentinel


@pytest.mark.asyncio
async def test_all_approved_returns_true_when_no_pending(
    manager, mock_approval_repo, session_id,
):
    mock_approval_repo.get_pending_by_session = AsyncMock(return_value=[])
    result = await manager.all_approved(session_id)
    assert result is True


@pytest.mark.asyncio
async def test_all_approved_returns_false_when_pending_exist(
    manager, mock_approval_repo, session_id,
):
    mock_approval_repo.get_pending_by_session = AsyncMock(
        return_value=[MagicMock()],
    )
    result = await manager.all_approved(session_id)
    assert result is False
