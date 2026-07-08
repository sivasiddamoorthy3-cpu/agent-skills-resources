from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.api.deps import get_approval_manager, get_approval_repo
from src.api.schemas import ApprovalDecisionRequest, ApprovalResponse
from src.approval.manager import ApprovalManager
from src.db.repository import ApprovalRepository

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("", response_model=list[ApprovalResponse])
async def list_approvals(
    approver_email: str = Query(..., description="Filter by approver email"),
    approval_manager: ApprovalManager = Depends(get_approval_manager),
) -> list[ApprovalResponse]:
    requests = await approval_manager.get_pending_for_approver(approver_email)
    return [ApprovalResponse(**r.model_dump()) for r in requests]


@router.post("/{request_id}/decide", status_code=status.HTTP_200_OK)
async def decide_approval(
    request_id: uuid.UUID,
    body: ApprovalDecisionRequest,
    approval_manager: ApprovalManager = Depends(get_approval_manager),
    approval_repo: ApprovalRepository = Depends(get_approval_repo),
) -> dict:
    if body.decision not in ("approved", "rejected"):
        raise HTTPException(
            status_code=400,
            detail="decision must be 'approved' or 'rejected'",
        )

    request = await approval_repo.get_by_id(request_id)
    if not request:
        raise HTTPException(status_code=404, detail="Approval request not found")

    if request.status != "pending":
        raise HTTPException(
            status_code=409,
            detail=f"Approval request is already '{request.status}'",
        )

    correlation_id = request.session_id or uuid.uuid4()
    session_id = request.session_id or uuid.uuid4()

    if body.decision == "approved":
        await approval_manager.approve(
            request_id=request_id,
            session_id=session_id,
            correlation_id=correlation_id,
            actor="manager",
            note=body.note,
        )
    else:
        await approval_manager.reject(
            request_id=request_id,
            session_id=session_id,
            correlation_id=correlation_id,
            actor="manager",
            note=body.note,
        )

    return {"request_id": str(request_id), "decision": body.decision, "status": "recorded"}
