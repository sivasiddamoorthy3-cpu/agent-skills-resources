from __future__ import annotations

import re
from typing import Any

from src.db.models import EntitlementMatrix


VALID_RESOURCE_TYPES = {"iam_group", "github_repo", "nexus_vm", "teams_channel", "ssh_key"}
VALID_ACCESS_LEVELS = {"read", "write", "admin", "member", "owner"}
VALID_TASK_TYPES = {"iam_group", "github_repo", "nexus_vm", "teams_channel", "ssh_key"}
VALID_TARGET_SYSTEMS = {"iam", "github", "nexus", "teams"}


class GuardrailValidationError(Exception):
    def __init__(self, field: str, value: Any, reason: str):
        self.field = field
        self.value = value
        self.reason = reason
        super().__init__(f"Guardrail violation on '{field}': {reason} (got: {value!r})")


class GuardrailsValidator:
    def __init__(self, known_entitlements: list[EntitlementMatrix]):
        self._known_resource_ids: set[str] = {e.resource_id for e in known_entitlements}
        self._known_resource_types: set[str] = {e.resource_type for e in known_entitlements}

    def validate_tool_call(self, tool_name: str, params: dict[str, Any]) -> None:
        validators = {
            "add_iam_group": self._validate_iam_params,
            "grant_github_repo": self._validate_github_params,
            "provision_nexus_vm": self._validate_nexus_params,
            "add_teams_channel": self._validate_teams_params,
        }
        validator = validators.get(tool_name)
        if validator:
            validator(params)

    def validate_grant(self, resource_type: str, resource_id: str, access_level: str) -> None:
        if resource_type not in VALID_RESOURCE_TYPES:
            raise GuardrailValidationError(
                "resource_type", resource_type,
                f"must be one of {VALID_RESOURCE_TYPES}"
            )
        if access_level not in VALID_ACCESS_LEVELS:
            raise GuardrailValidationError(
                "access_level", access_level,
                f"must be one of {VALID_ACCESS_LEVELS}"
            )
        if resource_id not in self._known_resource_ids:
            raise GuardrailValidationError(
                "resource_id", resource_id,
                "not found in entitlement matrix — possible hallucination"
            )

    def _validate_iam_params(self, params: dict[str, Any]) -> None:
        self._require_non_empty(params, "user_id")
        self._require_non_empty(params, "group_id")
        if params.get("group_id") not in self._known_resource_ids:
            raise GuardrailValidationError(
                "group_id", params.get("group_id"),
                "IAM group not in entitlement matrix"
            )

    def _validate_github_params(self, params: dict[str, Any]) -> None:
        self._require_non_empty(params, "repo")
        self._require_non_empty(params, "username")
        if params.get("access_level") not in VALID_ACCESS_LEVELS:
            raise GuardrailValidationError(
                "access_level", params.get("access_level"),
                f"must be one of {VALID_ACCESS_LEVELS}"
            )
        if params.get("repo") not in self._known_resource_ids:
            raise GuardrailValidationError(
                "repo", params.get("repo"),
                "GitHub repo not in entitlement matrix"
            )

    def _validate_nexus_params(self, params: dict[str, Any]) -> None:
        self._require_non_empty(params, "vm_image")
        self._require_non_empty(params, "vm_size")

    def _validate_teams_params(self, params: dict[str, Any]) -> None:
        self._require_non_empty(params, "user_email")
        self._require_non_empty(params, "channel_id")
        if params.get("channel_id") not in self._known_resource_ids:
            raise GuardrailValidationError(
                "channel_id", params.get("channel_id"),
                "Teams channel not in entitlement matrix"
            )

    @staticmethod
    def _require_non_empty(params: dict[str, Any], field: str) -> None:
        value = params.get(field)
        if not value or (isinstance(value, str) and not value.strip()):
            raise GuardrailValidationError(field, value, "must not be empty")
