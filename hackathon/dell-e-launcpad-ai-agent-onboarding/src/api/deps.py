from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from src.agents.compliance import ComplianceAgent
from src.agents.crew import OnboardingCrew
from src.agents.notification import NotificationAgent
from src.agents.orchestrator import OrchestratorAgent
from src.agents.provisioning import ProvisioningAgent
from src.approval.escalation import EscalationService
from src.approval.manager import ApprovalManager
from src.audit.logger import AuditLogger
from src.checklist.generator import ChecklistGenerator
from src.checklist.verifier import ChecklistVerifier
from src.db.repository import (
    ApprovalRepository,
    AuditRepository,
    ChecklistRepository,
    Database,
    EmailRepository,
    EntitlementRepository,
    NotificationPreferenceRepository,
    SessionRepository,
    TaskRepository,
    ensure_database_exists,
)
from src.dryrun.simulator import DryRunSimulator
from src.policy.engine import PolicyEngine
from src.saga.compensation import SagaCompensator
from src.saga.compensation_actions import CompensationActions
from src.saga.idempotency import IdempotencyManager
from src.session.manager import SessionManager
from src.tools.github_tool import GitHubTool
from src.tools.iam_tool import IAMTool
from src.tools.nexus_tool import NexusTool
from src.tools.teams_tool import TeamsTool

import asyncio
import logging
import os

_db: Database | None = None
_event_bus = None
_email_service = None
_init_lock = asyncio.Lock()

_logger = logging.getLogger(__name__)


async def get_db() -> Database:
    global _db
    if _db is not None:
        return _db
    async with _init_lock:
        if _db is None:
            dsn = os.environ["DATABASE_URL"]
            # Create the database if it does not exist yet
            try:
                await ensure_database_exists(dsn)
            except Exception:
                _logger.warning(
                    "Could not ensure database exists (it may already exist "
                    "or the maintenance DB is unreachable)",
                    exc_info=True,
                )
            db = Database(dsn)
            await db.connect()
            # Apply any pending migrations (idempotent)
            try:
                await db.ensure_schema()
            except Exception:
                _logger.warning(
                    "Could not apply pending migrations (schema may already "
                    "be up-to-date via Docker)",
                    exc_info=True,
                )
            _db = db
    return _db


def get_event_bus():
    """Return the global EventBus singleton.

    During normal operation this is set on app.state by the lifespan handler.
    For dependency injection in non-request contexts we fall back to a module-level
    instance so that services created outside of a request can still emit events.
    """
    global _event_bus
    if _event_bus is None:
        from src.events import EventBus
        _event_bus = EventBus()
    return _event_bus


def set_event_bus(bus) -> None:
    """Set the global EventBus (called from lifespan)."""
    global _event_bus
    _event_bus = bus


async def get_entitlement_repo(db: Annotated[Database, Depends(get_db)]) -> EntitlementRepository:
    return EntitlementRepository(db)


async def get_session_repo(db: Annotated[Database, Depends(get_db)]) -> SessionRepository:
    return SessionRepository(db)


async def get_audit_repo(db: Annotated[Database, Depends(get_db)]) -> AuditRepository:
    return AuditRepository(db)


async def get_approval_repo(db: Annotated[Database, Depends(get_db)]) -> ApprovalRepository:
    return ApprovalRepository(db)


async def get_task_repo(db: Annotated[Database, Depends(get_db)]) -> TaskRepository:
    return TaskRepository(db)


async def get_checklist_repo(db: Annotated[Database, Depends(get_db)]) -> ChecklistRepository:
    return ChecklistRepository(db)


async def get_audit_logger(
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)]
) -> AuditLogger:
    return AuditLogger(audit_repo, event_bus=get_event_bus())


