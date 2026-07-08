"""Mock ServiceNow client with in-memory state and lazy time-based transitions.

Generates realistic REQ/RITM numbers and simulates state progressions:
  0-30s: requested → 30s+: in_process → 2.5min+: closed_complete
  10% deterministic rejection via hash of REQ number.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import md5


@dataclass
class MockRequest:
    req_number: str
    req_sys_id: str
    ritm_entries: list[dict] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def _is_rejected(self) -> bool:
        digest = int(md5(self.req_number.encode()).hexdigest(), 16)
        return (digest % 10) == 0

    def get_state(self) -> str:
        elapsed = (datetime.now(timezone.utc) - self.created_at).total_seconds()
        if self._is_rejected:
            return "closed_rejected" if elapsed >= 30 else "requested"
        if elapsed >= 150:
            return "closed_complete"
        elif elapsed >= 30:
            return "in_process"
        return "requested"


class MockServiceNowClient:
    """Mock ServiceNow client with in-memory state and lazy time-based transitions."""

    def __init__(self) -> None:
        self._requests: dict[str, MockRequest] = {}
        self._carts: dict[str, list[dict]] = {}
        self._req_counter: int = 12345
        self._ritm_counter: int = 67890

    def _next_req_number(self) -> str:
        num = f"REQ{self._req_counter:07d}"
        self._req_counter += 1
        return num

    def _next_ritm_number(self) -> str:
        num = f"RITM{self._ritm_counter:07d}"
        self._ritm_counter += 1
        return num

    async def order_now(self, item_sys_id: str, variables: dict) -> dict:
        req_number = self._next_req_number()
        req_sys_id = str(uuid.uuid4())
        ritm_number = self._next_ritm_number()
        ritm_sys_id = str(uuid.uuid4())

        mock_req = MockRequest(
            req_number=req_number,
            req_sys_id=req_sys_id,
            ritm_entries=[
                {"ritm_number": ritm_number, "ritm_sys_id": ritm_sys_id, "item_sys_id": item_sys_id}
            ],
        )
        self._requests[req_number] = mock_req

        return {
            "result": {
                "number": req_number,
                "request_number": req_number,
                "request_id": req_sys_id,
                "sys_id": req_sys_id,
                "table": "sc_request",
                "ritm_number": ritm_number,
                "ritm_sys_id": ritm_sys_id,
            }
        }

    async def add_to_cart(self, user_id: str, item_sys_id: str, variables: dict) -> dict:
        if user_id not in self._carts:
            self._carts[user_id] = []

        cart_item_id = str(uuid.uuid4())
        self._carts[user_id].append({
            "cart_item_id": cart_item_id,
            "item_sys_id": item_sys_id,
            "variables": variables,
        })

        return {"result": {"cart_item_id": cart_item_id, "subtotal": "0.00"}}

    async def submit_order(self, user_id: str) -> dict:
        cart_items = self._carts.pop(user_id, [])
        if not cart_items:
            return {"result": {"error": "Cart is empty"}}

        req_number = self._next_req_number()
        req_sys_id = str(uuid.uuid4())

        ritm_entries = []
        for item in cart_items:
            ritm_number = self._next_ritm_number()
            ritm_sys_id = str(uuid.uuid4())
            ritm_entries.append({
                "ritm_number": ritm_number,
                "ritm_sys_id": ritm_sys_id,
                "item_sys_id": item["item_sys_id"],
            })

        mock_req = MockRequest(
            req_number=req_number,
            req_sys_id=req_sys_id,
            ritm_entries=ritm_entries,
        )
        self._requests[req_number] = mock_req

        return {
            "result": {
                "number": req_number,
                "request_number": req_number,
                "request_id": req_sys_id,
                "sys_id": req_sys_id,
                "table": "sc_request",
                "items": [
                    {"number": e["ritm_number"], "sys_id": e["ritm_sys_id"], "table": "sc_req_item"}
                    for e in ritm_entries
                ],
            }
        }

    def register_existing(self, req_number: str, created_at: datetime) -> None:
        """Re-register a ticket from the DB after a restart so time-based transitions work."""
        if req_number not in self._requests:
            self._requests[req_number] = MockRequest(
                req_number=req_number,
                req_sys_id=str(uuid.uuid4()),
                created_at=created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc),
            )

    async def get_request_status(self, req_number: str) -> dict:
        mock_req = self._requests.get(req_number)
        if not mock_req:
            return {"result": []}
        state = mock_req.get_state()
        return {
            "result": [
                {
                    "number": mock_req.req_number,
                    "sys_id": mock_req.req_sys_id,
                    "request_state": state,
                    "state": state,
                    "opened_at": mock_req.created_at.isoformat(),
                    "sys_updated_on": datetime.now(timezone.utc).isoformat(),
                }
            ]
        }

    async def get_item_status(self, req_number: str) -> dict:
        mock_req = self._requests.get(req_number)
        if not mock_req:
            return {"result": []}
        state = mock_req.get_state()
        return {
            "result": [
                {
                    "number": entry["ritm_number"],
                    "sys_id": entry["ritm_sys_id"],
                    "state": state,
                    "request": {"value": mock_req.req_sys_id},
                    "opened_at": mock_req.created_at.isoformat(),
                    "sys_updated_on": datetime.now(timezone.utc).isoformat(),
                }
                for entry in mock_req.ritm_entries
            ]
        }
