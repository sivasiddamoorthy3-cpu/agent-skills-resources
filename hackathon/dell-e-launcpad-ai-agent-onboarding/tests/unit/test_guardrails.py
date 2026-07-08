import pytest

from src.db.models import EntitlementMatrix
from src.llm.guardrails import GuardrailValidationError, GuardrailsValidator


def make_entitlement(resource_type: str, resource_id: str, access_level: str) -> EntitlementMatrix:
    return EntitlementMatrix(
        id=1,
        role="backend-engineer",
        business_unit="cloud",
        team="platform",
        resource_type=resource_type,
        resource_id=resource_id,
        access_level=access_level,
        approval_required=False,
        is_active=True,
    )


@pytest.fixture
def validator():
    entitlements = [
        make_entitlement("iam_group", "cloud-engineers", "member"),
        make_entitlement("github_repo", "platform-api", "write"),
        make_entitlement("teams_channel", "cloud-platform-team", "member"),
        make_entitlement("nexus_vm", "dev-ubuntu-standard", "owner"),
    ]
    return GuardrailsValidator(entitlements)


def test_validate_grant_passes_for_known_resource(validator):
    validator.validate_grant("iam_group", "cloud-engineers", "member")


def test_validate_grant_raises_for_unknown_resource(validator):
    with pytest.raises(GuardrailValidationError) as exc_info:
        validator.validate_grant("iam_group", "nonexistent-group", "member")
    assert exc_info.value.field == "resource_id"
    assert "hallucination" in exc_info.value.reason


def test_validate_grant_raises_for_invalid_resource_type(validator):
    with pytest.raises(GuardrailValidationError) as exc_info:
        validator.validate_grant("unknown_type", "cloud-engineers", "member")
    assert exc_info.value.field == "resource_type"


def test_validate_grant_raises_for_invalid_access_level(validator):
    with pytest.raises(GuardrailValidationError) as exc_info:
        validator.validate_grant("iam_group", "cloud-engineers", "superadmin")
    assert exc_info.value.field == "access_level"


def test_validate_iam_tool_call_passes(validator):
    validator.validate_tool_call("add_iam_group", {
        "user_id": "user123",
        "group_id": "cloud-engineers",
    })


def test_validate_iam_tool_call_raises_for_unknown_group(validator):
    with pytest.raises(GuardrailValidationError) as exc_info:
        validator.validate_tool_call("add_iam_group", {
            "user_id": "user123",
            "group_id": "nonexistent-group",
        })
    assert exc_info.value.field == "group_id"


def test_validate_iam_tool_call_raises_for_empty_user_id(validator):
    with pytest.raises(GuardrailValidationError) as exc_info:
        validator.validate_tool_call("add_iam_group", {
            "user_id": "",
            "group_id": "cloud-engineers",
        })
    assert exc_info.value.field == "user_id"


def test_validate_github_tool_call_passes(validator):
    validator.validate_tool_call("grant_github_repo", {
        "username": "jdoe",
        "repo": "platform-api",
        "access_level": "write",
    })


def test_validate_github_tool_call_raises_for_unknown_repo(validator):
    with pytest.raises(GuardrailValidationError) as exc_info:
        validator.validate_tool_call("grant_github_repo", {
            "username": "jdoe",
            "repo": "secret-prod-repo",
            "access_level": "admin",
        })
    assert exc_info.value.field == "repo"


def test_validate_teams_tool_call_raises_for_unknown_channel(validator):
    with pytest.raises(GuardrailValidationError) as exc_info:
        validator.validate_tool_call("add_teams_channel", {
            "user_email": "jdoe@example.com",
            "channel_id": "nonexistent-channel",
        })
    assert exc_info.value.field == "channel_id"


def test_unknown_tool_name_passes_without_error(validator):
    validator.validate_tool_call("unknown_tool", {"anything": "value"})
