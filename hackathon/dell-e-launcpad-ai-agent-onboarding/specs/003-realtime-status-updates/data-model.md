# Data Model: Real-Time Onboarding Status Updates

**Feature**: 003-realtime-status-updates
**Date**: 2026-03-26

## New Entities

### 1. OnboardingEvent (Transient — in-memory only)

Represents a discrete status change emitted by the event bus. Events are NOT persisted to the database — they are ephemeral messages delivered via WebSocket/SSE. The source of truth for state remains the existing database tables.

| Field | Type | Description | Constraints |
|-------|------|-------------|-------------|
| `id` | `uuid.UUID` | Unique event identifier | Auto-generated (uuid4) |
| `type` | `EventType` (enum) | Event category | Required; one of 9 types |
| `session_id` | `uuid.UUID \| None` | Associated onboarding session | Required for session-scoped events; null for system events |
| `seq` | `int` | Monotonic sequence number | Per-session, starts at 1, incremented atomically |
| `timestamp` | `datetime` | When the event occurred (server time) | ISO 8601, UTC |
| `correlation_id` | `uuid.UUID` | Trace identifier from the originating operation | Matches existing audit trail correlation_id |
| `actor` | `str` | Who/what caused the event | "system", agent name, or user email |
| `payload` | `dict[str, Any]` | Event-type-specific data | Schema varies by type (see below) |

**EventType enum values**:
- `state_change` — Session state transition (e.g., PROFILING → POLICY_LOOKUP)
- `task_completed` — Provisioning task succeeded
- `task_failed` — Provisioning task failed
- `checklist_update` — Checklist item status changed
- `approval_request` — New approval request created
- `approval_decision` — Approval approved/rejected
- `escalation` — Approval request escalated to next level due to SLA breach
- `health_change` — System component health status changed
- `audit_entry` — New audit log entry created

### 2. EventBatch (Transient — in-memory only)

A group of events delivered as a single WebSocket frame when multiple events occur within a 500ms batching window.

| Field | Type | Description | Constraints |
|-------|------|-------------|-------------|
| `events` | `list[OnboardingEvent]` | Events in sequence order | 1–20 events per batch |
| `batch_id` | `uuid.UUID` | Unique batch identifier | Auto-generated |
| `first_seq` | `int` | Lowest sequence number in the batch | Derived from events[0].seq |
| `last_seq` | `int` | Highest sequence number in the batch | Derived from events[-1].seq |

### 3. Subscription (Transient — in-memory only)

Represents a client's interest in a specific topic. Managed by the SubscriptionManager.

| Field | Type | Description | Constraints |
|-------|------|-------------|-------------|
| `id` | `uuid.UUID` | Subscription identifier | Auto-generated |
| `connection_id` | `uuid.UUID` | Associated WebSocket connection | Foreign key to Connection |
| `topic` | `str` | Topic pattern | Format: `session:{uuid}`, `approvals:{email}`, `system:health`, `system:audit` |
| `user_id` | `str` | Subscriber's identity (email) | From JWT claims |
| `role` | `str` | Subscriber's role | `new_hire`, `manager`, `admin` |
| `created_at` | `datetime` | When the subscription was created | UTC |

### 4. Connection (Transient — in-memory only)

Represents an active WebSocket or SSE connection.

| Field | Type | Description | Constraints |
|-------|------|-------------|-------------|
| `id` | `uuid.UUID` | Connection identifier | Auto-generated |
| `user_id` | `str` | Authenticated user (email) | From JWT |
| `role` | `str` | User role | `new_hire`, `manager`, `admin` |
| `transport` | `TransportType` (enum) | Connection type | `websocket` or `sse` |
| `status` | `ConnectionStatus` (enum) | Current state | `connected`, `reconnecting`, `disconnected` |
| `last_heartbeat` | `datetime` | Last ping/pong timestamp | UTC |
| `tab_focused` | `bool` | Whether the browser tab has focus | Default true; updated via heartbeat |
| `connected_at` | `datetime` | When the connection was established | UTC |
| `subscriptions` | `list[Subscription]` | Active subscriptions for this connection | 0..N |
| `queue` | `asyncio.Queue` | Event delivery queue | Max size: 100 |
| `last_seq` | `dict[uuid.UUID, int]` | Last delivered sequence number per session | Used for reconnection catch-up |

### 5. PushSubscription (Persistent — database table)

Stores browser push notification subscription endpoints. This is the only new persistent entity.

| Field | Type | Description | Constraints |
|-------|------|-------------|-------------|
| `id` | `uuid.UUID` | Primary key | Auto-generated |
| `user_id` | `str` | User email | Indexed, not unique (user may have multiple browsers) |
| `endpoint` | `str` | Push service endpoint URL | Unique, from PushSubscription API |
| `p256dh_key` | `str` | Client public key | From PushSubscription API |
| `auth_key` | `str` | Client auth secret | From PushSubscription API |
| `user_agent` | `str \| None` | Browser user agent | For debugging |
| `created_at` | `datetime` | When the subscription was created | UTC |
| `expires_at` | `datetime \| None` | When the subscription expires | From push service; null if no expiry |
| `is_active` | `bool` | Whether the subscription is active | Default true; set false on 410 Gone response |

