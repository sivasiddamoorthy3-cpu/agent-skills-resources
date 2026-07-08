from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from src.api.deps import get_audit_repo, get_saga_compensator, get_session_manager
from src.api.schemas import AuditLogResponse, RollbackPreviewResponse
from src.db.repository import AuditRepository, TaskRepository
from src.saga.compensation import SagaCompensator
from src.session.manager import SessionManager

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=list[AuditLogResponse])
async def get_audit_log(
    session_id: Optional[uuid.UUID] = Query(None),
    correlation_id: Optional[uuid.UUID] = Query(None),
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)] = None,
) -> list[AuditLogResponse]:
    if session_id:
        entries = await audit_repo.get_by_session(session_id)
    elif correlation_id:
        entries = await audit_repo.get_by_correlation(correlation_id)
    else:
        entries = []
    return [AuditLogResponse(**e.model_dump()) for e in entries]


@router.get("/export")
async def export_audit_log(
    session_id: Optional[uuid.UUID] = Query(None),
    fmt: str = Query("json", description="Export format: json or csv"),
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)] = None,
) -> StreamingResponse:
    if session_id:
        entries = await audit_repo.get_by_session(session_id)
    else:
        entries = []

    if fmt == "csv":
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=[
            "id", "session_id", "action", "actor", "actor_type",
            "target_resource", "target_system", "status",
            "correlation_id", "created_at",
        ])
        writer.writeheader()
        for e in entries:
            writer.writerow({
                "id": e.id,
                "session_id": str(e.session_id),
                "action": e.action,
                "actor": e.actor,
                "actor_type": e.actor_type,
                "target_resource": e.target_resource,
                "target_system": e.target_system,
                "status": e.status,
                "correlation_id": str(e.correlation_id),
                "created_at": str(e.created_at),
            })
        output.seek(0)
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=audit_log.csv"},
        )

    import json
    data = [e.model_dump(mode="json") for e in entries]
    return StreamingResponse(
        iter([json.dumps(data, default=str)]),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=audit_log.json"},
    )


@router.get("/sessions/{session_id}/rollback/preview", response_model=RollbackPreviewResponse)
async def preview_rollback(
    session_id: uuid.UUID,
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repo)],
) -> RollbackPreviewResponse:
    completed = await audit_repo.get_successful_by_session(session_id)
    actions = [
        {
            "audit_id": e.id,
            "action": e.action,
            "target_resource": e.target_resource,
            "target_system": e.target_system,
            "actor": e.actor,
            "created_at": str(e.created_at),
        }
        for e in completed
    ]
    return RollbackPreviewResponse(
        session_id=session_id,
        actions_to_rollback=actions,
        total=len(actions),
    )


@router.post("/sessions/{session_id}/rollback")
async def execute_rollback(
    session_id: uuid.UUID,
    saga: Annotated[SagaCompensator, Depends(get_saga_compensator)],
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
) -> dict:
    session = await session_manager.get(session_id)
    if not session:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Session not found")

    results = await saga.execute_compensation(session_id, session.correlation_id)
    return {
        "session_id": str(session_id),
        "rollback_results": results,
        "total_rolled_back": sum(1 for r in results if r.get("status") == "rolled_back"),
    }
