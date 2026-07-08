from __future__ import annotations

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from src.agents.crew import OnboardingCrew
from src.agents.orchestrator import OrchestratorAgent
from src.api.deps import get_onboarding_crew, get_orchestrator_agent, get_session_manager
from src.api.schemas import (
    ChatRequest,
    ChatResponse,
    CreateSessionRequest,
    OnboardingResultResponse,
    RunOnboardingRequest,
    SessionListResponse,
    SessionResponse,
)
from src.session.manager import SessionManager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.get("", response_model=SessionListResponse)
async def list_sessions(
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
    status_filter: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> SessionListResponse:
    sessions = await session_manager.list_all(status=status_filter, limit=limit, offset=offset)
    return SessionListResponse(
        sessions=[SessionResponse(**s.model_dump()) for s in sessions],
        total=len(sessions),
    )


@router.post("", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    body: CreateSessionRequest,
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
) -> SessionResponse:
    session = await session_manager.create_or_resume(
        employee_id=body.employee_id,
        email=body.email,
        role=body.role,
        business_unit=body.business_unit,
        team=body.team,
        created_by=body.created_by,
        dry_run=body.dry_run,
        force_new=body.force_new,
    )
    return SessionResponse(**session.model_dump())


@router.get("/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: uuid.UUID,
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
) -> SessionResponse:
    session = await session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionResponse(**session.model_dump())


@router.post("/{session_id}/chat", response_model=ChatResponse)
async def chat(
    session_id: uuid.UUID,
    body: ChatRequest,
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
    orchestrator: Annotated[OrchestratorAgent, Depends(get_orchestrator_agent)],
) -> ChatResponse:
    session = await session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        response_text = await orchestrator.run_profiling(
            session_id=session_id,
            user_message=body.message,
            conversation_history=body.conversation_history,
            session_context={
                "session_id": str(session.id),
                "employee_id": session.employee_id,
                "email": session.email,
                "role": session.role,
                "business_unit": session.business_unit,
                "team": session.team,
                "dry_run": session.dry_run,
            },
        )
    except Exception as exc:
        logger.error("LLM call failed for session %s: %s", session_id, exc, exc_info=True)
        raise HTTPException(
            status_code=502,
            detail=f"LLM service error: {exc}",
        )
    return ChatResponse(
        session_id=session_id,
        response=response_text,
        session_status=session.status,
    )


@router.post("/{session_id}/run", response_model=OnboardingResultResponse)
async def run_onboarding(
    session_id: uuid.UUID,
    body: RunOnboardingRequest,
    crew: Annotated[OnboardingCrew, Depends(get_onboarding_crew)],
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
) -> OnboardingResultResponse:
    session = await session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    result = await crew.run_onboarding(
        session_id=session_id,
        manager_email=body.manager_email,
    )
    return OnboardingResultResponse(**result)
