import pytest
from unittest.mock import AsyncMock, MagicMock

from src.saga.compensation_actions import CompensationActions


@pytest.fixture
def mock_iam():
    iam = MagicMock()
    iam.remove_user_from_group = AsyncMock(return_value={"status": "success"})
    return iam


@pytest.fixture
def mock_github():
    github = MagicMock()
    github.revoke_repo_access = AsyncMock(return_value={"status": "success"})
    github.revoke_ssh_key = AsyncMock(return_value={"status": "success"})
    return github


@pytest.fixture
def mock_nexus():
    nexus = MagicMock()
    nexus.destroy_vm = AsyncMock(return_value={"status": "success"})
    return nexus


@pytest.fixture
def mock_teams():
    teams = MagicMock()
    teams.remove_from_channel = AsyncMock(return_value={"status": "success"})
    return teams


@pytest.fixture
def compensation(mock_iam, mock_github, mock_nexus, mock_teams):
    return CompensationActions(
        iam=mock_iam,
        github=mock_github,
        nexus=mock_nexus,
        teams=mock_teams,
    )


@pytest.mark.asyncio
async def test_execute_remove_iam_group(compensation, mock_iam):
    action = {"action": "remove_iam_group", "user_id": "u123", "group_id": "g456"}
    result = await compensation.execute(action)
    assert result == {"status": "success"}
    mock_iam.remove_user_from_group.assert_awaited_once_with("u123", "g456")


@pytest.mark.asyncio
async def test_execute_revoke_github_access(compensation, mock_github):
    action = {"action": "revoke_github_access", "username": "jdoe", "repo": "platform-api"}
    result = await compensation.execute(action)
    assert result == {"status": "success"}
    mock_github.revoke_repo_access.assert_awaited_once_with("jdoe", "platform-api")


@pytest.mark.asyncio
async def test_execute_revoke_ssh_key(compensation, mock_github):
    action = {"action": "revoke_ssh_key", "username": "jdoe", "key_id": "key-789"}
    result = await compensation.execute(action)
    assert result == {"status": "success"}
    mock_github.revoke_ssh_key.assert_awaited_once_with("jdoe", "key-789")


@pytest.mark.asyncio
async def test_execute_remove_teams_channel(compensation, mock_teams):
    action = {
        "action": "remove_teams_channel",
        "user_email": "jdoe@example.com",
        "team_id": "t1",
        "channel_id": "c1",
        "membership_id": "m1",
    }
    result = await compensation.execute(action)
    assert result == {"status": "success"}
    mock_teams.remove_from_channel.assert_awaited_once_with(
        "jdoe@example.com", "t1", "c1", "m1"
    )


@pytest.mark.asyncio
async def test_execute_destroy_nexus_vm(compensation, mock_nexus):
    action = {"action": "destroy_nexus_vm", "vm_id": "vm-42"}
    result = await compensation.execute(action)
    assert result == {"status": "success"}
    mock_nexus.destroy_vm.assert_awaited_once_with("vm-42")


@pytest.mark.asyncio
async def test_execute_destroy_nexus_vm_no_vm_id_skips(compensation, mock_nexus):
    action = {"action": "destroy_nexus_vm"}
    result = await compensation.execute(action)
    assert result == {"status": "skipped", "reason": "no vm_id"}
    mock_nexus.destroy_vm.assert_not_awaited()


@pytest.mark.asyncio
async def test_execute_unknown_action_raises(compensation):
    action = {"action": "nuke_everything"}
    with pytest.raises(ValueError, match="Unknown compensation action type"):
        await compensation.execute(action)
