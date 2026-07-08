"""Real ServiceNow client — Phase 2 stub.

Requires SERVICENOW_INSTANCE, SERVICENOW_USER, SERVICENOW_PASSWORD env vars.
Replace the mock client when you have sandbox access.
"""
from __future__ import annotations

import os

import httpx


class RealServiceNowClient:
    """Real ServiceNow REST client (Phase 2 — not yet implemented)."""

    def __init__(self) -> None:
        self._instance = os.getenv("SERVICENOW_INSTANCE", "")
        self._user = os.getenv("SERVICENOW_USER", "")
        self._password = os.getenv("SERVICENOW_PASSWORD", "")
        self._base_url = f"https://{self._instance}.service-now.com/api"

    async def order_now(self, item_sys_id: str, variables: dict) -> dict:
        raise NotImplementedError("Real ServiceNow client is Phase 2. Use mock mode.")

    async def add_to_cart(self, user_id: str, item_sys_id: str, variables: dict) -> dict:
        raise NotImplementedError("Real ServiceNow client is Phase 2. Use mock mode.")

    async def submit_order(self, user_id: str) -> dict:
        raise NotImplementedError("Real ServiceNow client is Phase 2. Use mock mode.")

    async def get_request_status(self, req_number: str) -> dict:
        raise NotImplementedError("Real ServiceNow client is Phase 2. Use mock mode.")

    async def get_item_status(self, req_number: str) -> dict:
        raise NotImplementedError("Real ServiceNow client is Phase 2. Use mock mode.")