**SQL DDL**:
```sql
CREATE TABLE push_subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    endpoint TEXT NOT NULL UNIQUE,
    p256dh_key TEXT NOT NULL,
    auth_key TEXT NOT NULL,
    user_agent TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMP WITH TIME ZONE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE INDEX idx_push_subscriptions_user_id ON push_subscriptions(user_id);
CREATE INDEX idx_push_subscriptions_active ON push_subscriptions(is_active) WHERE is_active = TRUE;
```

### 6. NotificationPreference (Persistent — database table)

Stores per-user notification opt-in/out choices per FR-015. Controls browser push behavior; Teams DMs are always sent regardless of preference.

| Field | Type | Description | Constraints |
|-------|------|-------------|-------------|
| `id` | `uuid.UUID` | Primary key | Auto-generated |
| `user_id` | `str` | User email | Unique |
| `push_enabled` | `bool` | Whether browser push notifications are enabled | Default false; set true after Notification API permission grant |
| `push_prompted_at` | `datetime \| None` | When the user was last prompted for push permission | Null if never prompted |
| `push_declined` | `bool` | Whether the user explicitly declined | Default false; prevents re-prompting per FR-015 |
| `updated_at` | `datetime` | Last update timestamp | UTC |

**SQL DDL**:
```sql
CREATE TABLE notification_preferences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL UNIQUE,
    push_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    push_prompted_at TIMESTAMP WITH TIME ZONE,
    push_declined BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX idx_notification_preferences_user_id ON notification_preferences(user_id);
```

### 7. ConnectionMetrics (Transient — in-memory, exposed via API)

Aggregated metrics for the System Health Panel (FR-019).

| Field | Type | Description | Constraints |
|-------|------|-------------|-------------|
| `active_connections` | `int` | Current number of active WebSocket + SSE connections | Gauge metric |
| `active_websocket` | `int` | WebSocket connections only | Gauge metric |
| `active_sse` | `int` | SSE connections only | Gauge metric |
| `event_delivery_latency_p95_ms` | `float` | 95th percentile event delivery latency in milliseconds | Rolling 5-minute window |
| `connection_error_rate` | `float` | Connection errors per minute | Rolling 5-minute window |
| `total_events_emitted` | `int` | Total events emitted since server start | Counter metric |
| `total_events_delivered` | `int` | Total events delivered to subscribers | Counter metric |
| `total_events_dropped` | `int` | Events dropped due to full queues | Counter metric |

---

## Existing Entities Modified

### OnboardingSession (Existing — read-only for this feature)

No schema changes. The event bus reads `session.status`, `session.correlation_id`, `session.team`, and `session.email` to route events. The `GET /api/sessions/{id}` endpoint is extended with an optional `since_seq` query parameter for reconnection catch-up — this returns existing data plus a `missed_event_count` integer (computed in-memory, not stored).

### AuditLog (Existing — minor addition)

New action values added for WebSocket lifecycle auditing:
- `ws_connected` — WebSocket connection established
- `ws_disconnected` — WebSocket connection closed
- `ws_auth_failed` — WebSocket authentication failed

These use the existing `AuditLog` schema and table; no DDL changes needed.

---

## Entity Relationships

```
OnboardingSession (existing)
    │
    ├── 1:N → OnboardingEvent (transient, via session_id)
    │           │
    │           └── N:1 → EventBatch (transient, grouped by 500ms window)
    │
    ├── 1:N → AuditLog (existing, extended with ws_* actions)
    │
    └── via user email:
         │
         ├── 1:N → Connection (transient, per browser tab)
         │           │
         │           └── 1:N → Subscription (transient, per topic)
         │
         ├── 1:N → PushSubscription (persistent, per browser)
         │
         └── 1:1 → NotificationPreference (persistent)
```

---

## Event Type Payload Schemas

### state_change
```json
{
  "from_state": "PROVISIONING",
  "to_state": "VERIFICATION",
  "session_id": "uuid",
  "employee_email": "user@company.com",
  "correlation_id": "uuid"
}
```

### task_completed
```json
{
  "task_type": "iam_group_add",
  "target_system": "iam",
  "target_resource": "engineering-team",
  "session_id": "uuid",
  "duration_ms": 1234,
  "correlation_id": "uuid"
}
```

### task_failed
```json
{
  "task_type": "github_repo_access",
  "target_system": "github",
  "target_resource": "org/repo",
  "error": "API rate limit exceeded",
  "retry_count": 2,
  "max_retries": 3,
  "session_id": "uuid",
  "correlation_id": "uuid"
}
```

### checklist_update
```json
{
  "item_id": "uuid",
  "item_name": "GitHub SSH Key Configured",
  "category": "development_tools",
  "new_status": "completed",
  "verified_by": "system",
  "completion_percentage": 75.0,
  "session_id": "uuid"
}
```