async def get_session_manager(
    session_repo: Annotated[SessionRepository, Depends(get_session_repo)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
) -> SessionManager:
    return SessionManager(session_repo, audit_repo, event_bus=get_event_bus())


async def get_policy_engine(
    entitlement_repo: Annotated[EntitlementRepository, Depends(get_entitlement_repo)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
) -> PolicyEngine:
    return PolicyEngine(entitlement_repo, audit_repo)


async def get_approval_manager(
    approval_repo: Annotated[ApprovalRepository, Depends(get_approval_repo)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
) -> ApprovalManager:
    return ApprovalManager(approval_repo, audit_repo, event_bus=get_event_bus())


async def get_checklist_generator(
    checklist_repo: Annotated[ChecklistRepository, Depends(get_checklist_repo)],
    entitlement_repo: Annotated[EntitlementRepository, Depends(get_entitlement_repo)],
) -> ChecklistGenerator:
    return ChecklistGenerator(checklist_repo, entitlement_repo)


async def get_checklist_verifier(
    checklist_repo: Annotated[ChecklistRepository, Depends(get_checklist_repo)],
) -> ChecklistVerifier:
    return ChecklistVerifier(checklist_repo, event_bus=get_event_bus())


def get_iam_tool() -> IAMTool:
    return IAMTool()


def get_github_tool() -> GitHubTool:
    return GitHubTool()


def get_nexus_tool() -> NexusTool:
    return NexusTool()


def get_teams_tool() -> TeamsTool:
    return TeamsTool()


async def get_idempotency_manager(
    task_repo: Annotated[TaskRepository, Depends(get_task_repo)],
) -> IdempotencyManager:
    return IdempotencyManager(task_repo)


async def get_saga_compensator(
    task_repo: Annotated[TaskRepository, Depends(get_task_repo)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
) -> SagaCompensator:
    actions = CompensationActions(
        iam=get_iam_tool(),
        github=get_github_tool(),
        nexus=get_nexus_tool(),
        teams=get_teams_tool(),
    )
    return SagaCompensator(task_repo, audit_repo, actions)


async def get_dry_run_simulator(
    task_repo: Annotated[TaskRepository, Depends(get_task_repo)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
) -> DryRunSimulator:
    return DryRunSimulator(task_repo, audit_repo)


async def get_provisioning_agent(
    task_repo: Annotated[TaskRepository, Depends(get_task_repo)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
    idempotency: Annotated[IdempotencyManager, Depends(get_idempotency_manager)],
) -> ProvisioningAgent:
    return ProvisioningAgent(
        iam=get_iam_tool(),
        github=get_github_tool(),
        nexus=get_nexus_tool(),
        teams=get_teams_tool(),
        task_repo=task_repo,
        audit_repo=audit_repo,
        idempotency=idempotency,
    )


async def get_compliance_agent(
    policy_engine: Annotated[PolicyEngine, Depends(get_policy_engine)],
    entitlement_repo: Annotated[EntitlementRepository, Depends(get_entitlement_repo)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
) -> ComplianceAgent:
    return ComplianceAgent(policy_engine, entitlement_repo, audit_repo)


async def get_notification_agent(
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
) -> NotificationAgent:
    return NotificationAgent(get_teams_tool(), audit_repo)


async def get_orchestrator_agent(
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
) -> OrchestratorAgent:
    return OrchestratorAgent(session_manager, audit_repo)


async def get_onboarding_crew(
    orchestrator: Annotated[OrchestratorAgent, Depends(get_orchestrator_agent)],
    provisioning: Annotated[ProvisioningAgent, Depends(get_provisioning_agent)],
    compliance: Annotated[ComplianceAgent, Depends(get_compliance_agent)],
    notification: Annotated[NotificationAgent, Depends(get_notification_agent)],
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
    policy_engine: Annotated[PolicyEngine, Depends(get_policy_engine)],
    approval_manager: Annotated[ApprovalManager, Depends(get_approval_manager)],
    checklist_gen: Annotated[ChecklistGenerator, Depends(get_checklist_generator)],
    checklist_ver: Annotated[ChecklistVerifier, Depends(get_checklist_verifier)],
    saga: Annotated[SagaCompensator, Depends(get_saga_compensator)],
    dryrun: Annotated[DryRunSimulator, Depends(get_dry_run_simulator)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
) -> OnboardingCrew:
    return OnboardingCrew(
        orchestrator=orchestrator,
        provisioning=provisioning,
        compliance=compliance,
        notification=notification,
        session_manager=session_manager,
        policy_engine=policy_engine,
        approval_manager=approval_manager,
        checklist_generator=checklist_gen,
        checklist_verifier=checklist_ver,
        saga_compensator=saga,
        dry_run_simulator=dryrun,
        audit_repo=audit_repo,
        event_bus=get_event_bus(),
    )


# ── Feature 004: Email Notification System Dependencies ──────────


async def get_email_repo(db: Annotated[Database, Depends(get_db)]) -> EmailRepository:
    return EmailRepository(db)


async def get_notification_pref_repo(db: Annotated[Database, Depends(get_db)]) -> NotificationPreferenceRepository:
    return NotificationPreferenceRepository(db)


def get_email_service():
    """Return the global EmailNotificationService singleton.

    Initialized during app lifespan startup.
    """
    global _email_service
    if _email_service is None:
        raise RuntimeError("EmailNotificationService not initialized. Ensure app lifespan has started.")
    return _email_service


def set_email_service(service) -> None:
    """Set the global EmailNotificationService (called from lifespan)."""
    global _email_service
    _email_service = service
