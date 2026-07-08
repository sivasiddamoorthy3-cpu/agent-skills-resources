from __future__ import annotations

import logging
from typing import Any

import httpx
from pydantic_settings import BaseSettings

from src.tools.circuit_breaker import get_circuit_breaker
from src.tools.retry import with_retry

logger = logging.getLogger(__name__)


class IAMConfig(BaseSettings):
    iam_api_url: str = ""
    iam_client_id: str = ""
    iam_client_secret: str = ""
    iam_token_url: str = ""

    class Config:
        env_file = ".env"
        extra = "ignore"


class IAMTool:
    def __init__(self, config: IAMConfig | None = None):
        self._config = config or IAMConfig()
        self._cb = get_circuit_breaker("iam")
        self._token: str | None = None

    async def _get_token(self) -> str:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                self._config.iam_token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._config.iam_client_id,
                    "client_secret": self._config.iam_client_secret,
                },
            )
            resp.raise_for_status()
            self._token = resp.json()["access_token"]
            return self._token

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"}

    async def add_user_to_group(self, user_id: str, group_id: str) -> dict[str, Any]:
        async def _call() -> dict[str, Any]:
            await self._get_token()
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{self._config.iam_api_url}/groups/{group_id}/members",
                    json={"user_id": user_id},
                    headers=self._headers(),
                    timeout=30,
                )
                resp.raise_for_status()
                logger.info("IAM: added user %s to group %s", user_id, group_id)
                return {"user_id": user_id, "group_id": group_id, "status": "added"}

        return await self._cb.call(
            with_retry, _call, max_retries=3, exceptions=(httpx.HTTPError,)
        )

    async def remove_user_from_group(self, user_id: str, group_id: str) -> dict[str, Any]:
        async def _call() -> dict[str, Any]:
            await self._get_token()
            async with httpx.AsyncClient() as client:
                resp = await client.delete(
                    f"{self._config.iam_api_url}/groups/{group_id}/members/{user_id}",
                    headers=self._headers(),
                    timeout=30,
                )
                resp.raise_for_status()
                logger.info("IAM: removed user %s from group %s", user_id, group_id)
                return {"user_id": user_id, "group_id": group_id, "status": "removed"}

        return await self._cb.call(
            with_retry, _call, max_retries=3, exceptions=(httpx.HTTPError,)
        )

    async def verify_membership(self, user_id: str, group_id: str) -> bool:
        async def _call() -> bool:
            await self._get_token()
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{self._config.iam_api_url}/groups/{group_id}/members/{user_id}",
                    headers=self._headers(),
                    timeout=15,
                )
                return resp.status_code == 200

        return await self._cb.call(
            with_retry, _call, max_retries=2, exceptions=(httpx.HTTPError,)
        )