### approval_request
```json
{
  "approval_id": "uuid",
  "session_id": "uuid",
  "resource_type": "iam_admin_group",
  "resource_id": "prod-admin",
  "access_level": "admin",
  "approver_email": "manager@company.com",
  "escalation_level": 1,
  "expires_at": "2026-03-26T15:00:00Z"
}
```

### approval_decision
```json
{
  "approval_id": "uuid",
  "session_id": "uuid",
  "decision": "approved",
  "decided_by": "manager@company.com",
  "reason": "Standard access for senior engineer role"
}
```

### escalation
```json
{
  "approval_id": "uuid",
  "session_id": "uuid",
  "resource_type": "iam_admin_group",
  "from_level": 1,
  "to_level": 2,
  "previous_approver_email": "manager@company.com",
  "new_approver_emails": ["skip-level-mgr@company.com", "it-lead@company.com"],
  "time_elapsed_hours": 4.0,
  "sla_breach_reason": "Level 1 approver did not respond within 4-hour SLA"
}
```

### health_change
```json
{
  "component": "iam_api",
  "previous_status": "healthy",
  "new_status": "degraded",
  "circuit_breaker_state": "half_open",
  "details": "3 of 5 failure threshold reached"
}
```

### audit_entry
```json
{
  "audit_id": "uuid",
  "session_id": "uuid",
  "action": "provisioning_grant_completed",
  "actor": "provisioning_agent",
  "target_resource": "github:org/repo",
  "status": "success",
  "correlation_id": "uuid"
}
```

---

## State Transitions

### Connection Lifecycle

```
[new WebSocket request]
    │
    ▼
AUTHENTICATING ──(JWT invalid)──→ REJECTED (close 4001)
    │
    (JWT valid)
    ▼
CONNECTED ──(subscribe msg)──→ CONNECTED (subscriptions updated)
    │          │
    │     (unsubscribe)──→ CONNECTED (subscription removed)
    │
    (network drop / error)
    ▼
DISCONNECTED
    │
    (client reconnects with backoff)
    ▼
AUTHENTICATING → ... (same flow)
```

### Event Delivery Lifecycle

```
[State mutation occurs in SessionManager/ApprovalManager/etc.]
    │
    ▼
EventBus.emit(topic, event)
    │
    ├── Fan-out to matching subscriber queues
    │
    ▼ (per subscriber)
BatchedQueue accumulates events
    │
    ├── 500ms timer fires OR batch size = 20
    │
    ▼
EventBatch sent via WebSocket frame
    │
    ├── (tab focused) → in-browser UI update only
    │
    └── (tab not focused + push enabled) → browser push notification
```

---

## Validation Rules

1. **Subscription topic format**: Must match pattern `^(session:[0-9a-f-]{36}|approvals:[^@]+@[^@]+|system:(health|audit))$`
2. **Sequence numbers**: Must be positive integers, monotonically increasing per session. Gap detection triggers client-side catch-up.
3. **Batch size**: 1–20 events. Batches exceeding 20 events are split into multiple deliveries.
4. **Push subscription endpoint**: Must be a valid HTTPS URL.
5. **JWT expiry**: WebSocket connections with expired JWTs are closed with code 4001 after a 5-minute grace period (allows the client to refresh the token via REST and reconnect).
6. **Queue overflow**: If a subscriber's queue reaches 100 events (slow consumer), oldest events are dropped and a `queue_overflow` warning is logged.

---

## Alembic Migration

**Migration file**: `src/db/migrations/versions/003_add_push_subscriptions_and_notification_preferences.py`

```python
"""Add push_subscriptions and notification_preferences tables

Revision ID: 003_realtime
Revises: <previous_revision>
Create Date: 2026-03-26
"""

def upgrade():
    # push_subscriptions table
    op.create_table(
        'push_subscriptions',
        sa.Column('id', sa.dialects.postgresql.UUID, primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', sa.String(255), nullable=False),
        sa.Column('endpoint', sa.Text, nullable=False, unique=True),
        sa.Column('p256dh_key', sa.Text, nullable=False),
        sa.Column('auth_key', sa.Text, nullable=False),
        sa.Column('user_agent', sa.Text, nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_active', sa.Boolean, nullable=False, server_default=sa.text('TRUE')),
    )
    op.create_index('idx_push_subscriptions_user_id', 'push_subscriptions', ['user_id'])
    op.create_index('idx_push_subscriptions_active', 'push_subscriptions', ['is_active'], postgresql_where=sa.text('is_active = TRUE'))

    # notification_preferences table
    op.create_table(
        'notification_preferences',
        sa.Column('id', sa.dialects.postgresql.UUID, primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', sa.String(255), nullable=False, unique=True),
        sa.Column('push_enabled', sa.Boolean, nullable=False, server_default=sa.text('FALSE')),
        sa.Column('push_prompted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('push_declined', sa.Boolean, nullable=False, server_default=sa.text('FALSE')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('NOW()')),
    )
    op.create_index('idx_notification_preferences_user_id', 'notification_preferences', ['user_id'], unique=True)

def downgrade():
    op.drop_table('notification_preferences')
    op.drop_table('push_subscriptions')
```
