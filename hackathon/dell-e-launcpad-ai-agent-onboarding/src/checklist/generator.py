from __future__ import annotations

import uuid
from typing import Optional

from src.db.models import OnboardingChecklistItem
from src.db.repository import ChecklistRepository, EntitlementRepository


STANDARD_CHECKLIST_ITEMS = [
    {"item_name": "SSO access verified", "category": "access", "is_auto_verifiable": True},
    {"item_name": "GitHub repository cloned successfully", "category": "access", "is_auto_verifiable": True},
    {"item_name": "VM SSH connection confirmed", "category": "environment", "is_auto_verifiable": True},
    {"item_name": "Microsoft Teams channels joined", "category": "collaboration", "is_auto_verifiable": True},
    {"item_name": "Runbooks reviewed", "category": "training", "is_auto_verifiable": False},
    {"item_name": "First commit made", "category": "access", "is_auto_verifiable": True},
    {"item_name": "Security training completed", "category": "training", "is_auto_verifiable": False},
    {"item_name": "Attended team standup", "category": "collaboration", "is_auto_verifiable": False},
]

ROLE_SPECIFIC_ITEMS: dict[str, list[dict]] = {
    "backend-engineer": [
        {"item_name": "Local dev environment set up (Docker, IDE)", "category": "environment", "is_auto_verifiable": False},
        {"item_name": "API documentation reviewed", "category": "training", "is_auto_verifiable": False},
    ],
    "data-engineer": [
        {"item_name": "Data pipeline tools installed", "category": "environment", "is_auto_verifiable": False},
        {"item_name": "Data catalog access verified", "category": "access", "is_auto_verifiable": False},
    ],
    "devops-engineer": [
        {"item_name": "kubectl and Helm CLI configured", "category": "environment", "is_auto_verifiable": False},
        {"item_name": "ArgoCD access verified", "category": "access", "is_auto_verifiable": False},
        {"item_name": "Terraform workspace initialized", "category": "environment", "is_auto_verifiable": False},
    ],
}


class ChecklistGenerator:
    def __init__(
        self,
        checklist_repo: ChecklistRepository,
        entitlement_repo: EntitlementRepository,
    ):
        self._checklist = checklist_repo
        self._entitlements = entitlement_repo

    async def generate(
        self,
        session_id: uuid.UUID,
        role: str,
        business_unit: str,
        team: Optional[str],
    ) -> list[OnboardingChecklistItem]:
        items: list[dict] = list(STANDARD_CHECKLIST_ITEMS)
        role_items = ROLE_SPECIFIC_ITEMS.get(role.lower(), [])
        items.extend(role_items)

        checklist_items = [
            OnboardingChecklistItem(
                session_id=session_id,
                item_name=item["item_name"],
                category=item["category"],
                is_required=True,
                is_auto_verifiable=item.get("is_auto_verifiable", False),
                status="pending",
            )
            for item in items
        ]
        return await self._checklist.create_bulk(checklist_items)

    async def add_custom_item(
        self,
        session_id: uuid.UUID,
        item_name: str,
        category: str = "custom",
        is_required: bool = True,
    ) -> OnboardingChecklistItem:
        item = OnboardingChecklistItem(
            session_id=session_id,
            item_name=item_name,
            category=category,
            is_required=is_required,
            is_auto_verifiable=False,
            status="pending",
        )
        created = await self._checklist.create_bulk([item])
        return created[0]
