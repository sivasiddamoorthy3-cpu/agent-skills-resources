from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Optional

from src.db.models import AuditLog, EntitlementMatrix
from src.db.repository import AuditRepository, EntitlementRepository


@dataclass
class AccessGrant:
    resource_type: str
    resource_id: str
    access_level: str
    approval_required: bool
    duration_days: Optional[int]
    entitlement_id: int
    justification: str = ""


@dataclass
class AccessPlan:
    session_id: uuid.UUID
    role: str
    business_unit: str
    team: Optional[str]
    standard_grants: list[AccessGrant] = field(default_factory=list)
    privileged_grants: list[AccessGrant] = field(default_factory=list)

    @property
    def all_grants(self) -> list[AccessGrant]:
        return self.standard_grants + self.privileged_grants

    @property
    def is_empty(self) -> bool:
        return not self.standard_grants and not self.privileged_grants


class PolicyViolationError(Exception):
    def __init__(self, resource_id: str, reason: str):
        self.resource_id = resource_id
        self.reason = reason
        super().__init__(f"Policy violation for '{resource_id}': {reason}")


class PolicyEngine:
    def __init__(
        self,
        entitlement_repo: EntitlementRepository,
        audit_repo: AuditRepository,
    ):
        self._entitlements = entitlement_repo
        self._audit = audit_repo

    async def build_access_plan(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        role: str,
        business_unit: str,
        team: Optional[str],
    ) -> AccessPlan:
        rows = await self._entitlements.get_by_role_bu_team(role, business_unit, team)

        plan = AccessPlan(
            session_id=session_id,
            role=role,
            business_unit=business_unit,
            team=team,
        )

        for row in rows:
            grant = AccessGrant(
                resource_type=row.resource_type,
                resource_id=row.resource_id,
                access_level=row.access_level,
                approval_required=row.approval_required,
                duration_days=row.duration_days,
                entitlement_id=row.id,
                justification=(
                    f"Entitlement matrix row {row.id}: "
                    f"{row.role}/{row.business_unit}/{row.team or 'any'} "
                    f"→ {row.resource_type}:{row.resource_id} ({row.access_level})"
                ),
            )
            if row.approval_required:
                plan.privileged_grants.append(grant)
            else:
                plan.standard_grants.append(grant)

        await self._audit.log(AuditLog(
            session_id=session_id,
            action="policy_lookup",
            actor="compliance-agent",
            actor_type="agent",
            target_resource=f"entitlement_matrix:{role}/{business_unit}/{team}",
            target_system="policy",
            status="success",
            details={
                "standard_grants": len(plan.standard_grants),
                "privileged_grants": len(plan.privileged_grants),
                "total": len(rows),
            },
            correlation_id=correlation_id,
        ))

        return plan

    async def validate_grant(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        resource_type: str,
        resource_id: str,
        access_level: str,
        role: str,
        business_unit: str,
        team: Optional[str],
    ) -> EntitlementMatrix:
        rows = await self._entitlements.get_by_role_bu_team(role, business_unit, team)
        matching = [
            r for r in rows
            if r.resource_type == resource_type
            and r.resource_id == resource_id
        ]

        if not matching:
            await self._log_violation(
                session_id, correlation_id, resource_id,
                "not found in entitlement matrix"
            )
            raise PolicyViolationError(resource_id, "not found in entitlement matrix")

        entitlement = matching[0]
        level_order = ["read", "member", "write", "owner", "admin"]
        requested_idx = level_order.index(access_level) if access_level in level_order else -1
        allowed_idx = level_order.index(entitlement.access_level) if entitlement.access_level in level_order else -1

        if requested_idx > allowed_idx:
            await self._log_violation(
                session_id, correlation_id, resource_id,
                f"requested access_level '{access_level}' exceeds allowed '{entitlement.access_level}'"
            )
            raise PolicyViolationError(
                resource_id,
                f"requested '{access_level}' exceeds allowed '{entitlement.access_level}'"
            )

        return entitlement

    async def _log_violation(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        resource_id: str,
        reason: str,
    ) -> None:
        await self._audit.log(AuditLog(
            session_id=session_id,
            action="policy_violation",
            actor="compliance-agent",
            actor_type="agent",
            target_resource=resource_id,
            target_system="policy",
            status="failed",
            details={"reason": reason},
            correlation_id=correlation_id,
        ))
