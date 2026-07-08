"""Protocol defining the ServiceNow client interface.

Swappable implementations: MockServiceNowClient (dev), RealServiceNowClient (prod).
"""
from __future__ import annotations

from typing import Protocol


class ServiceNowClient(Protocol):
    """Protocol defining the ServiceNow client interface."""

    async def order_now(self, item_sys_id: str, variables: dict) -> dict:
        """Submit a single catalog item order. Returns response with REQ/RITM numbers."""
        ...

    async def add_to_cart(self, user_id: str, item_sys_id: str, variables: dict) -> dict:
        """Add an item to the user's cart."""
        ...

    async def submit_order(self, user_id: str) -> dict:
        """Submit the user's cart. Returns response with REQ + multiple RITMs."""
        ...

    async def get_request_status(self, req_number: str) -> dict:
        """Get status of a request by REQ number."""
        ...

    async def get_item_status(self, req_number: str) -> dict:
        """Get status of request items by REQ number."""
        ...
