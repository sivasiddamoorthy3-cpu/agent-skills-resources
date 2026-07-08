from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class EntitlementMatrix(BaseModel):
    id: Optional[int] = None
    role: str
    business_unit: str
    team: Optional[str] = None
    resource_type: str
    resource_id: str
    access_level: str
    approval_required: bool = False
    duration_days: Optional[int] = None
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class OnboardingSession(BaseModel):
    id: Optional[uuid.UUID] = None
    employee_id: str
    email: str
    role: str
    business_unit: str
    team: Optional[str] = None
    status: str = "INITIATED"
    dry_run: bool = False
    correlation_id: Optional[uuid.UUID] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_by: Optional[str] = None
    archived: bool = False


class AuditLog(BaseModel):
    id: Optional[int] = None
    session_id: Optional[uuid.UUID] = None
    action: str
    actor: str
    actor_type: str
    target_resource: str
    target_system: str
    status: str
    details: Optional[dict[str, Any]] = None
    rollback_ref: Optional[int] = None
    correlation_id: uuid.UUID
    created_at: Optional[datetime] = None


class ApprovalRequest(BaseModel):
    id: Optional[uuid.UUID] = None
    session_id: Optional[uuid.UUID] = None
    resource_type: str
    resource_id: str
    access_level: str
    justification: Optional[str] = None
    approver_email: str
    escalation_level: int = 1
    status: str = "pending"
    decided_at: Optional[datetime] = None
    decision_note: Optional[str] = None
    expires_at: datetime
    created_at: Optional[datetime] = None


class ProvisioningTask(BaseModel):
    id: Optional[uuid.UUID] = None
    session_id: Optional[uuid.UUID] = None
    task_type: str
    target_system: str
    target_resource: str
    status: str = "pending"
    is_critical: bool = True
    idempotency_key: str
    retry_count: int = 0
    max_retries: int = 3
    error_message: Optional[str] = None
    result: Optional[dict[str, Any]] = None
    compensation_action: Optional[dict[str, Any]] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class OnboardingChecklistItem(BaseModel):
    id: Optional[int] = None
    session_id: Optional[uuid.UUID] = None
    item_name: str
    category: str
    is_required: bool = True
    is_auto_verifiable: bool = False
    status: str = "pending"
    verified_by: Optional[str] = None
    verified_at: Optional[datetime] = None
    notes: Optional[str] = None
    created_at: Optional[datetime] = None


# ── Feature 003: Real-Time Status Updates ─────────────────────────


class PushSubscription(BaseModel):
    """Browser push notification subscription endpoint."""

    id: Optional[uuid.UUID] = None
    user_id: str
    endpoint: str
    p256dh_key: str
    auth_key: str
    user_agent: Optional[str] = None
    created_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    is_active: bool = True


class NotificationPreference(BaseModel):
    """Per-user notification opt-in/out choices."""

    id: Optional[uuid.UUID] = None
    user_id: str
    push_enabled: bool = False
    push_prompted_at: Optional[datetime] = None
    push_declined: bool = False
    # Feature 004: Email notification preferences
    email_enabled: bool = True
    email_declined: bool = False
    email_event_types: Optional[dict[str, bool]] = None
    email_digest_enabled: bool = False
    email_digest_interval_minutes: int = 60
    updated_at: Optional[datetime] = None


# ── Feature 004: Email Notification System ─────────────────────────


class EmailNotification(BaseModel):
    """Represents a single outbound email in the delivery queue."""

    id: Optional[uuid.UUID] = None
    idempotency_key: str
    recipient_email: str
    subject: str
    body_html: str
    body_text: str
    template_id: str
    event_type: str
    approval_request_id: Optional[uuid.UUID] = None
    session_id: Optional[uuid.UUID] = None
    status: str = "queued"
    retry_count: int = 0
    max_retries: int = 3
    scheduled_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    correlation_id: uuid.UUID = Field(default_factory=uuid.uuid4)


class EmailDeliveryLog(BaseModel):
    """Record of each email delivery attempt for audit compliance."""

    id: Optional[int] = None
    notification_id: uuid.UUID
    attempt_number: int
    status: str
    smtp_response_code: Optional[int] = None
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None


# ── Feature 005: ServiceNow Service Catalog Integration ────────────


class SNServiceCatalog(BaseModel):
    """Represents a requestable service in the ServiceNow catalog."""

    id: Optional[int] = None
    name: str
    description: Optional[str] = None
    icon: str = "box"
    category: str = "application"
    servicenow_catalog_item: str
    servicenow_item_sys_id: Optional[str] = None
    environment_url: Optional[str] = None
    request_template: dict[str, Any] = {}
    display_config: Optional[dict[str, Any]] = None
    user_editable_fields: list[str] = []
    active: bool = True
    created_at: Optional[datetime] = None


class SNAccessRequest(BaseModel):
    """Tracks a ServiceNow access request submission and its lifecycle."""

    id: Optional[int] = None
    requester_id: str
    service_id: int
    ticket_id: Optional[str] = None
    ritm_id: Optional[str] = None
    status: str = "requested"
    servicenow_state: Optional[str] = None
    request_payload: Optional[dict[str, Any]] = None
    response_payload: Optional[dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
