from __future__ import annotations

import uuid
from typing import Optional

from crewai import Agent

from src.db.repository import AuditRepository, SessionRepository
from src.llm.config import get_llm_config, load_prompt
from src.session.manager import SessionManager
from src.session.state_machine import SessionState


class OrchestratorAgent:
    def __init__(
        self,
        session_manager: SessionManager,
        audit_repo: AuditRepository,
    ):
        self._session_manager = session_manager
        self._audit = audit_repo
        self._config = get_llm_config()

    def build_crewai_agent(self, tools: list | None = None) -> Agent:
        return Agent(
            role="Onboarding Orchestrator",
            goal=(
                "Manage the end-to-end onboarding session lifecycle. "
                "Coordinate profiling, policy lookup, provisioning, and verification. "
                "Ensure the new hire reaches COMPLETED status with all resources provisioned."
            ),
            backstory=(
                "You are the LaunchPad Onboarding Orchestrator. You manage the entire "
                "onboarding journey for new employees. You ask the right questions, "
                "coordinate with specialist agents, and ensure nothing falls through the cracks. "
                "You are thorough, friendly, and security-conscious."
            ),
            verbose=True,
            allow_delegation=True,
            tools=tools or [],
            llm=f"openai/{self._config.openai_model_primary}",
        )

    async def run_profiling(
        self,
        session_id: uuid.UUID,
        user_message: str,
        conversation_history: list[dict],
        session_context: Optional[dict] = None,
    ) -> str:
        from src.llm.config import get_llm_client
        client = get_llm_client()
        system_prompt = load_prompt("onboarding_intake")

        # Inject known employee details so the LLM doesn't re-ask them
        if session_context:
            context_parts = [
                f"\n\n## Known Employee Details (already collected during session creation — do NOT ask for these again)",
                f"- Session ID: {session_context.get('session_id', 'N/A')}",
                f"- Employee ID: {session_context.get('employee_id', 'N/A')}",
                f"- Email: {session_context.get('email', 'N/A')}",
                f"- Role: {session_context.get('role', 'N/A')}",
                f"- Business Unit: {session_context.get('business_unit', 'N/A')}",
            ]
            if session_context.get("team"):
                context_parts.append(f"- Team: {session_context['team']}")
            if session_context.get("dry_run"):
                context_parts.append("- Mode: DRY RUN (simulation only)")
            context_parts.append(
                "\nGreet the employee by referencing their role and business unit. "
                "Skip intake questions 1-4 (name, email, role, BU, team) since you already have them. "
                "Start by asking who their direct manager is (question 5), or if they have "
                "any special access needs beyond the standard entitlements for their role."
            )
            system_prompt += "\n".join(context_parts)

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(conversation_history)
        messages.append({"role": "user", "content": user_message})

        response = await client.chat.completions.create(
            model=self._config.openai_model_primary,
            messages=messages,
            temperature=self._config.openai_temperature_conversation,
            max_tokens=1024,
        )
        return response.choices[0].message.content

    async def present_access_proposal(
        self,
        session_id: uuid.UUID,
        plan_summary: str,
        conversation_history: list[dict],
    ) -> str:
        from src.llm.config import get_llm_client
        client = get_llm_client()
        system_prompt = load_prompt("access_proposal")

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(conversation_history)
        messages.append({"role": "user", "content": plan_summary})

        response = await client.chat.completions.create(
            model=self._config.openai_model_primary,
            messages=messages,
            temperature=self._config.openai_temperature_decision,
            max_tokens=1024,
        )
        return response.choices[0].message.content

    async def handle_error(
        self,
        session_id: uuid.UUID,
        error_context: str,
        conversation_history: list[dict],
    ) -> str:
        from src.llm.config import get_llm_client
        client = get_llm_client()
        system_prompt = load_prompt("error_recovery")

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(conversation_history)
        messages.append({"role": "user", "content": error_context})

        response = await client.chat.completions.create(
            model=self._config.openai_model_fallback,
            messages=messages,
            temperature=self._config.openai_temperature_conversation,
            max_tokens=512,
        )
        return response.choices[0].message.content
