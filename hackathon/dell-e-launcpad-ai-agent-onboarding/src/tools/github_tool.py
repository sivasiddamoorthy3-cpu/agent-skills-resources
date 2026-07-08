from __future__ import annotations

import logging
from typing import Any

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic_settings import BaseSettings

from src.tools.circuit_breaker import get_circuit_breaker
from src.tools.retry import with_retry

logger = logging.getLogger(__name__)


class GitHubConfig(BaseSettings):
    github_token: str = ""
    github_org: str = ""
    github_api_url: str = "https://api.github.com"

    class Config:
        env_file = ".env"
        extra = "ignore"


class GitHubTool:
    def __init__(self, config: GitHubConfig | None = None):
        self._config = config or GitHubConfig()
        self._cb = get_circuit_breaker("github")

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._config.github_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    async def grant_repo_access(
        self, username: str, repo: str, access_level: str
    ) -> dict[str, Any]:
        permission_map = {"read": "pull", "write": "push", "admin": "admin"}
        permission = permission_map.get(access_level, "pull")

        async def _call() -> dict[str, Any]:
            async with httpx.AsyncClient() as client:
                resp = await client.put(
                    f"{self._config.github_api_url}/repos/{self._config.github_org}/{repo}/collaborators/{username}",
                    json={"permission": permission},
                    headers=self._headers(),
                    timeout=30,
                )
                resp.raise_for_status()
                logger.info("GitHub: granted %s %s access to %s", username, access_level, repo)
                return {"username": username, "repo": repo, "access_level": access_level, "status": "granted"}

        return await self._cb.call(
            with_retry, _call, max_retries=3, exceptions=(httpx.HTTPError,)
        )

    async def revoke_repo_access(self, username: str, repo: str) -> dict[str, Any]:
        async def _call() -> dict[str, Any]:
            async with httpx.AsyncClient() as client:
                resp = await client.delete(
                    f"{self._config.github_api_url}/repos/{self._config.github_org}/{repo}/collaborators/{username}",
                    headers=self._headers(),
                    timeout=30,
                )
                resp.raise_for_status()
                logger.info("GitHub: revoked %s access to %s", username, repo)
                return {"username": username, "repo": repo, "status": "revoked"}

        return await self._cb.call(
            with_retry, _call, max_retries=3, exceptions=(httpx.HTTPError,)
        )

    async def add_team_member(self, username: str, team_slug: str) -> dict[str, Any]:
        async def _call() -> dict[str, Any]:
            async with httpx.AsyncClient() as client:
                resp = await client.put(
                    f"{self._config.github_api_url}/orgs/{self._config.github_org}/teams/{team_slug}/memberships/{username}",
                    json={"role": "member"},
                    headers=self._headers(),
                    timeout=30,
                )
                resp.raise_for_status()
                logger.info("GitHub: added %s to team %s", username, team_slug)
                return {"username": username, "team": team_slug, "status": "added"}

        return await self._cb.call(
            with_retry, _call, max_retries=3, exceptions=(httpx.HTTPError,)
        )

    async def generate_and_add_ssh_key(
        self, username: str, key_title: str
    ) -> dict[str, Any]:
        private_key = Ed25519PrivateKey.generate()
        public_key = private_key.public_key()

        private_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.OpenSSH,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode()

        public_openssh = public_key.public_bytes(
            encoding=serialization.Encoding.OpenSSH,
            format=serialization.PublicFormat.OpenSSH,
        ).decode()

        async def _call() -> dict[str, Any]:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{self._config.github_api_url}/users/{username}/keys",
                    json={"title": key_title, "key": public_openssh},
                    headers=self._headers(),
                    timeout=30,
                )
                resp.raise_for_status()
                key_id = resp.json().get("id")
                logger.info("GitHub: added SSH key for %s (key_id=%s)", username, key_id)
                return {
                    "username": username,
                    "key_id": key_id,
                    "public_key": public_openssh,
                    "private_key": private_pem,
                    "status": "added",
                }

        return await self._cb.call(
            with_retry, _call, max_retries=3, exceptions=(httpx.HTTPError,)
        )

    async def revoke_ssh_key(self, username: str, key_id: int) -> dict[str, Any]:
        async def _call() -> dict[str, Any]:
            async with httpx.AsyncClient() as client:
                resp = await client.delete(
                    f"{self._config.github_api_url}/users/{username}/keys/{key_id}",
                    headers=self._headers(),
                    timeout=30,
                )
                resp.raise_for_status()
                logger.info("GitHub: revoked SSH key %s for %s", key_id, username)
                return {"username": username, "key_id": key_id, "status": "revoked"}

        return await self._cb.call(
            with_retry, _call, max_retries=3, exceptions=(httpx.HTTPError,)
        )
