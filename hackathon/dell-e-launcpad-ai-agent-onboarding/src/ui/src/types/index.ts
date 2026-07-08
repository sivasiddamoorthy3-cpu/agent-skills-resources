export interface Session {
  id: string;
  employee_id: string;
  email: string;
  role: string;
  business_unit: string;
  team: string | null;
  status: string;
  dry_run: boolean;
  correlation_id: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface CreateSessionRequest {
  employee_id: string;
  email: string;
  role: string;
  business_unit: string;
  team?: string;
  created_by: string;
  dry_run?: boolean;
  force_new?: boolean;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface ChatResponse {
  session_id: string;
  response: string;
  session_status: string;
}

export interface OnboardingResult {
  status: string | null;
  provisioned: string[];
  pending_approvals: number;
  failed: Array<Record<string, unknown>>;
  violations: unknown[];
  dry_run: boolean | null;
  simulated_grants: Array<Record<string, unknown>> | null;
  diff_report: Record<string, unknown> | null;
  summary: Record<string, unknown> | null;
  message: string | null;
}

export interface Approval {
  id: string;
  session_id: string | null;
  resource_type: string;
  resource_id: string;
  access_level: string;
  justification: string | null;
  approver_email: string;
  escalation_level: number;
  status: string;
  expires_at: string;
  created_at: string | null;
}

export interface ChecklistItem {
  id: number;
  item_name: string;
  category: string;
  is_required: boolean;
  is_auto_verifiable: boolean;
  status: string;
  verified_by: string | null;
  verified_at: string | null;
  notes: string | null;
}

export interface ChecklistProgress {
  total: number;
  completed: number;
  percentage: number;
  items: ChecklistItem[];
}

export interface Entitlement {
  id: number;
  role: string;
  business_unit: string;
  team: string | null;
  resource_type: string;
  resource_id: string;
  access_level: string;
  approval_required: boolean;
  duration_days: number | null;
  is_active: boolean;
}

export interface EntitlementCreateRequest {
  role: string;
  business_unit: string;
  team?: string;
  resource_type: string;
  resource_id: string;
  access_level: string;
  approval_required?: boolean;
  duration_days?: number;
}

export interface AuditLogEntry {
  id: number;
  session_id: string | null;
  action: string;
  actor: string;
  actor_type: string;
  target_resource: string;
  target_system: string;
  status: string;
  details: Record<string, unknown> | null;
  rollback_ref: number | null;
  correlation_id: string;
  created_at: string | null;
}

export interface RollbackPreview {
  session_id: string;
  actions_to_rollback: Array<Record<string, unknown>>;
  total: number;
}

export interface HealthStatus {
  status: string;
  version: string;
  components: Record<string, string>;
}

export type SessionState =
  | "INITIATED"
  | "PROFILING"
  | "POLICY_LOOKUP"
  | "DRY_RUN_REVIEW"
  | "APPROVAL_PENDING"
  | "ESCALATED"
  | "PROVISIONING"
  | "VERIFICATION"
  | "COMPLETED"
  | "FAILED"
  | "PARTIALLY_COMPLETED"
  | "RETRY"
  | "ARCHIVED";

// Real-Time Event System (Feature 003)

export const EventType = {
  STATE_CHANGE: 'state_change',
  TASK_COMPLETED: 'task_completed',
  TASK_FAILED: 'task_failed',
  CHECKLIST_UPDATE: 'checklist_update',
  APPROVAL_REQUEST: 'approval_request',
  APPROVAL_DECISION: 'approval_decision',
  HEALTH_CHANGE: 'health_change',
  AUDIT_ENTRY: 'audit_entry',
} as const;

export type EventType = (typeof EventType)[keyof typeof EventType];

export type ConnectionStatusType = 'connected' | 'reconnecting' | 'disconnected' | 'polling_fallback';

export interface OnboardingEvent {
  id: string;
  event_type: EventType;
  session_id: string | null;
  seq: number;
  timestamp: string;
  correlation_id: string;
  actor: string;
  payload: Record<string, unknown>;
}

export interface EventBatchMessage {
  type: 'event_batch';
  batch_id: string;
  first_seq: number;
  last_seq: number;
  events: OnboardingEvent[];
}

export interface WsConnectedMessage {
  type: 'connected';
  connection_id: string;
  server_time: string;
  missed_events: number;
  max_subscriptions: number;
}

export interface WsSubscribedMessage {
  type: 'subscribed';
  topic: string;
  request_id?: string;
}

export interface WsUnsubscribedMessage {
  type: 'unsubscribed';
  topic: string;
  request_id?: string;
}

export interface WsEventMessage {
  type: 'event';
  event: OnboardingEvent;
}

export interface WsErrorMessage {
  type: 'error';
  code: string;
  message: string;
  request_id?: string;
}

export interface WsHeartbeatAckMessage {
  type: 'heartbeat_ack';
  server_time: string;
}

export type WsServerMessage =
  | WsConnectedMessage
  | WsSubscribedMessage
  | WsUnsubscribedMessage
  | WsEventMessage
  | EventBatchMessage
  | WsErrorMessage
  | WsHeartbeatAckMessage;

// Email Metrics (Feature 004)
export interface EmailMetrics {
  total_sent_24h: number;
  total_failed_24h: number;
  total_bounced_24h: number;
  total_suppressed_24h: number;
  total_queued: number;
  total_digest_pending: number;
  delivery_rate_percent: number;
  avg_delivery_time_ms: number;
  circuit_breaker_status: "closed" | "open" | "half_open";
}

export interface EmailPreferencesData {
  user_id: string;
  email_enabled: boolean;
  email_declined: boolean;
  email_event_types: Record<string, boolean> | null;
  digest_enabled: boolean;
  digest_interval_minutes: number;
  updated_at: string | null;
}

// ServiceNow Service Catalog (Feature 005)

export interface SNService {
  id: number;
  name: string;
  description: string | null;
  icon: string;
  category: string;
  environment_url: string | null;
  servicenow_catalog_item: string;
  user_editable_fields: string[];
  has_pending_request: boolean;
}

export interface SNAccessRequest {
  id: number;
  service_id: number;
  service_name: string;
  ticket_id: string | null;
  ritm_id: string | null;
  status: string;
  servicenow_state: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface SNBulkRequestResponse {
  requests: SNAccessRequest[];
  skipped: Array<Record<string, unknown>>;
}

export interface AccessGuideStep {
  order: number;
  instruction: string;
}

export interface AccessGuideSection {
  service: string;
  icon: string;
  steps: AccessGuideStep[];
  post_approval: string | null;
  post_approval_link: string | null;
}

export interface SetupGuideSection {
  title: string;
  steps: string[];
}

export interface EssentialSite {
  name: string;
  url: string;
  icon: string;
}

export interface AccessGuide {
  servicenow_url: string;
  request_flows: AccessGuideSection[];
  must_read_docs: Array<{ title: string; url: string }>;
  setup_guides: SetupGuideSection[];
  essential_sites: EssentialSite[];
}

// LabVM Setup (Nexus VM Provisioning)

export interface LabVMProvisionRequest {
  owner_email: string;
  username: string;  // Dell NTID email for browser automation SSO
  password: string;  // Dell NTID password
  reservation_name?: string;
  machine_name?: string;
  group_name?: string;
  location?: string;
  description?: string;
  vm_image?: string;
  vm_size?: string;
}

export interface LabVMProvisionResponse {
  session_id: string;
  status: string;
  message: string;
  reservation_id: string | null;
  vm_id: string | null;
  ip_address: string | null;
  ssh_user: string;
  machine_name: string;
  image: string;
  size: string;
  location: string;
}

export interface LabVMProvisionStatusResponse {
  session_id: string;
  status: string; // starting | logging_in | mfa_required | navigating | filling_form | submitting | success | error
  mfa_number: string;
  mfa_type: string;
  reservation_name: string;
  ip_address: string;
  machine_name: string;
  image: string;
  location: string;
  message: string;
  error_message: string;
}

export interface LabVMStatusResponse {
  reservation_id: string;
  status: string;
  ip_address: string | null;
  details: Record<string, unknown>;
}

export interface LabVMCatalogItem {
  name: string;
  description: string;
  os_type: string;
}

export interface NexusConfig {
  token_configured: boolean;
  token_length: number;
  nexus_url: string;
  backoffice_url: string;
  username: string;
  default_image: string;
  default_size: string;
  default_location: string;
  default_group: string;
  feature_enabled: boolean;
}

export interface NexusTokenSaveResponse {
  status: string;
  token_length: number;
  message: string;
}

export interface NexusTokenVerifyResponse {
  valid: boolean;
  message: string;
  endpoints_tested: Array<{
    endpoint: string;
    result: string;
    status?: number;
    content_type?: string;
    message?: string;
  }>;
}

// Nexus Okta SSO Login
export interface NexusLoginRequest {
  username: string;
  password: string;
}

export interface NexusLoginStatusResponse {
  session_id: string;
  status: string; // starting | okta_hop1 | okta_hop2 | password | mfa_required | redirecting | extracting | success | error
  mfa_number: string;
  mfa_type: string; // "authenticator" | "totp" | ""
  error_message: string;
  token_saved: boolean;
  token_length: number;
}
