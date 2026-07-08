from __future__ import annotations

from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query, Response, status

from src.api.deps import get_entitlement_repo
from src.api.schemas import EntitlementCreateRequest, EntitlementResponse
from src.db.models import EntitlementMatrix
from src.db.repository import EntitlementRepository

router = APIRouter(prefix="/entitlements", tags=["entitlements"])


@router.get("", response_model=list[EntitlementResponse])
async def list_entitlements(
    role: Optional[str] = Query(None),
    business_unit: Optional[str] = Query(None),
    team: Optional[str] = Query(None),
    entitlement_repo: Annotated[EntitlementRepository, Depends(get_entitlement_repo)] = None,
) -> list[EntitlementResponse]:
    rows = await entitlement_repo.list_all(role=role, business_unit=business_unit, team=team)
    return [EntitlementResponse(**r.model_dump()) for r in rows]


@router.post("", response_model=EntitlementResponse, status_code=status.HTTP_201_CREATED)
async def create_entitlement(
    body: EntitlementCreateRequest,
    entitlement_repo: Annotated[EntitlementRepository, Depends(get_entitlement_repo)],
) -> EntitlementResponse:
    entry = EntitlementMatrix(
        role=body.role,
        business_unit=body.business_unit,
        team=body.team,
        resource_type=body.resource_type,
        resource_id=body.resource_id,
        access_level=body.access_level,
        approval_required=body.approval_required,
        duration_days=body.duration_days,
        is_active=True,
    )
    created = await entitlement_repo.create(entry)
    return EntitlementResponse(**created.model_dump())


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_entitlement(
    entry_id: int,
    entitlement_repo: Annotated[EntitlementRepository, Depends(get_entitlement_repo)],
) -> Response:
    await entitlement_repo.deactivate(entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
