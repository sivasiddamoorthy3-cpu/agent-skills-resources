from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any, Optional, TYPE_CHECKING

from crewai import Crew, Process, Task

from src.agents.compliance import ComplianceAgent
from src.agents.crewai_tools import (
    make_generate_checklist_tool,
    make_provision_standard_grants_tool,
    make_review_compliance_tool,
    make_setup_provisioned_vms_tool,
    make_submit_privileged_approvals_tool,
    make_transition_state_tool,
    make_verify_checklist_tool,
)
from src.agents.notification import NotificationAgent
from src.agents.orchestrator import OrchestratorAgent
from src.agents.provisioning import ProvisioningAgent
from src.approval.manager import ApprovalManager
from src.checklist.generator import ChecklistGenerator
from src.checklist.verifier import ChecklistVerifier
from src.db.repository import AuditRepository
from src.dryrun.simulator import DryRunSimulator
from src.policy.engine import PolicyEngine
from src.saga.compensation import SagaCompensator
from src.session.manager import SessionManager
from src.session.state_machine import SessionState, SessionStateMachine

if TYPE_CHECKING:
    from src.events.bus import EventBus

logger = logging.getLogger(__name__)


class OnboardingCrew:
    """Orchestrates the end-to-end onboarding pipeline using CrewAI agents.

    The pipeline is split into two phases:

    1. **Deterministic pre-flight** (runs in the caller's async context):
       state-machine bootstrap, access-plan lookup, dry-run short-circuit.

    2. **CrewAI crew execution** (runs in a thread-pool via
       ``asyncio.to_thread`` so the event loop stays responsive):
       compliance review, checklist generation, privileged-grant approval,
       standard-grant provisioning (including VM environment setup with
       parallel binary downloads for Go, Node.js, kubectl, and Kafka),
       and automated verification — each performed by a dedicated CrewAI
       ``Agent`` with injected ``BaseTool`` wrappers around the real async
       business logic.
    """

    def __init__(
        self,
        orchestrator: OrchestratorAgent,
        provisioning: ProvisioningAgent,
        compliance: ComplianceAgent,
        notification: NotificationAgent,
        session_manager: SessionManager,
        policy_engine: PolicyEngine,
        approval_manager: ApprovalManager,
        checklist_generator: ChecklistGenerator,
        checklist_verifier: ChecklistVerifier,
        saga_compensator: SagaCompensator,
        dry_run_simulator: DryRunSimulator,
        audit_repo: AuditRepository,
        event_bus: Optional[EventBus] = None,
    ):
        self._orchestrator = orchestrator
        self._provisioning = provisioning
        self._compliance = compliance
        self._notification = notification
        self._session_manager = session_manager
        self._policy = policy_engine
        self._approvals = approval_manager
        self._checklist_gen = checklist_generator
        self._checklist_ver = checklist_verifier
        self._saga = saga_compensator
        self._dryrun = dry_run_simulator
        self._audit = audit_repo
        self._event_bus = event_bus

    # ── Public API (contract unchanged) ──────────────────────────────

    async def run_onboarding(
        self,
        session_id: uuid.UUID,
        manager_email: str,
        conversation_history: Optional[list[dict]] = None,
    ) -> dict[str, Any]:
        session = await self._session_manager.get(session_id)
        if not session:
            raise ValueError(f"Session {session_id} not found")

        correlation_id = session.correlation_id

        try:
            # ── 1. State-machine bootstrap ───────────────────────────
            current = SessionState(session.status)
            sm = SessionStateMachine(current)

            # Reset FAILED sessions to RETRY so the pipeline can re-run
            if current == SessionState.FAILED and sm.can_transition(SessionState.RETRY):
                sm.transition(SessionState.RETRY)
                await self._session_manager.transition(session_id, SessionState.RETRY)
                current = SessionState.RETRY

            if sm.can_transition(SessionState.PROFILING):
                sm.transition(SessionState.PROFILING)
                await self._session_manager.transition(session_id, SessionState.PROFILING)
            if sm.can_transition(SessionState.POLICY_LOOKUP):
                sm.transition(SessionState.POLICY_LOOKUP)
                await self._session_manager.transition(session_id, SessionState.POLICY_LOOKUP)

            # ── 2. Build access plan (deterministic, fast) ───────────
            plan = await self._policy.build_access_plan(
                session_id=session_id,
                correlation_id=correlation_id,
                role=session.role,
                business_unit=session.business_unit,
                team=session.team,
            )

            if plan.is_empty:
                return {
                    "status": "no_entitlements",
                    "message": "No entitlement rules found for this role/BU/team. Manager notified.",
                }

            if session.dry_run:
                return await self._run_dry_run(session_id, correlation_id, plan)

            # ── 3. Run the CrewAI pipeline ───────────────────────────
            loop = asyncio.get_running_loop()
            pipeline_state: dict[str, Any] = {
                "plan": plan,
                "provisioned": [],
                "failed": [],
                "violations": [],
            }

            crew = self._build_crew(
                session=session,
                session_id=session_id,
                correlation_id=correlation_id,
                manager_email=manager_email,
                sm=sm,
                pipeline_state=pipeline_state,
                loop=loop,
            )

            # Execute in a thread so the event loop stays responsive.
            # Tools call back to the main loop via run_coroutine_threadsafe.
            await asyncio.to_thread(crew.kickoff)

            # ── 4. Build response from pipeline state ────────────────
            provisioned = pipeline_state.get("provisioned", [])
            failed = pipeline_state.get("failed", [])
            violations = pipeline_state.get("violations", [])
            privileged = pipeline_state.get("privileged_grants", [])

            if failed:
                await self._saga.execute_compensation(session_id, correlation_id)
                return {
                    "status": "failed",
                    "provisioned": provisioned,
                    "failed": failed,
                    "violations": violations,
                    "compensation": "triggered",
                }

            final_state = SessionState.COMPLETED
            await self._session_manager.transition(session_id, final_state)

            return {
                "status": final_state.value,
                "provisioned": provisioned,
                "pending_approvals": len(privileged),
                "failed": failed,
                "violations": violations,
            }

        except Exception as exc:
            try:
                current_session = await self._session_manager.get(session_id)
                if current_session and current_session.status != SessionState.FAILED.value:
                    fail_sm = SessionStateMachine(SessionState(current_session.status))
                    if fail_sm.can_transition(SessionState.FAILED):
                        await self._session_manager.transition(
                            session_id, SessionState.FAILED, actor="crew"
                        )
            except Exception:
                logger.warning("Failed to transition session %s to FAILED", session_id, exc_info=True)
            try:
                await self._saga.execute_compensation(session_id, correlation_id)
            except Exception:
                logger.warning("Saga compensation failed for session %s", session_id, exc_info=True)
            raise

    # ── Private: build the CrewAI crew ───────────────────────────────

    def _build_crew(
        self,
        *,
        session: Any,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        manager_email: str,
        sm: SessionStateMachine,
        pipeline_state: dict[str, Any],
        loop: asyncio.AbstractEventLoop,
    ) -> Crew:
        """Construct a CrewAI ``Crew`` wired to the real business logic."""

        # ── Tools ────────────────────────────────────────────────────
        review_tool = make_review_compliance_tool(
            self._compliance, session_id, correlation_id, pipeline_state, loop,
        )
        checklist_tool = make_generate_checklist_tool(
            self._checklist_gen, session_id,
            session.role, session.business_unit, session.team, loop,
        )
        provision_tool = make_provision_standard_grants_tool(
            self._provisioning, self._notification,
            session_id, correlation_id,
            session.email, session.employee_id,
            pipeline_state, self._event_bus, loop,
        )
        vm_setup_tool = make_setup_provisioned_vms_tool(
            self._provisioning, self._notification,
            session_id, correlation_id,
            session.email, pipeline_state, self._event_bus, loop,
        )
        approval_tool = make_submit_privileged_approvals_tool(
            self._approvals, self._notification,
            session_id, correlation_id, manager_email, session,
            pipeline_state, loop,
        )
        verify_tool = make_verify_checklist_tool(
            self._checklist_ver, session_id, pipeline_state, loop,
        )
        transition_tool = make_transition_state_tool(
            self._session_manager, session_id, sm, loop,
        )

        # ── Agents ───────────────────────────────────────────────────
        compliance_agent = self._compliance.build_crewai_agent(
            tools=[review_tool, checklist_tool],
        )
        provisioning_agent = self._provisioning.build_crewai_agent(
            tools=[provision_tool, vm_setup_tool, approval_tool, transition_tool],
        )
        orchestrator_agent = self._orchestrator.build_crewai_agent(
            tools=[verify_tool, transition_tool],
        )

        # ── Task descriptions ────────────────────────────────────────
        plan_grants = pipeline_state["plan"].all_grants
        grant_summary = "\n".join(
            f"  - {g.resource_type}: {g.resource_id} ({g.access_level})"
            + (" [REQUIRES APPROVAL]" if g.approval_required else "")
            for g in plan_grants
        )

        task_compliance = Task(
            description=(
                f"Review the following access plan for compliance and generate "
                f"the onboarding checklist.\n\n"
                f"Session: {session_id}\n"
                f"Employee: {session.email} | Role: {session.role} "
                f"| BU: {session.business_unit}\n\n"
                f"Proposed grants:\n{grant_summary}\n\n"
                "Steps:\n"
                "1. Use the review_compliance tool to validate every grant "
                "against the entitlement matrix.\n"
                "2. Use the generate_checklist tool to create the onboarding "
                "checklist.\n"
                "3. Report the approved grants, which ones need manager "
                "approval, and any violations."
            ),
            expected_output=(
                "A summary of compliance review results including approved "
                "grants (standard and privileged), any policy violations, and "
                "confirmation that the checklist was generated."
            ),
            agent=compliance_agent,
        )

        task_provision = Task(
            description=(
                "Based on the compliance review, provision access for the new "
                "hire.\n\n"
                "Steps:\n"
                "1. If there are privileged grants requiring approval, use "
                "submit_privileged_approvals and call "
                "transition_session_state with state='approval_pending'.\n"
                "2. Call transition_session_state with "
                "state='provisioning'.\n"
                "3. Use provision_standard_grants to provision all standard "
                "(non-privileged) grants.\n"
                "4. Use setup_provisioned_vms to set up the development "
                "environment on any newly provisioned Nexus VMs.  Steps 1-7 "
                "(system packages, certs, Git, Docker, Python, Java, Maven) "
                "run sequentially; steps 8-11 (Go, Node.js, kubectl, Kafka "
                "binary downloads) execute in parallel via asyncio.gather; "
                "remaining steps run sequentially.\n"
                "5. Report all provisioned resources, VM setup results, and "
                "any failures."
            ),
            expected_output=(
                "A report of provisioning results: which resources were "
                "provisioned, which VMs were set up (with steps completed/"
                "failed), which failed, and how many approval requests "
                "were submitted."
            ),
            agent=provisioning_agent,
            context=[task_compliance],
        )

        task_verify = Task(
            description=(
                "Verify the onboarding results and summarise.\n\n"
                "Steps:\n"
                "1. Call transition_session_state with state='verification'.\n"
                "2. Use verify_checklist to run automated verification.\n"
                "3. Provide a final summary of the onboarding status."
            ),
            expected_output=(
                "Verification results confirming provisioned resources are "
                "accessible and a final onboarding status summary."
            ),
            agent=orchestrator_agent,
            context=[task_provision],
        )

        # ── Crew ─────────────────────────────────────────────────────
        return Crew(
            agents=[compliance_agent, provisioning_agent, orchestrator_agent],
            tasks=[task_compliance, task_provision, task_verify],
            process=Process.sequential,
            verbose=True,
        )

    # ── Private: dry-run (unchanged) ─────────────────────────────────

    async def _run_dry_run(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        plan: Any,
    ) -> dict[str, Any]:
        result = await self._dryrun.simulate_plan(session_id, correlation_id, plan)
        current_session = await self._session_manager.get(session_id)
        dry_sm = SessionStateMachine(SessionState(current_session.status))
        if dry_sm.can_transition(SessionState.DRY_RUN_REVIEW):
            await self._session_manager.transition(session_id, SessionState.DRY_RUN_REVIEW)
        return result
