import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.checklist.generator import (
    ChecklistGenerator,
    STANDARD_CHECKLIST_ITEMS,
    ROLE_SPECIFIC_ITEMS,
)
from src.db.models import OnboardingChecklistItem


@pytest.fixture
def session_id():
    return uuid.uuid4()


@pytest.fixture
def mock_checklist_repo():
    repo = MagicMock()
    repo.create_bulk = AsyncMock(side_effect=lambda items: items)
    return repo


@pytest.fixture
def mock_entitlement_repo():
    return MagicMock()


@pytest.fixture
def generator(mock_checklist_repo, mock_entitlement_repo):
    return ChecklistGenerator(mock_checklist_repo, mock_entitlement_repo)


@pytest.mark.asyncio
async def test_generate_standard_items(generator, session_id):
    items = await generator.generate(session_id, "unknown-role", "bu", "team")
    assert len(items) == len(STANDARD_CHECKLIST_ITEMS)
    assert len(items) == 8


@pytest.mark.asyncio
async def test_generate_backend_engineer_items(generator, session_id):
    items = await generator.generate(session_id, "backend-engineer", "bu", "team")
    expected = len(STANDARD_CHECKLIST_ITEMS) + len(ROLE_SPECIFIC_ITEMS["backend-engineer"])
    assert len(items) == expected
    assert len(items) == 10


@pytest.mark.asyncio
async def test_generate_devops_engineer_items(generator, session_id):
    items = await generator.generate(session_id, "devops-engineer", "bu", "team")
    expected = len(STANDARD_CHECKLIST_ITEMS) + len(ROLE_SPECIFIC_ITEMS["devops-engineer"])
    assert len(items) == expected
    assert len(items) == 11


@pytest.mark.asyncio
async def test_generate_data_engineer_items(generator, session_id):
    items = await generator.generate(session_id, "data-engineer", "bu", "team")
    expected = len(STANDARD_CHECKLIST_ITEMS) + len(ROLE_SPECIFIC_ITEMS["data-engineer"])
    assert len(items) == expected
    assert len(items) == 10


@pytest.mark.asyncio
async def test_generate_items_have_correct_status(generator, session_id):
    items = await generator.generate(session_id, "backend-engineer", "bu", "team")
    for item in items:
        assert item.status == "pending"


@pytest.mark.asyncio
async def test_generate_items_have_correct_auto_verifiable(generator, session_id):
    items = await generator.generate(session_id, "backend-engineer", "bu", "team")
    all_defs = list(STANDARD_CHECKLIST_ITEMS) + ROLE_SPECIFIC_ITEMS["backend-engineer"]
    for item, defn in zip(items, all_defs):
        assert item.is_auto_verifiable == defn.get("is_auto_verifiable", False), (
            f"Mismatch for {item.item_name}: expected {defn.get('is_auto_verifiable', False)}"
        )


@pytest.mark.asyncio
async def test_add_custom_item(generator, session_id):
    item = await generator.add_custom_item(session_id, "Read the wiki")
    assert isinstance(item, OnboardingChecklistItem)
    assert item.item_name == "Read the wiki"
    assert item.category == "custom"
    assert item.is_required is True
    assert item.is_auto_verifiable is False
    assert item.status == "pending"


@pytest.mark.asyncio
async def test_add_custom_item_with_custom_category(generator, session_id):
    item = await generator.add_custom_item(
        session_id, "Review architecture diagrams", category="training", is_required=False
    )
    assert item.category == "training"
    assert item.is_required is False
