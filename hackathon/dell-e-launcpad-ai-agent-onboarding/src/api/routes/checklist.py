from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.deps import get_checklist_repo, get_checklist_verifier
from src.api.schemas import (
    ChecklistItemResponse,
    ChecklistProgressResponse,
    CompleteChecklistItemRequest,
)
from src.db.repository import ChecklistRepository
from src.checklist.verifier import ChecklistVerifier

router = APIRouter(prefix="/sessions/{session_id}/checklist", tags=["checklist"])


@router.get("", response_model=ChecklistProgressResponse)
async def get_checklist(
    session_id: uuid.UUID,
    checklist_repo: Annotated[ChecklistRepository, Depends(get_checklist_repo)],
) -> ChecklistProgressResponse:
    items = await checklist_repo.get_by_session(session_id)
    progress = await checklist_repo.get_progress(session_id)
    return ChecklistProgressResponse(
        total=progress["total"],
        completed=progress["completed"],
        percentage=progress["percentage"],
        items=[ChecklistItemResponse(**item.model_dump()) for item in items],
    )


@router.post("/{item_id}/complete", status_code=status.HTTP_200_OK)
async def complete_checklist_item(
    session_id: uuid.UUID,
    item_id: int,
    body: CompleteChecklistItemRequest,
    checklist_repo: Annotated[ChecklistRepository, Depends(get_checklist_repo)],
) -> dict:
    items = await checklist_repo.get_by_session(session_id)
    item = next((i for i in items if i.id == item_id), None)
    if not item:
        raise HTTPException(status_code=404, detail="Checklist item not found")
    await checklist_repo.complete_item(item_id, body.verified_by, body.notes)
    return {"item_id": item_id, "status": "completed", "verified_by": body.verified_by}
