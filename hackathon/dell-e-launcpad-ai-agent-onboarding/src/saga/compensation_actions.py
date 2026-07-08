from __future__ import annotations

import logging
from typing import Any

from src.tools.iam_tool import IAMTool
from src.tools.github_tool import GitHubTool
from src.tools.nexus_tool import NexusTool
from src.tools.teams_tool import TeamsTool

logger = logging.getLogger(__name__)


class CompensationActions:
    def __init__(
        self,
        iam: IAMTool,
        github: GitHubTool,
        nexus: NexusTool,
        teams: TeamsTool,
    ):
        self._iam = iam
        self._github = github
        self._nexus = nexus
        self._teams = teams

    async def execute(self, action: dict[str, Any]) -> dict[str, Any]:
        action_type = action.get("action")
        handlers = {
            "remove_iam_group": self._remove_iam_group,
            "revoke_github_access": self._revoke_github_access,
            "revoke_ssh_key": self._revoke_ssh_key,
            "remove_teams_channel": self._remove_teams_channel,
            "destroy_nexus_vm": self._destroy_nexus_vm,
        }
        handler = handlers.get(action_type)
        if not handler:
            raise ValueError(f"Unknown compensation action type: {action_type!r}")
        return await handler(action)

    async def _remove_iam_group(self, action: dict[str, Any]) -> dict[str, Any]:
        user_id = action.get("user_id")
        group_id = action.get("group_id")
        if not user_id or not group_id:
            logger.warning("remove_iam_group: missing user_id or group_id, skipping")
            return {"status": "skipped", "reason": "missing user_id or group_id"}
        return await self._iam.remove_user_from_group(user_id, group_id)

    async def _revoke_github_access(self, action: dict[str, Any]) -> dict[str, Any]:
        username = action.get("username")
        repo = action.get("repo")
        if not username or not repo:
            logger.warning("revoke_github_access: missing username or repo, skipping")
            return {"status": "skipped", "reason": "missing username or repo"}
        return await self._github.revoke_repo_access(username, repo)

    async def _revoke_ssh_key(self, action: dict[str, Any]) -> dict[str, Any]:
        username = action.get("username")
        key_id = action.get("key_id")
        if not username or not key_id:
            logger.warning("revoke_ssh_key: missing username or key_id, skipping")
            return {"status": "skipped", "reason": "missing username or key_id"}
        return await self._github.revoke_ssh_key(username, key_id)

    async def _remove_teams_channel(self, action: dict[str, Any]) -> dict[str, Any]:
        user_email = action.get("user_email")
        team_id = action.get("team_id")
        channel_id = action.get("channel_id")
        membership_id = action.get("membership_id")
        if not user_email or not team_id or not channel_id or not membership_id:
            logger.warning("remove_teams_channel: missing required fields, skipping")
            return {"status": "skipped", "reason": "missing required fields"}
        return await self._teams.remove_from_channel(user_email, team_id, channel_id, membership_id)

    async def _destroy_nexus_vm(self, action: dict[str, Any]) -> dict[str, Any]:
        vm_id = action.get("vm_id")
        if not vm_id:
            logger.warning("destroy_nexus_vm: no vm_id in compensation action, skipping")
            return {"status": "skipped", "reason": "no vm_id"}
        return await self._nexus.destroy_vm(vm_id)
