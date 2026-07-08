from __future__ import annotations

import uuid
from typing import Optional

from crewai import Agent

from src.db.repository import AuditRepository, EntitlementRepository
from src.llm.config import get_llm_config
from src.llm.guardrails import GuardrailsValidator
from src.policy.engine import AccessGrant, AccessPlan, PolicyEngine


class ComplianceAgent:
    def __init__(
        self,
        policy_engine: PolicyEngine,
        entitlement_repo: EntitlementRepository,
        audit_repo: AuditRepository,
    ):
        self._policy = policy_engine
        self._entitlements = entitlement_repo
        self._audit = audit_repo
        self._config = get_llm_config()

    def build_crewai_agent(self, tools: list | None = None) -> Agent:
        return Agent(
            role="Compliance Agent",
            goal=(
                "Validate every proposed access grant against the entitlement matrix. "
                "Enforce least-privilege. Flag and block any grant not explicitly defined. "
                "Ensure no provisioning action executes without compliance review."
            ),
            backstory=(
                "You are the LaunchPad Compliance Agent. You are the security gatekeeper. "
                "Every access grant must pass through you before execution. "
                "You are thorough, uncompromising on policy, and document every decision."
            ),
            verbose=True,
            allow_delegation=False,
            tools=tools or [],
            llm=f"openai/{self._config.openai_model_primary}",
        )

    async def review_access_plan(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        plan: AccessPlan,
    ) -> tuple[list[AccessGrant], list[dict]]:
        approved: list[AccessGrant] = []
        violations: list[dict] = []

        entitlements = await self._entitlements.get_by_role_bu_team(
            plan.role, plan.business_unit, plan.team
        )
        validator = GuardrailsValidator(entitlements)

        for grant in plan.all_grants:
            try:
                validator.validate_grant(
                    grant.resource_type, grant.resource_id, grant.access_level
                )
                await self._policy.validate_grant(
                    session_id=session_id,
                    correlation_id=correlation_id,
                    resource_type=grant.resource_type,
                    resource_id=grant.resource_id,
                    access_level=grant.access_level,
                    role=plan.role,
                    business_unit=plan.business_unit,
                    team=plan.team,
                )
                approved.append(grant)
            except Exception as exc:
                violations.append({
                    "resource_id": grant.resource_id,
                    "resource_type": grant.resource_type,
                    "reason": str(exc),
                    "severity": "BLOCK",
                })

        return approved, violations

    async def validate_tool_call(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        tool_name: str,
        params: dict,
        role: str,
        business_unit: str,
        team: Optional[str],
    ) -> None:
        entitlements = await self._entitlements.get_by_role_bu_team(role, business_unit, team)
        validator = GuardrailsValidator(entitlements)
        validator.validate_tool_call(tool_name, params)
