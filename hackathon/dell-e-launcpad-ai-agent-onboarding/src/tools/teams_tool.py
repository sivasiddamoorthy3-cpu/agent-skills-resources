from __future__ import annotations

import logging
from typing import Any

import httpx
from pydantic_settings import BaseSettings

from src.tools.circuit_breaker import get_circuit_breaker
from src.tools.retry import with_retry

logger = logging.getLogger(__name__)


class TeamsConfig(BaseSettings):
    teams_tenant_id: str = ""
    teams_client_id: str = ""
    teams_client_secret: str = ""
    teams_webhook_url: str = ""

    class Config:
        env_file = ".env"
        extra = "ignore"


class TeamsTool:
    def __init__(self, config: TeamsConfig | None = None):
        self._config = config or TeamsConfig()
        self._cb = get_circuit_breaker("teams")
        self._token: str | None = None

    async def _get_token(self) -> str:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"https://login.microsoftonline.com/{self._config.teams_tenant_id}/oauth2/v2.0/token",
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._config.teams_client_id,
                    "client_secret": self._config.teams_client_secret,
                    "scope": "https://graph.microsoft.com/.default",
                },
            )
            resp.raise_for_status()
            self._token = resp.json()["access_token"]
            return self._token

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    async def add_to_channel(
        self, user_email: str, team_id: str, channel_id: str
    ) -> dict[str, Any]:
        async def _call() -> dict[str, Any]:
            await self._get_token()
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"https://graph.microsoft.com/v1.0/teams/{team_id}/channels/{channel_id}/members",
                    json={
                        "@odata.type": "#microsoft.graph.aadUserConversationMember",
                        "roles": [],
                        "user@odata.bind": f"https://graph.microsoft.com/v1.0/users('{user_email}')",
                    },
                    headers=self._headers(),
                    timeout=30,
                )
                resp.raise_for_status()
                logger.info("Teams: added %s to channel %s", user_email, channel_id)
                return {"user_email": user_email, "channel_id": channel_id, "status": "added"}

        return await self._cb.call(
            with_retry, _call, max_retries=3, exceptions=(httpx.HTTPError,)
        )

    async def remove_from_channel(
        self, user_email: str, team_id: str, channel_id: str, membership_id: str
    ) -> dict[str, Any]:
        async def _call() -> dict[str, Any]:
            await self._get_token()
            async with httpx.AsyncClient() as client:
                resp = await client.delete(
                    f"https://graph.microsoft.com/v1.0/teams/{team_id}/channels/{channel_id}/members/{membership_id}",
                    headers=self._headers(),
                    timeout=30,
                )
                resp.raise_for_status()
                logger.info("Teams: removed %s from channel %s", user_email, channel_id)
                return {"user_email": user_email, "channel_id": channel_id, "status": "removed"}

        return await self._cb.call(
            with_retry, _call, max_retries=3, exceptions=(httpx.HTTPError,)
        )

    async def send_dm(self, user_email: str, message: str) -> dict[str, Any]:
        async def _call() -> dict[str, Any]:
            await self._get_token()
            async with httpx.AsyncClient() as client:
                chat_resp = await client.post(
                    "https://graph.microsoft.com/v1.0/chats",
                    json={
                        "chatType": "oneOnOne",
                        "members": [
                            {
                                "@odata.type": "#microsoft.graph.aadUserConversationMember",
                                "roles": ["owner"],
                                "user@odata.bind": f"https://graph.microsoft.com/v1.0/users('{user_email}')",
                            }
                        ],
                    },
                    headers=self._headers(),
                    timeout=30,
                )
                chat_resp.raise_for_status()
                chat_id = chat_resp.json()["id"]

                msg_resp = await client.post(
                    f"https://graph.microsoft.com/v1.0/chats/{chat_id}/messages",
                    json={"body": {"content": message}},
                    headers=self._headers(),
                    timeout=30,
                )
                msg_resp.raise_for_status()
                logger.info("Teams: sent DM to %s", user_email)
                return {"user_email": user_email, "chat_id": chat_id, "status": "sent"}

        return await self._cb.call(
            with_retry, _call, max_retries=3, exceptions=(httpx.HTTPError,)
        )

    async def send_adaptive_card(
        self, user_email: str, card_payload: dict[str, Any]
    ) -> dict[str, Any]:
        async def _call() -> dict[str, Any]:
            await self._get_token()
            async with httpx.AsyncClient() as client:
                chat_resp = await client.post(
                    "https://graph.microsoft.com/v1.0/chats",
                    json={
                        "chatType": "oneOnOne",
                        "members": [
                            {
                                "@odata.type": "#microsoft.graph.aadUserConversationMember",
                                "roles": ["owner"],
                                "user@odata.bind": f"https://graph.microsoft.com/v1.0/users('{user_email}')",
                            }
                        ],
                    },
                    headers=self._headers(),
                    timeout=30,
                )
                chat_resp.raise_for_status()
                chat_id = chat_resp.json()["id"]

                msg_resp = await client.post(
                    f"https://graph.microsoft.com/v1.0/chats/{chat_id}/messages",
                    json={
                        "body": {"contentType": "html", "content": "<attachment id=\"1\"></attachment>"},
                        "attachments": [
                            {
                                "id": "1",
                                "contentType": "application/vnd.microsoft.card.adaptive",
                                "content": card_payload,
                            }
                        ],
                    },
                    headers=self._headers(),
                    timeout=30,
                )
                msg_resp.raise_for_status()
                logger.info("Teams: sent adaptive card to %s", user_email)
                return {"user_email": user_email, "chat_id": chat_id, "status": "sent"}

        return await self._cb.call(
            with_retry, _call, max_retries=3, exceptions=(httpx.HTTPError,)
        )
