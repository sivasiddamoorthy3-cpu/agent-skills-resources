import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.db.models import EntitlementMatrix
from src.policy.engine import AccessPlan, PolicyEngine, PolicyViolationError


def make_entitlement(**kwargs) -> EntitlementMatrix:
    defaults = dict(
        id=1,
        role="backend-engineer",
        business_unit="cloud",
        team="platform",
        resource_type="iam_group",
        resource_id="cloud-engineers",
        access_level="member",
        approval_required=False,
        duration_days=None,
        is_active=True,
    )
    defaults.update(kwargs)
    return EntitlementMatrix(**defaults)


@pytest.fixture
def session_id():
    return uuid.uuid4()


@pytest.fixture
def correlation_id():
    return uuid.uuid4()


@pytest.fixture
def mock_entitlement_repo():
    repo = MagicMock()
    repo.get_by_role_bu_team = AsyncMock(return_value=[
        make_entitlement(id=1, resource_type="iam_group", resource_id="cloud-engineers", access_level="member", approval_required=False),
        make_entitlement(id=2, resource_type="github_repo", resource_id="platform-api", access_level="write", approval_required=False),
        make_entitlement(id=3, resource_type="github_repo", resource_id="platform-prod-config", access_level="read", approval_required=True),
        make_entitlement(id=4, resource_type="nexus_vm", resource_id="dev-ubuntu-standard", access_level="owner", approval_required=False),
    ])
    return repo


@pytest.fixture
def mock_audit_repo():
    repo = MagicMock()
    repo.log = AsyncMock()
    return repo


@pytest.fixture
def policy_engine(mock_entitlement_repo, mock_audit_repo):
    return PolicyEngine(mock_entitlement_repo, mock_audit_repo)


@pytest.mark.asyncio
async def test_build_access_plan_splits_standard_and_privileged(
    policy_engine, session_id, correlation_id
):
    plan = await policy_engine.build_access_plan(
        session_id=session_id,
        correlation_id=correlation_id,
        role="backend-engineer",
        business_unit="cloud",
        team="platform",
    )
    assert isinstance(plan, AccessPlan)
    assert len(plan.standard_grants) == 3
    assert len(plan.privileged_grants) == 1
    assert plan.privileged_grants[0].resource_id == "platform-prod-config"


@pytest.mark.asyncio
async def test_build_access_plan_logs_audit(
    policy_engine, mock_audit_repo, session_id, correlation_id
):
    await policy_engine.build_access_plan(
        session_id=session_id,
        correlation_id=correlation_id,
        role="backend-engineer",
        business_unit="cloud",
        team="platform",
    )
    mock_audit_repo.log.assert_called_once()
    call_args = mock_audit_repo.log.call_args[0][0]
    assert call_args.action == "policy_lookup"
    assert call_args.status == "success"


@pytest.mark.asyncio
async def test_validate_grant_passes_for_valid_grant(
    policy_engine, session_id, correlation_id
):
    result = await policy_engine.validate_grant(
        session_id=session_id,
        correlation_id=correlation_id,
        resource_type="iam_group",
        resource_id="cloud-engineers",
        access_level="member",
        role="backend-engineer",
        business_unit="cloud",
        team="platform",
    )
    assert result.resource_id == "cloud-engineers"


@pytest.mark.asyncio
async def test_validate_grant_raises_for_unknown_resource(
    policy_engine, session_id, correlation_id
):
    with pytest.raises(PolicyViolationError) as exc_info:
        await policy_engine.validate_grant(
            session_id=session_id,
            correlation_id=correlation_id,
            resource_type="iam_group",
            resource_id="nonexistent-group",
            access_level="member",
            role="backend-engineer",
            business_unit="cloud",
            team="platform",
        )
    assert "not found in entitlement matrix" in str(exc_info.value)


@pytest.mark.asyncio
async def test_validate_grant_raises_for_escalated_access_level(
    policy_engine, session_id, correlation_id
):
    with pytest.raises(PolicyViolationError) as exc_info:
        await policy_engine.validate_grant(
            session_id=session_id,
            correlation_id=correlation_id,
            resource_type="github_repo",
            resource_id="platform-api",
            access_level="admin",
            role="backend-engineer",
            business_unit="cloud",
            team="platform",
        )
    assert "exceeds allowed" in str(exc_info.value)


@pytest.mark.asyncio
async def test_validate_grant_logs_violation_on_failure(
    policy_engine, mock_audit_repo, session_id, correlation_id
):
    with pytest.raises(PolicyViolationError):
        await policy_engine.validate_grant(
            session_id=session_id,
            correlation_id=correlation_id,
            resource_type="iam_group",
            resource_id="nonexistent-group",
            access_level="member",
            role="backend-engineer",
            business_unit="cloud",
            team="platform",
        )
    mock_audit_repo.log.assert_called()
    call_args = mock_audit_repo.log.call_args[0][0]
    assert call_args.action == "policy_violation"
    assert call_args.status == "failed"


@pytest.mark.asyncio
async def test_empty_entitlement_matrix_returns_empty_plan(
    mock_audit_repo, session_id, correlation_id
):
    empty_repo = MagicMock()
    empty_repo.get_by_role_bu_team = AsyncMock(return_value=[])
    engine = PolicyEngine(empty_repo, mock_audit_repo)

    plan = await engine.build_access_plan(
        session_id=session_id,
        correlation_id=correlation_id,
        role="unknown-role",
        business_unit="unknown-bu",
        team=None,
    )
    assert plan.is_empty
