from __future__ import annotations

import uuid
from typing import Any, Optional

from src.db.models import AuditLog
from src.db.repository import AuditRepository, TaskRepository
from src.policy.engine import AccessGrant, AccessPlan


class DryRunSimulator:
    _SYSTEM_MAP: dict[str, str] = {
        "iam_group": "iam",
        "github_repo": "github",
        "nexus_vm": "nexus",
        "teams_channel": "teams",
        "ssh_key": "github",
    }

    def __init__(self, task_repo: TaskRepository, audit_repo: AuditRepository):
        self._tasks = task_repo
        self._audit = audit_repo

    async def simulate_plan(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        plan: AccessPlan,
    ) -> dict[str, Any]:
        simulated_grants = []
        violations = []

        for grant in plan.all_grants:
            sim_result = self._simulate_grant(grant)
            simulated_grants.append(sim_result)

        await self._audit.log(AuditLog(
            session_id=session_id,
            action="dry_run_simulation",
            actor="dry-run-simulator",
            actor_type="agent",
            target_resource=f"access_plan:{plan.role}/{plan.business_unit}",
            target_system="dryrun",
            status="simulated",
            details={
                "total_grants": len(simulated_grants),
                "standard": len(plan.standard_grants),
                "privileged": len(plan.privileged_grants),
                "violations": len(violations),
            },
            correlation_id=correlation_id,
        ))

        return {
            "session_id": str(session_id),
            "dry_run": True,
            "role": plan.role,
            "business_unit": plan.business_unit,
            "team": plan.team,
            "simulated_grants": simulated_grants,
            "violations": violations,
            "diff_report": self._build_diff_report(plan),
            "summary": {
                "total": len(simulated_grants),
                "standard": len(plan.standard_grants),
                "privileged_requires_approval": len(plan.privileged_grants),
                "violations": len(violations),
            },
        }

    def _simulate_grant(self, grant: AccessGrant) -> dict[str, Any]:
        return {
            "resource_type": grant.resource_type,
            "resource_id": grant.resource_id,
            "access_level": grant.access_level,
            "approval_required": grant.approval_required,
            "duration_days": grant.duration_days,
            "system": self._SYSTEM_MAP.get(grant.resource_type, "unknown"),
            "justification": grant.justification,
            "status": "[SIMULATED]",
        }

    def _build_diff_report(self, plan: AccessPlan) -> dict[str, Any]:
        report: dict[str, list[str]] = {
            "iam": [],
            "github": [],
            "nexus": [],
            "teams": [],
        }
        for grant in plan.all_grants:
            system = self._SYSTEM_MAP.get(grant.resource_type, "other")
            approval_note = " [APPROVAL REQUIRED]" if grant.approval_required else ""
            report.setdefault(system, []).append(
                f"+ {grant.resource_id} ({grant.access_level}){approval_note}"
            )
        return report
