from __future__ import annotations

import logging
import uuid
from typing import Any

from src.db.models import AuditLog, ProvisioningTask
from src.db.repository import AuditRepository, TaskRepository
from src.saga.compensation_actions import CompensationActions

logger = logging.getLogger(__name__)


class SagaCompensator:
    def __init__(
        self,
        task_repo: TaskRepository,
        audit_repo: AuditRepository,
        actions: CompensationActions,
    ):
        self._tasks = task_repo
        self._audit = audit_repo
        self._actions = actions

    async def execute_compensation(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
    ) -> list[dict[str, Any]]:
        completed_tasks = await self._tasks.get_completed_by_session(session_id)
        results = []

        for task in completed_tasks:
            result = await self._compensate_task(task, correlation_id)
            results.append(result)

        return results

    async def _compensate_task(
        self,
        task: ProvisioningTask,
        correlation_id: uuid.UUID,
    ) -> dict[str, Any]:
        if not task.compensation_action:
            logger.warning(
                "No compensation action for task %s (%s), skipping",
                task.id, task.task_type,
            )
            return {"task_id": str(task.id), "status": "skipped", "reason": "no compensation action"}

        try:
            result = await self._actions.execute(task.compensation_action)
            await self._tasks.update_status(task.id, "rolled_back")

            original_audit = await self._get_original_audit_id(task, correlation_id)
            await self._audit.log(AuditLog(
                session_id=task.session_id,
                action=f"{task.task_type}_compensation",
                actor="saga-compensator",
                actor_type="agent",
                target_resource=task.target_resource,
                target_system=task.target_system,
                status="rolled_back",
                details={"compensation_action": task.compensation_action, "result": result},
                rollback_ref=original_audit,
                correlation_id=correlation_id,
            ))

            logger.info("Compensated task %s (%s) successfully", task.id, task.task_type)
            return {"task_id": str(task.id), "task_type": task.task_type, "status": "rolled_back"}

        except Exception as exc:
            logger.error(
                "Compensation failed for task %s (%s): %s",
                task.id, task.task_type, exc,
            )
            await self._audit.log(AuditLog(
                session_id=task.session_id,
                action=f"{task.task_type}_compensation_failed",
                actor="saga-compensator",
                actor_type="agent",
                target_resource=task.target_resource,
                target_system=task.target_system,
                status="failed",
                details={"error": str(exc), "compensation_action": task.compensation_action},
                correlation_id=correlation_id,
            ))
            return {
                "task_id": str(task.id),
                "task_type": task.task_type,
                "status": "compensation_failed",
                "error": str(exc),
            }

    async def _get_original_audit_id(
        self, task: ProvisioningTask, correlation_id: uuid.UUID
    ) -> int | None:
        entries = await self._audit.get_by_session(task.session_id)
        for entry in entries:
            if (
                entry.target_resource == task.target_resource
                and entry.status == "success"
            ):
                return entry.id
        return None
