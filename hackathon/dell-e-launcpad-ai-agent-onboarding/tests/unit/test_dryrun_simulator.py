import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.dryrun.simulator import DryRunSimulator
from src.policy.engine import AccessGrant, AccessPlan


def make_grant(**kwargs) -> AccessGrant:
    defaults = dict(
        resource_type="iam_group",
        resource_id="cloud-engineers",
        access_level="member",
        approval_required=False,
        duration_days=None,
        entitlement_id=1,
        justification="onboarding",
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
def mock_task_repo():
    return MagicMock()


@pytest.fixture
def mock_audit_repo():
    repo = MagicMock()
    repo.log = AsyncMock()
    return repo


@pytest.fixture
def simulator(mock_task_repo, mock_audit_repo):
    return DryRunSimulator(mock_task_repo, mock_audit_repo)


def _build_plan(session_id, standard=None, privileged=None):
    return AccessPlan(
        session_id=session_id,
        role="backend-engineer",
        business_unit="cloud",
        team="platform",
        standard_grants=standard or [],
        privileged_grants=privileged or [],
    )


@pytest.mark.asyncio
async def test_simulate_plan_returns_simulated_grants(simulator, session_id, correlation_id):
    plan = _build_plan(
        session_id,
        standard=[
            make_grant(resource_type="iam_group", resource_id="grp-1"),
            make_grant(resource_type="github_repo", resource_id="repo-1"),
        ],
        privileged=[
            make_grant(resource_type="github_repo", resource_id="prod-config", approval_required=True),
        ],
    )
    result = await simulator.simulate_plan(session_id, correlation_id, plan)
    assert result["dry_run"] is True
    assert len(result["simulated_grants"]) == 3
    for sg in result["simulated_grants"]:
        assert sg["status"] == "[SIMULATED]"


@pytest.mark.asyncio
async def test_simulate_plan_logs_audit(simulator, mock_audit_repo, session_id, correlation_id):
    plan = _build_plan(session_id, standard=[make_grant()])
    await simulator.simulate_plan(session_id, correlation_id, plan)
    mock_audit_repo.log.assert_awaited_once()
    audit_log = mock_audit_repo.log.call_args[0][0]
    assert audit_log.action == "dry_run_simulation"
    assert audit_log.status == "simulated"


@pytest.mark.asyncio
async def test_simulate_plan_includes_diff_report(simulator, session_id, correlation_id):
    plan = _build_plan(
        session_id,
        standard=[
            make_grant(resource_type="iam_group", resource_id="grp-1"),
            make_grant(resource_type="github_repo", resource_id="repo-1"),
        ],
    )
    result = await simulator.simulate_plan(session_id, correlation_id, plan)
    diff = result["diff_report"]
    assert "iam" in diff
    assert "github" in diff
    assert any("grp-1" in entry for entry in diff["iam"])
    assert any("repo-1" in entry for entry in diff["github"])


@pytest.mark.asyncio
async def test_simulate_plan_includes_summary(simulator, session_id, correlation_id):
    plan = _build_plan(
        session_id,
        standard=[make_grant(), make_grant(resource_id="grp-2", entitlement_id=2)],
        privileged=[make_grant(resource_id="prod", approval_required=True, entitlement_id=3)],
    )
    result = await simulator.simulate_plan(session_id, correlation_id, plan)
    summary = result["summary"]
    assert summary["total"] == 3
    assert summary["standard"] == 2
    assert summary["privileged_requires_approval"] == 1
    assert summary["violations"] == 0


def test_simulate_grant_maps_system_correctly(simulator):
    mapping = {
        "iam_group": "iam",
        "github_repo": "github",
        "nexus_vm": "nexus",
        "teams_channel": "teams",
        "ssh_key": "github",
    }
    for resource_type, expected_system in mapping.items():
        grant = make_grant(resource_type=resource_type)
        sim = simulator._simulate_grant(grant)
        assert sim["system"] == expected_system, (
            f"Expected {expected_system} for {resource_type}, got {sim['system']}"
        )


def test_simulate_grant_unknown_type_maps_to_unknown(simulator):
    grant = make_grant(resource_type="magic_portal")
    sim = simulator._simulate_grant(grant)
    assert sim["system"] == "unknown"


@pytest.mark.asyncio
async def test_diff_report_marks_approval_required(simulator, session_id, correlation_id):
    plan = _build_plan(
        session_id,
        privileged=[
            make_grant(
                resource_type="github_repo",
                resource_id="prod-config",
                access_level="read",
                approval_required=True,
            ),
        ],
    )
    result = await simulator.simulate_plan(session_id, correlation_id, plan)
    diff = result["diff_report"]
    github_entries = diff["github"]
    assert len(github_entries) == 1
    assert "[APPROVAL REQUIRED]" in github_entries[0]
    assert "prod-config" in github_entries[0]


@pytest.mark.asyncio
async def test_simulate_plan_empty_plan(simulator, session_id, correlation_id):
    plan = _build_plan(session_id)
    result = await simulator.simulate_plan(session_id, correlation_id, plan)
    assert result["simulated_grants"] == []
    assert result["violations"] == []
    assert result["summary"]["total"] == 0
    assert result["summary"]["standard"] == 0
    assert result["summary"]["privileged_requires_approval"] == 0
