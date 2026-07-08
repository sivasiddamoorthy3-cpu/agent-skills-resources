from __future__ import annotations

import logging
import os
import uuid
from typing import Any, Optional

from crewai import Agent

from src.db.models import AuditLog
from src.db.repository import AuditRepository, TaskRepository
from src.llm.config import get_llm_config
from src.policy.engine import AccessGrant
from src.saga.idempotency import IdempotencyManager
from src.tools.github_tool import GitHubTool
from src.tools.iam_tool import IAMTool
from src.tools.nexus_tool import NexusTool
from src.tools.teams_tool import TeamsTool

logger = logging.getLogger(__name__)


class ProvisioningAgent:
    def __init__(
        self,
        iam: IAMTool,
        github: GitHubTool,
        nexus: NexusTool,
        teams: TeamsTool,
        task_repo: TaskRepository,
        audit_repo: AuditRepository,
        idempotency: IdempotencyManager,
    ):
        self._iam = iam
        self._github = github
        self._nexus = nexus
        self._teams = teams
        self._tasks = task_repo
        self._audit = audit_repo
        self._idempotency = idempotency
        self._config = get_llm_config()

    def build_crewai_agent(self, tools: list | None = None) -> Agent:
        return Agent(
            role="Access Provisioning Agent",
            goal=(
                "Execute provisioning tasks for IAM groups, GitHub repos, "
                "Nexus VMs, and Teams channels. Report status back to the Orchestrator. "
                "Never execute a grant without Compliance Agent approval."
            ),
            backstory=(
                "You are the LaunchPad Access Provisioning Agent. You are the executor. "
                "You call the right APIs to provision access, handle retries, "
                "and store compensation actions for every step you complete."
            ),
            verbose=True,
            allow_delegation=False,
            tools=tools or [],
            llm=f"openai/{self._config.openai_model_primary}",
        )

    async def provision_grant(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        grant: AccessGrant,
        employee_email: str,
        employee_id: str,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        if dry_run:
            return {"status": "simulated", "resource_id": grant.resource_id}

        task, already_done = await self._idempotency.check_or_create(
            session_id=session_id,
            task_type=grant.resource_type,
            target_system=self._system_for(grant.resource_type),
            target_resource=grant.resource_id,
            is_critical=True,
        )

        if already_done:
            return {"status": "already_completed", "resource_id": grant.resource_id, "task_id": str(task.id)}

        await self._tasks.update_status(task.id, "in_progress")

        try:
            result = await self._execute_grant(grant, employee_email, employee_id)

            compensation = self._build_compensation(grant, employee_email, employee_id, result)
            await self._tasks.update_compensation_action(task.id, compensation)
            await self._tasks.update_status(task.id, "completed", result=result)

            await self._audit.log(AuditLog(
                session_id=session_id,
                action=f"{grant.resource_type}_provisioned",
                actor="provisioning-agent",
                actor_type="agent",
                target_resource=grant.resource_id,
                target_system=self._system_for(grant.resource_type),
                status="success",
                details={"result": result, "access_level": grant.access_level},
                correlation_id=correlation_id,
            ))
            return {"status": "completed", "resource_id": grant.resource_id, "result": result}

        except Exception as exc:
            await self._tasks.update_status(task.id, "failed", error_message=str(exc))
            await self._audit.log(AuditLog(
                session_id=session_id,
                action=f"{grant.resource_type}_provisioning_failed",
                actor="provisioning-agent",
                actor_type="agent",
                target_resource=grant.resource_id,
                target_system=self._system_for(grant.resource_type),
                status="failed",
                details={"error": str(exc)},
                correlation_id=correlation_id,
            ))
            raise

    async def _execute_grant(
        self, grant: AccessGrant, employee_email: str, employee_id: str
    ) -> dict[str, Any]:
        username = employee_email.split("@")[0] if "@" in employee_email else employee_email
        if grant.resource_type == "iam_group":
            return await self._iam.add_user_to_group(employee_id, grant.resource_id)
        if grant.resource_type == "github_repo":
            return await self._github.grant_repo_access(
                username, grant.resource_id, grant.access_level
            )
        if grant.resource_type == "nexus_vm":
            # Extract additional details from justification if available
            justification_parts = grant.justification.split("|") if "|" in grant.justification else []
            reservation_name = justification_parts[1] if len(justification_parts) > 1 else None
            machine_name = justification_parts[2] if len(justification_parts) > 2 else None
            group_name = justification_parts[3] if len(justification_parts) > 3 else None
            location = justification_parts[4] if len(justification_parts) > 4 else None
            description = justification_parts[5] if len(justification_parts) > 5 else None
            
            return await self._nexus.provision_ubuntu_vm(
                owner_email=employee_email,
                reservation_name=reservation_name,
                machine_name=machine_name or f"lp-{username}",
                group_name=group_name,
                location=location,
                description=description,
            )
        if grant.resource_type == "teams_channel":
            return await self._teams.add_to_channel(
                employee_email, grant.resource_id, grant.resource_id
            )
        if grant.resource_type == "ssh_key":
            return await self._github.generate_and_add_ssh_key(
                username, f"launchpad-{employee_id}"
            )
        raise ValueError(f"Unknown resource_type: {grant.resource_type!r}")

    def _build_compensation(
        self,
        grant: AccessGrant,
        employee_email: str,
        employee_id: str,
        result: dict[str, Any],
    ) -> dict[str, Any]:
        username = employee_email.split("@")[0] if "@" in employee_email else employee_email
        if grant.resource_type == "iam_group":
            return {"action": "remove_iam_group", "user_id": employee_id, "group_id": grant.resource_id}
        if grant.resource_type == "github_repo":
            return {"action": "revoke_github_access", "username": username, "repo": grant.resource_id}
        if grant.resource_type == "nexus_vm":
            return {"action": "destroy_nexus_vm", "reservation_id": result.get("reservation_id"), "vm_id": result.get("vm_id")}
        if grant.resource_type == "teams_channel":
            return {
                "action": "remove_teams_channel",
                "user_email": employee_email,
                "team_id": grant.resource_id,
                "channel_id": grant.resource_id,
                "membership_id": result.get("membership_id", ""),
            }
        if grant.resource_type == "ssh_key":
            return {"action": "revoke_ssh_key", "username": username, "key_id": result.get("key_id")}
        return {}

    @staticmethod
    def _system_for(resource_type: str) -> str:
        return {
            "iam_group": "iam",
            "github_repo": "github",
            "nexus_vm": "nexus",
            "teams_channel": "teams",
            "ssh_key": "github",
        }.get(resource_type, "unknown")

    # ── VM environment setup ────────────────────────────────────────── #

    async def setup_provisioned_vm(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        provision_result: dict[str, Any],
        employee_email: str,
    ) -> dict[str, Any]:
        """Run VMSetup on a newly provisioned VM.

        Waits for the VM to become SSH-reachable, then installs the
        full development environment (Python, Java, Docker, Go, Node.js,
        etc.) using the same ``VMSetup`` that ``run.sh`` /
        ``test_nexus_integration.py`` drive manually.  Steps 1-7
        (system packages, certs, Git, Docker, Python, Java, Maven) run
        sequentially; steps 8-11 (Go, Node.js, kubectl, Kafka binary
        downloads) execute concurrently via ``asyncio.gather``; remaining
        steps run sequentially.

        Returns a dict with ``setup_ok``, ``steps_completed``,
        ``steps_failed``, etc.  If NEXUS_VM_DEFAULT_PASSWORD is blank,
        the setup step is skipped gracefully.
        """
        from src.tools.vm_setup import VMSetup

        reservation_id = provision_result.get("reservation_id", "")
        ip_address = provision_result.get("ip_address", "")
        ssh_user = provision_result.get("ssh_user", "ubuntu")
        image = provision_result.get("image", "")
        ssh_password = self._nexus._config.nexus_vm_default_password

        if not ssh_password:
            logger.info(
                "NEXUS_VM_DEFAULT_PASSWORD not set — skipping VM setup for %s",
                reservation_id,
            )
            return {"setup_ok": False, "skipped": True, "reason": "no_ssh_password"}

        if not ip_address:
            logger.warning("No IP address for VM %s — skipping setup", reservation_id)
            return {"setup_ok": False, "skipped": True, "reason": "no_ip_address"}

        # Phase 1: wait for VM readiness (Nexus API + SSH probe)
        logger.info("Waiting for VM %s to become ready at %s …", reservation_id, ip_address)
        readiness = await self._nexus.wait_for_vm_ready(
            reservation_id=reservation_id,
            ip_address=ip_address,
            ssh_user=ssh_user,
            ssh_password=ssh_password,
            poll_interval=30,
            max_wait=600,
        )
        if not readiness.get("ready"):
            error = readiness.get("error", "VM not ready")
            logger.warning("VM %s not ready: %s", reservation_id, error)
            await self._audit.log(AuditLog(
                session_id=session_id,
                action="vm_setup_skipped",
                actor="provisioning-agent",
                actor_type="agent",
                target_resource=reservation_id,
                target_system="nexus",
                status="warning",
                details={"error": error, "ip_address": ip_address},
                correlation_id=correlation_id,
            ))
            return {"setup_ok": False, "skipped": False, "error": error}

        # Use the possibly-updated IP from readiness polling
        ip_address = readiness.get("ip_address", ip_address)

        # Phase 2: auto-detect OS from image name
        image_lower = image.lower()
        if "opensuse" in image_lower or "suse" in image_lower or "sles" in image_lower:
            os_type = "opensuse"
        else:
            os_type = "ubuntu"

        # Phase 3: run full VM setup via SSH
        logger.info("Starting VM environment setup on %s@%s (OS: %s)", ssh_user, ip_address, os_type)
        await self._audit.log(AuditLog(
            session_id=session_id,
            action="vm_setup_started",
            actor="provisioning-agent",
            actor_type="agent",
            target_resource=reservation_id,
            target_system="nexus",
            status="in_progress",
            details={
                "ip_address": ip_address,
                "ssh_user": ssh_user,
                "os_type": os_type,
                "employee_email": employee_email,
            },
            correlation_id=correlation_id,
        ))

        import tempfile
        checkpoint_dir = tempfile.mkdtemp(prefix="lp_vm_setup_")

        # Pull optional git and Docker credentials from env
        git_username = os.environ.get("GITHUB_TOKEN", "").split(":")[0] if ":" in os.environ.get("GITHUB_TOKEN", "") else ""
        git_token = os.environ.get("GITHUB_TOKEN", "")

        setup = VMSetup(
            host=ip_address,
            username=ssh_user,
            password=ssh_password,
            os_type=os_type,
            git_username=git_username,
            git_token=git_token,
            git_email=employee_email,
            checkpoint_dir=checkpoint_dir,
        )

        try:
            result = await setup.run_full_setup(resume=True)
        except Exception as exc:
            logger.error("VM setup failed for %s: %s", reservation_id, exc, exc_info=True)
            await self._audit.log(AuditLog(
                session_id=session_id,
                action="vm_setup_failed",
                actor="provisioning-agent",
                actor_type="agent",
                target_resource=reservation_id,
                target_system="nexus",
                status="failed",
                details={"error": str(exc), "ip_address": ip_address},
                correlation_id=correlation_id,
            ))
            return {
                "setup_ok": False,
                "skipped": False,
                "error": str(exc),
                "ip_address": ip_address,
            }

        setup_status = "success" if result.success else "partial"
        await self._audit.log(AuditLog(
            session_id=session_id,
            action="vm_setup_completed",
            actor="provisioning-agent",
            actor_type="agent",
            target_resource=reservation_id,
            target_system="nexus",
            status=setup_status,
            details={
                "ip_address": ip_address,
                "steps_completed": result.steps_completed,
                "steps_failed": result.steps_failed,
                "steps_skipped": result.steps_skipped,
            },
            correlation_id=correlation_id,
        ))
        return {
            "setup_ok": result.success,
            "skipped": False,
            "ip_address": ip_address,
            "steps_completed": result.steps_completed,
            "steps_failed": result.steps_failed,
            "steps_skipped": result.steps_skipped,
        }
