from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, EmailStr


class CreateSessionRequest(BaseModel):
    employee_id: str
    email: str
    role: str
    business_unit: str
    team: Optional[str] = None
    created_by: str
    dry_run: bool = False
    force_new: bool = False


class SessionResponse(BaseModel):
    id: uuid.UUID
    employee_id: str
    email: str
    role: str
    business_unit: str
    team: Optional[str]
    status: str
    dry_run: bool
    correlation_id: uuid.UUID
    started_at: Optional[datetime]
    completed_at: Optional[datetime]


class SessionListResponse(BaseModel):
    sessions: list[SessionResponse]
    total: int


class ChatRequest(BaseModel):
    message: str
    conversation_history: list[dict[str, str]] = []


class ChatResponse(BaseModel):
    session_id: uuid.UUID
    response: str
    session_status: str


class RunOnboardingRequest(BaseModel):
    manager_email: str


class OnboardingResultResponse(BaseModel):
    status: Optional[str] = None
    provisioned: list[str] = []
    pending_approvals: int = 0
    failed: list[dict[str, Any]] = []
    violations: list[Any] = []
    dry_run: Optional[bool] = None
    simulated_grants: Optional[list[dict[str, Any]]] = None
    diff_report: Optional[dict[str, Any]] = None
    summary: Optional[dict[str, Any]] = None
    message: Optional[str] = None

    model_config = {"extra": "allow"}


class ApprovalDecisionRequest(BaseModel):
    decision: str
    note: Optional[str] = None


class ApprovalResponse(BaseModel):
    id: uuid.UUID
    session_id: Optional[uuid.UUID]
    resource_type: str
    resource_id: str
    access_level: str
    justification: Optional[str]
    approver_email: str
    escalation_level: int
    status: str
    expires_at: datetime
    created_at: Optional[datetime]


class ChecklistItemResponse(BaseModel):
    id: int
    item_name: str
    category: str
    is_required: bool
    is_auto_verifiable: bool
    status: str
    verified_by: Optional[str]
    verified_at: Optional[datetime]
    notes: Optional[str]


class ChecklistProgressResponse(BaseModel):
    total: int
    completed: int
    percentage: int
    items: list[ChecklistItemResponse]


class CompleteChecklistItemRequest(BaseModel):
    verified_by: str
    notes: Optional[str] = None


class EntitlementCreateRequest(BaseModel):
    role: str
    business_unit: str
    team: Optional[str] = None
    resource_type: str
    resource_id: str
    access_level: str
    approval_required: bool = False
    duration_days: Optional[int] = None


class EntitlementResponse(BaseModel):
    id: int
    role: str
    business_unit: str
    team: Optional[str]
    resource_type: str
    resource_id: str
    access_level: str
    approval_required: bool
    duration_days: Optional[int]
    is_active: bool


class AuditLogResponse(BaseModel):
    id: int
    session_id: Optional[uuid.UUID]
    action: str
    actor: str
    actor_type: str
    target_resource: str
    target_system: str
    status: str
    details: Optional[dict[str, Any]]
    rollback_ref: Optional[int]
    correlation_id: uuid.UUID
    created_at: Optional[datetime]


class RollbackPreviewResponse(BaseModel):
    session_id: uuid.UUID
    actions_to_rollback: list[dict[str, Any]]
    total: int


class HealthResponse(BaseModel):
    status: str
    version: str = "1.0.0"
    components: dict[str, str] = {}


# ── Real-Time Event Schemas (Feature 003) ────────────────────────


class EventResponse(BaseModel):
    id: str
    event_type: str
    session_id: Optional[str]
    seq: int
    timestamp: str
    correlation_id: str
    actor: str
    payload: dict[str, Any]


class EventBatchResponse(BaseModel):
    type: str = "event_batch"
    batch_id: str
    first_seq: int
    last_seq: int
    events: list[EventResponse]


class ConnectedResponse(BaseModel):
    type: str = "connected"
    connection_id: str
    server_time: str
    missed_events: int
    max_subscriptions: int


class ConnectionMetricsResponse(BaseModel):
    active_connections: int
    active_websocket: int
    active_sse: int
    event_delivery_latency_p95_ms: float
    connection_error_rate: float
    total_events_emitted: int
    total_events_delivered: int
    total_events_dropped: int
    uptime_seconds: float


class PushSubscribeRequest(BaseModel):
    endpoint: str
    keys: dict[str, str]


class PushSubscribeResponse(BaseModel):
    subscription_id: str
    created_at: str


class PushUnsubscribeRequest(BaseModel):
    endpoint: str


class VapidKeyResponse(BaseModel):
    public_key: str


class NotificationPreferenceResponse(BaseModel):
    push_enabled: bool
    push_prompted_at: Optional[str] = None
    push_declined: bool


class NotificationPreferenceUpdateRequest(BaseModel):
    push_enabled: Optional[bool] = None
    push_declined: Optional[bool] = None


class RealtimeInfoResponse(BaseModel):
    current_seq: int
    missed_event_count: int


# ── Feature 005: ServiceNow Service Catalog ──────────────────────


class SNServiceResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    icon: str = "box"
    category: str = "application"
    environment_url: Optional[str] = None
    servicenow_catalog_item: str
    user_editable_fields: list[str] = []
    has_pending_request: bool = False


class SNCreateRequestBody(BaseModel):
    requester_id: str
    service_id: int
    requester_email: Optional[str] = None
    requester_name: Optional[str] = None


class SNBulkRequestBody(BaseModel):
    requester_id: str
    service_ids: list[int]
    requester_email: Optional[str] = None
    requester_name: Optional[str] = None


class SNAccessRequestResponse(BaseModel):
    id: int
    service_id: int
    service_name: str
    ticket_id: Optional[str] = None
    ritm_id: Optional[str] = None
    status: str
    servicenow_state: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class SNBulkRequestResponse(BaseModel):
    requests: list[SNAccessRequestResponse]
    skipped: list[dict[str, Any]] = []


class AccessGuideStep(BaseModel):
    order: int
    instruction: str


class AccessGuideSection(BaseModel):
    service: str
    icon: str
    steps: list[AccessGuideStep]
    post_approval: Optional[str] = None
    post_approval_link: Optional[str] = None


class SetupGuideSection(BaseModel):
    title: str
    steps: list[str]


class EssentialSite(BaseModel):
    name: str
    url: str
    icon: str = "globe"


class AccessGuideResponse(BaseModel):
    servicenow_url: str
    request_flows: list[AccessGuideSection]
    must_read_docs: list[dict[str, str]]
    setup_guides: list[SetupGuideSection]
    essential_sites: list[EssentialSite]
