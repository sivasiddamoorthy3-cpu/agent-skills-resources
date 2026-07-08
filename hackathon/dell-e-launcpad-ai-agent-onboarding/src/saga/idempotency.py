from __future__ import annotations

import asyncio
import time
import uuid
from typing import Optional

from src.db.models import ProvisioningTask
from src.db.repository import TaskRepository


class IdempotencyManager:
    def __init__(self, task_repo: TaskRepository):
        self._tasks = task_repo

    def build_key(
        self, session_id: uuid.UUID, task_type: str, target_resource: str
    ) -> str:
        return f"{session_id}:{task_type}:{target_resource}"

    async def check_or_create(
        self,
        session_id: uuid.UUID,
        task_type: str,
        target_system: str,
        target_resource: str,
        is_critical: bool = True,
        compensation_action: Optional[dict] = None,
    ) -> tuple[ProvisioningTask, bool]:
        key = self.build_key(session_id, task_type, target_resource)
        existing = await self._tasks.get_by_idempotency_key(key)

        if existing:
            if existing.status == "completed":
                return existing, True
            if existing.status == "in_progress":
                await self._wait_for_completion(key)
                refreshed = await self._tasks.get_by_idempotency_key(key)
                return refreshed, refreshed.status == "completed"
            if existing.status == "failed":
                await self._tasks.update_status(existing.id, "pending")
                await self._tasks.increment_retry(existing.id)
                refreshed = await self._tasks.get_by_idempotency_key(key)
                return refreshed, False

        task = ProvisioningTask(
            session_id=session_id,
            task_type=task_type,
            target_system=target_system,
            target_resource=target_resource,
            status="pending",
            is_critical=is_critical,
            idempotency_key=key,
            compensation_action=compensation_action,
        )
        created = await self._tasks.create(task)
        return created, False

    async def _wait_for_completion(
        self, key: str, timeout: float = 60.0, poll_interval: float = 2.0
    ) -> None:
        start = time.monotonic()
        delay = 1.0
        while (time.monotonic() - start) < timeout:
            await asyncio.sleep(delay)
            delay = min(delay * 1.5, 10.0)  # exponential backoff, cap at 10s
            task = await self._tasks.get_by_idempotency_key(key)
            if task and task.status in ("completed", "failed", "rolled_back"):
                return
