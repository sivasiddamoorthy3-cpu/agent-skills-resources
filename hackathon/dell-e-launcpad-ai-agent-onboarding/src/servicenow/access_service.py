"""Business logic for ServiceNow access request submission and status tracking.

Orchestrates template resolution, SN client calls, and DB persistence.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

from src.servicenow.client_protocol import ServiceNowClient
from src.servicenow.mock_client import MockServiceNowClient
from src.servicenow.template_engine import (
    TemplateResolutionError,
    build_user_context,
    resolve_template,
)

logger = logging.getLogger(__name__)

STATE_MAP = {
    "requested": "requested",
    "in_process": "in_progress",
    "closed_complete": "completed",
    "closed_rejected": "failed",
    "closed_incomplete": "failed",
    "closed_cancelled": "failed",
}

# Singleton client
_sn_client: Optional[ServiceNowClient] = None


def get_sn_client() -> ServiceNowClient:
    """Factory: returns mock or real client based on SERVICENOW_MODE config."""
    global _sn_client
    if _sn_client is None:
        mode = os.getenv("SERVICENOW_MODE", "mock")
        if mode == "real":
            from src.servicenow.real_client import RealServiceNowClient
            _sn_client = RealServiceNowClient()
        else:
            _sn_client = MockServiceNowClient()
    return _sn_client


def map_sn_state(sn_state: str, current_status: str = "requested") -> str:
    """Map ServiceNow state to Launchpad status."""
    mapped = STATE_MAP.get(sn_state)
    if mapped is None:
        logger.warning("Unknown ServiceNow state '%s', keeping '%s'", sn_state, current_status)
        return current_status
    return mapped


class AccessRequestService:
    """Orchestrates ServiceNow access request lifecycle."""

    def __init__(self, db: Any) -> None:
        self._db = db
        self._sn_client = get_sn_client()
        self._cache_ttl = int(os.getenv("STATUS_CACHE_TTL_SECONDS", "30"))

    async def _get_service(self, service_id: int) -> Optional[dict]:
        row = await self._db.pool.fetchrow(
            "SELECT * FROM sn_service_catalog WHERE id=$1 AND active=TRUE", service_id
        )
        return dict(row) if row else None

    async def _get_pending(self, session_employee_id: str, service_id: int) -> Optional[dict]:
        row = await self._db.pool.fetchrow(
            """SELECT * FROM sn_access_requests
               WHERE requester_id=$1 AND service_id=$2 AND status IN ('requested', 'in_progress')
               LIMIT 1""",
            session_employee_id, service_id,
        )
        return dict(row) if row else None

    async def list_services(self) -> list[dict]:
        rows = await self._db.pool.fetch(
            "SELECT * FROM sn_service_catalog WHERE active=TRUE ORDER BY name"
        )
        return [dict(r) for r in rows]

    async def get_service(self, service_id: int) -> Optional[dict]:
        return await self._get_service(service_id)

    async def list_requests(self, requester_id: str) -> list[dict]:
        rows = await self._db.pool.fetch(
            """SELECT r.*, s.name as service_name
               FROM sn_access_requests r
               JOIN sn_service_catalog s ON r.service_id = s.id
               WHERE r.requester_id=$1
               ORDER BY r.created_at DESC""",
            requester_id,
        )
        result = []
        for row in rows:
            req = dict(row)
            req = await self._refresh_status(req)
            result.append(req)
        return result

    async def submit_request(self, requester_id: str, service_id: int, user_context: dict) -> dict:
        service = await self._get_service(service_id)
        if not service:
            raise ValueError("Service not found or inactive")

        pending = await self._get_pending(requester_id, service_id)
        if pending:
            raise ValueError("A pending request already exists for this service")

        context = build_user_context(user_context)
        template = service["request_template"]
        if isinstance(template, str):
            template = json.loads(template)

        resolved = resolve_template(template, context)

        sn_response = await self._sn_client.order_now(
            item_sys_id=service.get("servicenow_item_sys_id") or "mock-sys-id",
            variables=resolved.get("variables", {}),
        )

        result = sn_response.get("result", {})
        req_number = result.get("request_number") or result.get("number")
        ritm_number = result.get("ritm_number")

        row = await self._db.pool.fetchrow(
            """INSERT INTO sn_access_requests
                (requester_id, service_id, ticket_id, ritm_id, status,
                 servicenow_state, request_payload, response_payload)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
               RETURNING *""",
            requester_id, service_id, req_number, ritm_number, "requested",
            "requested", json.dumps(resolved), json.dumps(sn_response),
        )
        record = dict(row)
        record["service_name"] = service["name"]
        return record

    async def submit_bulk(self, requester_id: str, service_ids: list[int], user_context: dict) -> dict:
        skipped = []
        services_to_submit = []

        for sid in service_ids:
            service = await self._get_service(sid)
            if not service:
                skipped.append({"service_id": sid, "reason": "Service not found or inactive"})
                continue

            pending = await self._get_pending(requester_id, sid)
            if pending:
                skipped.append({"service_id": sid, "service_name": service["name"], "reason": "Pending request exists"})
                continue

            context = build_user_context(user_context)
            template = service["request_template"]
            if isinstance(template, str):
                template = json.loads(template)
            resolved = resolve_template(template, context)

            await self._sn_client.add_to_cart(
                user_id=requester_id,
                item_sys_id=service.get("servicenow_item_sys_id") or "mock-sys-id",
                variables=resolved.get("variables", {}),
            )
            services_to_submit.append({"service": service, "resolved": resolved})

        if not services_to_submit:
            return {"requests": [], "skipped": skipped}

        sn_response = await self._sn_client.submit_order(user_id=requester_id)
        result = sn_response.get("result", {})
        req_number = result.get("request_number") or result.get("number")
        items = result.get("items", [])

        records = []
        for i, entry in enumerate(services_to_submit):
            service = entry["service"]
            resolved = entry["resolved"]
            ritm_number = items[i]["number"] if i < len(items) else None

            row = await self._db.pool.fetchrow(
                """INSERT INTO sn_access_requests
                    (requester_id, service_id, ticket_id, ritm_id, status,
                     servicenow_state, request_payload, response_payload)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
                   RETURNING *""",
                requester_id, service["id"], req_number, ritm_number, "requested",
                "requested", json.dumps(resolved), json.dumps(sn_response),
            )
            record = dict(row)
            record["service_name"] = service["name"]
            records.append(record)

        return {"requests": records, "skipped": skipped}

    async def _refresh_status(self, req: dict) -> dict:
        """Poll mock SN client for status if cached status is stale."""
        if req["status"] in ("completed", "failed"):
            return req

        updated_at = req.get("updated_at")
        if isinstance(updated_at, datetime):
            now = datetime.now(timezone.utc)
            if updated_at.tzinfo is None:
                updated_at = updated_at.replace(tzinfo=timezone.utc)
            age = (now - updated_at).total_seconds()
        else:
            age = self._cache_ttl + 1

        if age < self._cache_ttl:
            return req

        ticket_id = req.get("ticket_id")
        if not ticket_id:
            return req

        sn_response = await self._sn_client.get_request_status(ticket_id)
        results = sn_response.get("result", [])
        if not results:
            if hasattr(self._sn_client, "register_existing") and req.get("created_at"):
                self._sn_client.register_existing(ticket_id, req["created_at"])
                sn_response = await self._sn_client.get_request_status(ticket_id)
                results = sn_response.get("result", [])
            if not results:
                return req

        sn_state = results[0].get("request_state") or results[0].get("state", "requested")
        new_status = map_sn_state(sn_state, current_status=req["status"])

        await self._db.pool.execute(
            "UPDATE sn_access_requests SET status=$1, servicenow_state=$2, updated_at=NOW() WHERE id=$3",
            new_status, sn_state, req["id"],
        )
        req["status"] = new_status
        req["servicenow_state"] = sn_state
        req["updated_at"] = datetime.now(timezone.utc)
        return req
