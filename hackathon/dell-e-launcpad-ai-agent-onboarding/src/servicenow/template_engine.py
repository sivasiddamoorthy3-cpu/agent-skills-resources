"""Template engine for ServiceNow request payloads.

Recursively resolves {{placeholder}} patterns in JSON structures using a context dict.
"""
from __future__ import annotations

import re
from typing import Any


class TemplateResolutionError(Exception):
    """Raised when a {{placeholder}} cannot be resolved."""
    pass


def resolve_template(template: Any, context: dict[str, str]) -> Any:
    """Recursively walk a dict/list and replace {{placeholder}} patterns in string values."""
    if isinstance(template, dict):
        return {k: resolve_template(v, context) for k, v in template.items()}
    if isinstance(template, list):
        return [resolve_template(item, context) for item in template]
    if isinstance(template, str):
        for key, value in context.items():
            template = template.replace(f"{{{{{key}}}}}", str(value))
        unresolved = re.findall(r"\{\{(\w+)\}\}", template)
        if unresolved:
            raise TemplateResolutionError(
                f"Unresolved placeholders: {', '.join(unresolved)}"
            )
        return template
    return template


def build_user_context(user: dict, config: dict | None = None) -> dict[str, str]:
    """Assemble the context dict for template resolution from user data."""
    context = {
        "user_ntid": user.get("ntid", user.get("employee_id", "")),
        "user_email": user.get("email", ""),
        "full_name": user.get("full_name", user.get("employee_id", "")),
        "user_sys_id": f"mock-user-sys-id-{user.get('id', 0):03d}" if isinstance(user.get('id'), int) else f"mock-user-sys-id-{user.get('employee_id', 'unknown')}",
        "manager_sys_id": f"mock-manager-sys-id-{user.get('id', 0):03d}" if isinstance(user.get('id'), int) else f"mock-manager-sys-id-{user.get('employee_id', 'unknown')}",
    }
    if config:
        context.update(config)
    return context
