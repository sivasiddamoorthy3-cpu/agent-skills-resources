"""
CrewAI tool wrappers for LaunchPad onboarding pipeline.

Each tool bridges CrewAI's synchronous ``_run()`` interface to our async
business logic.  When the Crew executes in a background thread (via
``asyncio.to_thread``), tools schedule coroutines on the main event loop
with ``asyncio.run_coroutine_threadsafe()`` so that database connections
and HTTP clients remain on the correct loop.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from typing import Any, Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from src.session.state_machine import SessionState

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_TOOL_TIMEOUT = 300  # seconds


def _sync(coro: Any, loop: asyncio.AbstractEventLoop) -> Any:
    """Schedule *coro* on *loop* from a worker thread and block for the result."""
    future = asyncio.run_coroutine_threadsafe(coro, loop)
    return future.result(timeout=_TOOL_TIMEOUT)


# ---------------------------------------------------------------------------
# Input Schemas
# ---------------------------------------------------------------------------

class EmptyInput(BaseModel):
    """No arguments required — the tool uses pre-configured session context."""
    pass


class TransitionStateInput(BaseModel):
    """Input for session state transitions."""
    state: str = Field(
        description="Target session state. One of: approval_pending, provisioning, verification"
    )


# ---------------------------------------------------------------------------
# Tool Factories
# ---------------------------------------------------------------------------

def make_review_compliance_tool(
    compliance_agent: Any,
    session_id: uuid.UUID,
    correlation_id: uuid.UUID,
    pipeline_state: dict[str, Any],
    loop: asyncio.AbstractEventLoop,
) -> BaseTool:
    """Validate every proposed grant against the entitlement matrix."""

    class ReviewComplianceTool(BaseTool):
        name: str = "review_compliance"
        description: str = (
            "Validate every grant in the access plan against the entitlement "
            "matrix.  Returns approved grants (split into standard and "
            "privileged) and any policy violations."
        )
        args_schema: Type[BaseModel] = EmptyInput

        def _run(self, **_: Any) -> str:
            plan = pipeline_state["plan"]
            approved, violations = _sync(
                compliance_agent.review_access_plan(session_id, correlation_id, plan),
                loop,
            )
            standard = [g for g in approved if not g.approval_required]
            privileged = [g for g in approved if g.approval_required]
            pipeline_state.update({
                "approved_grants": approved,
                "standard_grants": standard,
                "privileged_grants": privileged,
                "violations": violations,
            })
            return json.dumps({
                "approved": len(approved),
                "standard": len(standard),
                "privileged": len(privileged),
                "violations": violations,
                "standard_grants": [
                    {"type": g.resource_type, "id": g.resource_id, "level": g.access_level}
                    for g in standard
                ],
                "privileged_grants": [
                    {"type": g.resource_type, "id": g.resource_id, "level": g.access_level}
                    for g in privileged
                ],
            })

    return ReviewComplianceTool()


def make_generate_checklist_tool(
    checklist_gen: Any,
    session_id: uuid.UUID,
    role: str,
    business_unit: str,
    team: str | None,
    loop: asyncio.AbstractEventLoop,
) -> BaseTool:
    """Generate the onboarding checklist for the new hire."""

    class GenerateChecklistTool(BaseTool):
        name: str = "generate_checklist"
        description: str = (
            "Generate the onboarding checklist for the new hire based on their "
            "role, business unit, and team."
        )
        args_schema: Type[BaseModel] = EmptyInput

        def _run(self, **_: Any) -> str:
            _sync(checklist_gen.generate(session_id, role, business_unit, team), loop)
            return json.dumps({"status": "checklist_generated"})

    return GenerateChecklistTool()


def make_provision_standard_grants_tool(
    provisioning_agent: Any,
    notification_agent: Any,
    session_id: uuid.UUID,
    correlation_id: uuid.UUID,
    employee_email: str,
    employee_id: str,
    pipeline_state: dict[str, Any],
    event_bus: Any,
    loop: asyncio.AbstractEventLoop,
) -> BaseTool:
    """Provision all standard (non-privileged) approved grants."""

    class ProvisionStandardGrantsTool(BaseTool):
        name: str = "provision_standard_grants"
        description: str = (
            "Provision all standard (non-privileged) approved grants for the "
            "new hire.  Handles each grant individually: calls the provisioning "
            "API, sends a notification on success or failure, and emits task "
            "events.  Returns a JSON report of results."
        )
        args_schema: Type[BaseModel] = EmptyInput

        def _run(self, **_: Any) -> str:
            standard = pipeline_state.get("standard_grants", [])
            provisioned: list[str] = []
            failed: list[dict[str, Any]] = []
            vm_provision_results: list[dict[str, Any]] = []

            for grant in standard:
                start = time.monotonic()
                try:
                    result = _sync(
                        provisioning_agent.provision_grant(
                            session_id, correlation_id, grant,
                            employee_email, employee_id,
                        ),
                        loop,
                    )
                    provisioned.append(grant.resource_id)

                    # Track nexus_vm results so setup_provisioned_vms can use them
                    if grant.resource_type == "nexus_vm":
                        inner = result.get("result", {})
                        if isinstance(inner, dict) and inner.get("reservation_id"):
                            vm_provision_results.append(inner)

                    _sync(
                        notification_agent.notify_provisioning_step(
                            session_id, correlation_id, employee_email,
                            grant.resource_id, "completed", result,
                        ),
                        loop,
                    )
                    _emit_task(
                        event_bus, session_id, correlation_id, grant,
                        "completed", loop,
                        duration_ms=int((time.monotonic() - start) * 1000),
                    )
                except Exception as exc:
                    failed.append({"resource_id": grant.resource_id, "error": str(exc)})
                    _sync(
                        notification_agent.notify_provisioning_step(
                            session_id, correlation_id, employee_email,
                            grant.resource_id, "failed", {"error": str(exc)},
                        ),
                        loop,
                    )
                    _emit_task(
                        event_bus, session_id, correlation_id, grant,
                        "failed", loop, error=str(exc),
                    )

            pipeline_state["provisioned"] = provisioned
            pipeline_state["failed"] = failed
            pipeline_state["vm_provision_results"] = vm_provision_results
            return json.dumps({"provisioned": provisioned, "failed": failed, "vms": len(vm_provision_results)})

    return ProvisionStandardGrantsTool()


def make_submit_privileged_approvals_tool(
    approval_manager: Any,
    notification_agent: Any,
    session_id: uuid.UUID,
    correlation_id: uuid.UUID,
    manager_email: str,
    session: Any,
    pipeline_state: dict[str, Any],
    loop: asyncio.AbstractEventLoop,
) -> BaseTool:
    """Submit manager approval requests for all privileged grants."""

    class SubmitPrivilegedApprovalsTool(BaseTool):
        name: str = "submit_privileged_approvals"
        description: str = (
            "Submit manager-approval requests for every privileged grant.  "
            "Sends a Teams DM to the manager for each grant that requires "
            "explicit approval before provisioning."
        )
        args_schema: Type[BaseModel] = EmptyInput

        def _run(self, **_: Any) -> str:
            privileged = pipeline_state.get("privileged_grants", [])
            if not privileged:
                return json.dumps({"submitted": 0})

            new_hire_name = (
                session.email.split("@")[0] if "@" in session.email else session.email
            )
            for grant in privileged:
                approval_req = _sync(
                    approval_manager.create_request(
                        session_id, correlation_id, grant, manager_email,
                    ),
                    loop,
                )
                _sync(
                    notification_agent.send_approval_request(
                        session_id=session_id,
                        correlation_id=correlation_id,
                        approver_email=manager_email,
                        new_hire_name=new_hire_name,
                        new_hire_email=session.email,
                        resource_id=grant.resource_id,
                        resource_type=grant.resource_type,
                        access_level=grant.access_level,
                        justification=grant.justification,
                        approval_request_id=approval_req.id,
                    ),
                    loop,
                )
            return json.dumps({"submitted": len(privileged)})

    return SubmitPrivilegedApprovalsTool()


def make_verify_checklist_tool(
    checklist_ver: Any,
    session_id: uuid.UUID,
    pipeline_state: dict[str, Any],
    loop: asyncio.AbstractEventLoop,
) -> BaseTool:
    """Run automated verification for all checklist items."""

    class VerifyChecklistTool(BaseTool):
        name: str = "verify_checklist"
        description: str = (
            "Run automated verification for all onboarding checklist items "
            "(IAM, GitHub, Teams).  Returns verification results."
        )
        args_schema: Type[BaseModel] = EmptyInput

        def _run(self, **_: Any) -> str:
            standard = pipeline_state.get("standard_grants", [])
            context = {
                "iam_provisioned": any(g.resource_type == "iam_group" for g in standard),
                "github_provisioned": any(g.resource_type == "github_repo" for g in standard),
                "teams_provisioned": any(g.resource_type == "teams_channel" for g in standard),
            }
            _sync(checklist_ver.verify_all_auto(session_id, context), loop)
            return json.dumps({"status": "verified", "context": context})

    return VerifyChecklistTool()


def make_transition_state_tool(
    session_manager: Any,
    session_id: uuid.UUID,
    state_machine: Any,
    loop: asyncio.AbstractEventLoop,
) -> BaseTool:
    """Transition the onboarding session to a new state."""

    _state_map: dict[str, SessionState] = {
        "approval_pending": SessionState.APPROVAL_PENDING,
        "provisioning": SessionState.PROVISIONING,
        "verification": SessionState.VERIFICATION,
    }

    class TransitionStateTool(BaseTool):
        name: str = "transition_session_state"
        description: str = (
            "Transition the onboarding session to a new state.  "
            "Valid states: approval_pending, provisioning, verification."
        )
        args_schema: Type[BaseModel] = TransitionStateInput

        def _run(self, state: str = "", **_: Any) -> str:
            target = _state_map.get(state)
            if not target:
                return json.dumps({"error": f"Unknown state: {state!r}"})
            try:
                state_machine.transition(target)
                _sync(session_manager.transition(session_id, target), loop)
                return json.dumps({"transitioned_to": state})
            except Exception as exc:
                return json.dumps({"error": str(exc)})

    return TransitionStateTool()


def make_setup_provisioned_vms_tool(
    provisioning_agent: Any,
    notification_agent: Any,
    session_id: uuid.UUID,
    correlation_id: uuid.UUID,
    employee_email: str,
    pipeline_state: dict[str, Any],
    event_bus: Any,
    loop: asyncio.AbstractEventLoop,
) -> BaseTool:
    """Run VMSetup on all newly provisioned Nexus VMs."""

    class SetupProvisionedVMsTool(BaseTool):
        name: str = "setup_provisioned_vms"
        description: str = (
            "Set up the development environment on all newly provisioned "
            "Nexus VMs.  Waits for each VM to become SSH-reachable, then "
            "installs Python, Java, Docker, Go, Node.js, kubectl, and "
            "other tools via SSH.  Binary downloads (Go, Node.js, kubectl, "
            "Kafka) run in parallel via asyncio.gather while system "
            "packages are installed sequentially.  This is the automated "
            "equivalent of running run.sh / test_nexus_integration.py "
            "manually.  Call this AFTER provision_standard_grants has "
            "completed.  Returns a JSON report of setup results per VM."
        )
        args_schema: Type[BaseModel] = EmptyInput

        def _run(self, **_: Any) -> str:
            # Collect provision results for nexus_vm grants
            vm_results: list[dict[str, Any]] = pipeline_state.get("vm_provision_results", [])
            if not vm_results:
                return json.dumps({"status": "no_vms", "message": "No VMs were provisioned"})

            setup_reports: list[dict[str, Any]] = []
            for vm in vm_results:
                reservation_id = vm.get("reservation_id", "unknown")
                start = time.monotonic()
                try:
                    report = _sync(
                        provisioning_agent.setup_provisioned_vm(
                            session_id=session_id,
                            correlation_id=correlation_id,
                            provision_result=vm,
                            employee_email=employee_email,
                        ),
                        loop,
                    )
                    report["reservation_id"] = reservation_id
                    setup_reports.append(report)

                    status = "completed" if report.get("setup_ok") else "partial"
                    if report.get("skipped"):
                        status = "skipped"

                    # Notify about VM setup result
                    try:
                        _sync(
                            notification_agent.notify_provisioning_step(
                                session_id, correlation_id, employee_email,
                                f"vm_setup:{reservation_id}", status, report,
                            ),
                            loop,
                        )
                    except Exception:
                        logger.warning("Failed to send VM setup notification", exc_info=True)

                    # Emit task event for UI
                    _emit_vm_setup_event(
                        event_bus, session_id, correlation_id,
                        reservation_id, status, loop,
                        duration_ms=int((time.monotonic() - start) * 1000),
                    )

                except Exception as exc:
                    error_report = {
                        "reservation_id": reservation_id,
                        "setup_ok": False,
                        "error": str(exc),
                    }
                    setup_reports.append(error_report)
                    _emit_vm_setup_event(
                        event_bus, session_id, correlation_id,
                        reservation_id, "failed", loop,
                        error=str(exc),
                    )

            pipeline_state["vm_setup_results"] = setup_reports
            return json.dumps({"vm_setups": setup_reports})

    return SetupProvisionedVMsTool()


# ---------------------------------------------------------------------------
# Internal helper: emit task events
# ---------------------------------------------------------------------------

def _emit_task(
    event_bus: Any,
    session_id: uuid.UUID,
    correlation_id: uuid.UUID,
    grant: Any,
    status: str,
    loop: asyncio.AbstractEventLoop,
    duration_ms: int = 0,
    error: str | None = None,
) -> None:
    """Emit a task_completed / task_failed event (fire-and-forget)."""
    if not event_bus:
        return
    try:
        from src.events.models import EventType, OnboardingEvent

        etype = EventType.TASK_COMPLETED if status == "completed" else EventType.TASK_FAILED
        payload: dict[str, Any] = {
            "task_type": getattr(grant, "resource_type", "unknown"),
            "target_system": (
                getattr(grant, "resource_type", "unknown").split("_")[0]
                if hasattr(grant, "resource_type")
                else "unknown"
            ),
            "target_resource": getattr(grant, "resource_id", "unknown"),
            "session_id": str(session_id),
            "correlation_id": str(correlation_id),
        }
        if status == "completed":
            payload["duration_ms"] = duration_ms
        else:
            payload["error"] = error or "Unknown error"
            payload["retry_count"] = 0
            payload["max_retries"] = 3

        event = OnboardingEvent(
            type=etype,
            session_id=session_id,
            correlation_id=correlation_id,
            actor="provisioning_agent",
            payload=payload,
        )
        _sync(event_bus.emit(f"session:{session_id}", event), loop)
    except Exception:
        logger.warning(
            "Failed to emit task event for session %s", session_id, exc_info=True,
        )


def _emit_vm_setup_event(
    event_bus: Any,
    session_id: uuid.UUID,
    correlation_id: uuid.UUID,
    reservation_id: str,
    status: str,
    loop: asyncio.AbstractEventLoop,
    duration_ms: int = 0,
    error: str | None = None,
) -> None:
    """Emit a vm_setup event (fire-and-forget)."""
    if not event_bus:
        return
    try:
        from src.events.models import EventType, OnboardingEvent

        etype = EventType.TASK_COMPLETED if status in ("completed", "skipped") else EventType.TASK_FAILED
        payload: dict[str, Any] = {
            "task_type": "vm_setup",
            "target_system": "nexus",
            "target_resource": reservation_id,
            "session_id": str(session_id),
            "correlation_id": str(correlation_id),
            "vm_setup_status": status,
        }
        if status in ("completed", "skipped"):
            payload["duration_ms"] = duration_ms
        else:
            payload["error"] = error or "Unknown error"

        event = OnboardingEvent(
            type=etype,
            session_id=session_id,
            correlation_id=correlation_id,
            actor="provisioning_agent",
            payload=payload,
        )
        _sync(event_bus.emit(f"session:{session_id}", event), loop)
    except Exception:
        logger.warning(
            "Failed to emit VM setup event for session %s", session_id, exc_info=True,
        )
