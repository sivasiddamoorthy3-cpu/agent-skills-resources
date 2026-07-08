import uuid
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.approval.escalation import EscalationService, ESCALATION_CONFIG
from src.db.models import ApprovalRequest


def make_breached_request(escalation_level: int = 1, **kwargs) -> ApprovalRequest:
    defaults = dict(
        id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        resource_type="github_repo",
        resource_id="platform-prod-config",
        access_level="read",
        approver_email="manager@example.com",
        escalation_level=escalation_level,
        status="pending",
        expires_at=datetime.utcnow() - timedelta(hours=1),
    )
    defaults.update(kwargs)
    return ApprovalRequest(**defaults)


@pytest.fixture
def mock_approval_repo():
    repo = MagicMock()
    repo.get_sla_breached = AsyncMock(return_value=[])
    repo.decide = AsyncMock()
    repo.escalate = AsyncMock()
    return repo


@pytest.fixture
def mock_audit_repo():
    repo = MagicMock()
    repo.log = AsyncMock()
    return repo


@pytest.fixture
def escalation_service(mock_approval_repo, mock_audit_repo):
    return EscalationService(
        approval_repo=mock_approval_repo,
        audit_repo=mock_audit_repo,
        skip_level_manager_email="skip-mgr@example.com",
        it_lead_email="it-lead@company.com",
        it_security_email="it-sec@company.com",
    )


@pytest.mark.asyncio
async def test_check_and_escalate_no_breached(
    escalation_service, mock_approval_repo,
):
    mock_approval_repo.get_sla_breached = AsyncMock(return_value=[])
    results = await escalation_service.check_and_escalate()
    assert results == []
    mock_approval_repo.get_sla_breached.assert_called_once()


@pytest.mark.asyncio
async def test_check_and_escalate_escalates_breached_requests(
    escalation_service, mock_approval_repo, mock_audit_repo,
):
    req1 = make_breached_request(escalation_level=1)
    req2 = make_breached_request(escalation_level=2)
    mock_approval_repo.get_sla_breached = AsyncMock(return_value=[req1, req2])

    results = await escalation_service.check_and_escalate()
    assert len(results) == 2
    assert results[0]["action"] == "escalated"
    assert results[1]["action"] == "escalated"


@pytest.mark.asyncio
async def test_escalate_level_1_to_2(
    escalation_service, mock_approval_repo, mock_audit_repo,
):
    request_id = uuid.uuid4()
    session_id = uuid.uuid4()

    result = await escalation_service._escalate(request_id, session_id, current_level=1)

    assert result["action"] == "escalated"
    assert result["to_level"] == 2
    assert result["new_approver"] == "skip-mgr@example.com"
    assert result["request_id"] == str(request_id)

    mock_approval_repo.escalate.assert_called_once_with(
        request_id, 2, "skip-mgr@example.com",
    )
    mock_audit_repo.log.assert_called_once()
    audit_arg = mock_audit_repo.log.call_args[0][0]
    assert audit_arg.action == "approval_escalated"


@pytest.mark.asyncio
async def test_escalate_level_2_to_3(
    escalation_service, mock_approval_repo, mock_audit_repo,
):
    request_id = uuid.uuid4()
    session_id = uuid.uuid4()

    result = await escalation_service._escalate(request_id, session_id, current_level=2)

    assert result["action"] == "escalated"
    assert result["to_level"] == 3
    assert result["new_approver"] == "it-sec@company.com"

    mock_approval_repo.escalate.assert_called_once_with(
        request_id, 3, "it-sec@company.com",
    )


@pytest.mark.asyncio
async def test_escalate_level_3_expires(
    escalation_service, mock_approval_repo, mock_audit_repo,
):
    request_id = uuid.uuid4()
    session_id = uuid.uuid4()

    result = await escalation_service._escalate(request_id, session_id, current_level=3)

    assert result["action"] == "expired"
    assert result["request_id"] == str(request_id)
    assert "to_level" not in result

    mock_approval_repo.decide.assert_called_once_with(request_id, "expired")
    mock_audit_repo.log.assert_called_once()
    audit_arg = mock_audit_repo.log.call_args[0][0]
    assert audit_arg.action == "approval_expired"


def test_get_escalation_approver_level_2_uses_skip_level(mock_approval_repo, mock_audit_repo):
    service = EscalationService(
        approval_repo=mock_approval_repo,
        audit_repo=mock_audit_repo,
        skip_level_manager_email="skip-mgr@example.com",
        it_lead_email="it-lead@company.com",
    )
    assert service._get_escalation_approver(2) == "skip-mgr@example.com"


def test_get_escalation_approver_level_2_falls_back_to_it_lead(mock_approval_repo, mock_audit_repo):
    service = EscalationService(
        approval_repo=mock_approval_repo,
        audit_repo=mock_audit_repo,
        skip_level_manager_email=None,
        it_lead_email="it-lead@company.com",
    )
    assert service._get_escalation_approver(2) == "it-lead@company.com"


def test_get_escalation_approver_level_2_falls_back_to_default(mock_approval_repo, mock_audit_repo):
    service = EscalationService(
        approval_repo=mock_approval_repo,
        audit_repo=mock_audit_repo,
        skip_level_manager_email=None,
        it_lead_email=None,
    )
    assert service._get_escalation_approver(2) == "it-lead@example.com"


def test_get_escalation_approver_level_3_uses_it_security(mock_approval_repo, mock_audit_repo):
    service = EscalationService(
        approval_repo=mock_approval_repo,
        audit_repo=mock_audit_repo,
        it_security_email="it-sec@company.com",
    )
    assert service._get_escalation_approver(3) == "it-sec@company.com"


def test_get_escalation_approver_level_3_falls_back_to_default(mock_approval_repo, mock_audit_repo):
    service = EscalationService(
        approval_repo=mock_approval_repo,
        audit_repo=mock_audit_repo,
        it_security_email=None,
    )
    assert service._get_escalation_approver(3) == "it-security@example.com"
