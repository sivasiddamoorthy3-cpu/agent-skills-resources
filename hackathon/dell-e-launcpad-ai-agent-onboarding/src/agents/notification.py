from __future__ import annotations

import logging
import uuid
from typing import Any

from crewai import Agent

logger = logging.getLogger(__name__)

from src.db.models import AuditLog
from src.db.repository import AuditRepository
from src.llm.config import get_llm_config, load_prompt
from src.tools.teams_tool import TeamsTool


class NotificationAgent:
    def __init__(self, teams: TeamsTool, audit_repo: AuditRepository):
        self._teams = teams
        self._audit = audit_repo
        self._config = get_llm_config()

    def build_crewai_agent(self, tools: list | None = None) -> Agent:
        return Agent(
            role="Notification Agent",
            goal=(
                "Send timely, accurate notifications to new hires, managers, and IT ops. "
                "Deliver approval requests, provisioning status updates, escalation alerts, "
                "and end-of-onboarding summaries."
            ),
            backstory=(
                "You are the LaunchPad Notification Agent. You keep everyone informed. "
                "You craft clear, professional messages and ensure they reach the right people "
                "at the right time via Teams DM and email."
            ),
            verbose=True,
            allow_delegation=False,
            tools=tools or [],
            llm=f"openai/{self._config.openai_model_fallback}",
        )

    async def notify_provisioning_step(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        employee_email: str,
        resource_id: str,
        status: str,
        details: dict[str, Any],
    ) -> None:
        emoji = "✅" if status == "completed" else "❌"
        message = (
            f"{emoji} **Onboarding Update**\n\n"
            f"Resource: `{resource_id}`\n"
            f"Status: {status.upper()}\n"
        )
        if details.get("result"):
            result = details["result"]
            if result.get("ip_address"):
                message += f"VM IP: `{result['ip_address']}`\n"
            if result.get("repo"):
                message += f"Repo: `{result['repo']}`\n"
        if status == "failed":
            message += "\nIT ops has been notified. We'll follow up shortly."

        try:
            await self._teams.send_dm(employee_email, message)
            await self._log(session_id, correlation_id, "provisioning_notification_sent",
                            employee_email, "success")
        except Exception as exc:
            logger.warning("Teams DM delivery failed (non-fatal): %s", exc)
            await self._log(session_id, correlation_id, "provisioning_notification_failed",
                            employee_email, "failed")

    async def send_approval_request(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        approver_email: str,
        new_hire_name: str,
        new_hire_email: str,
        resource_id: str,
        resource_type: str,
        access_level: str,
        justification: str,
        approval_request_id: uuid.UUID,
    ) -> None:
        try:
            from src.llm.config import get_llm_client
            client = get_llm_client()
            system_prompt = load_prompt("approval_request")
            context = (
                f"New Hire: {new_hire_name} ({new_hire_email})\n"
                f"Resource: {resource_type}:{resource_id} ({access_level})\n"
                f"Justification: {justification}\n"
                f"Session ID: {session_id}\n"
                f"Approval Request ID: {approval_request_id}\n"
            )
            response = await client.chat.completions.create(
                model=self._config.openai_model_fallback,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": context},
                ],
                temperature=0.2,
                max_tokens=512,
            )
            message = response.choices[0].message.content
            await self._teams.send_dm(approver_email, message)
            await self._log(session_id, correlation_id, "approval_request_sent",
                            approver_email, "success")
        except Exception as exc:
            logger.warning("Approval request notification failed (non-fatal): %s", exc)
            await self._log(session_id, correlation_id, "approval_request_notification_failed",
                            approver_email, "failed")

    async def send_onboarding_summary(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        manager_email: str,
        employee_name: str,
        provisioned: list[str],
        checklist_pct: int,
        time_to_ready_minutes: int,
        failed_items: list[str],
    ) -> None:
        status = "COMPLETED" if not failed_items else "PARTIALLY COMPLETED"
        emoji = "🎉" if not failed_items else "⚠️"
        message = (
            f"{emoji} **Onboarding {status}: {employee_name}**\n\n"
            f"⏱ Time to ready: {time_to_ready_minutes} minutes\n"
            f"✅ Checklist: {checklist_pct}% complete\n\n"
            f"**Provisioned:**\n" + "\n".join(f"- {r}" for r in provisioned)
        )
        if failed_items:
            message += "\n\n**Requires manual follow-up:**\n" + "\n".join(f"- {r}" for r in failed_items)

        try:
            await self._teams.send_dm(manager_email, message)
            await self._log(session_id, correlation_id, "onboarding_summary_sent",
                            manager_email, "success")
        except Exception as exc:
            logger.warning("Onboarding summary Teams DM failed (non-fatal): %s", exc)
            await self._log(session_id, correlation_id, "onboarding_summary_notification_failed",
                            manager_email, "failed")

    async def send_escalation_alert(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        escalation_email: str,
        level: int,
        resource_id: str,
        hours_pending: float,
    ) -> None:
        message = (
            f"⚠️ **Approval Escalation — Level {level}**\n\n"
            f"Resource `{resource_id}` has been pending approval for "
            f"{hours_pending:.1f} hours.\n"
            f"Session: `{session_id}`\n\n"
            "Please review and approve/reject immediately."
        )
        try:
            await self._teams.send_dm(escalation_email, message)
            await self._log(session_id, correlation_id, f"escalation_level_{level}_sent",
                            escalation_email, "success")
        except Exception as exc:
            logger.warning("Escalation Teams DM failed (non-fatal): %s", exc)
            await self._log(session_id, correlation_id, f"escalation_level_{level}_notification_failed",
                            escalation_email, "failed")

    async def _log(
        self,
        session_id: uuid.UUID,
        correlation_id: uuid.UUID,
        action: str,
        target: str,
        status: str,
    ) -> None:
        await self._audit.log(AuditLog(
            session_id=session_id,
            action=action,
            actor="notification-agent",
            actor_type="agent",
            target_resource=target,
            target_system="teams",
            status=status,
            correlation_id=correlation_id,
        ))
