# Data Model: Email Notification System for Approval Workflow Escalations

**Feature Branch**: `004-email-approval-escalation`
**Date**: 2026-03-26
**Status**: Draft

## Overview

The data model adds 2 new persistent database tables (`email_notifications`, `email_delivery_log`), extends 1 existing table (`notification_preferences`), and defines 1 file-based entity (`EmailTemplate`). All persistent entities use PostgreSQL with asyncpg access and Pydantic model definitions. The email notification system operates as a fire-and-forget parallel channel alongside the existing Teams DM notifications, with its own queue, retry, and audit infrastructure.

---

## 1. New Entities

### 1.1 EmailNotification (Persistent — database table)

**Table**: `email_notifications`
**Purpose**: Represents a single outbound email queued for delivery. Each row tracks the full lifecycle of an email from creation through delivery or terminal failure. Supports idempotency to prevent duplicate sends and includes all rendered content for auditability.

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `id` | UUID | PRIMARY KEY, DEFAULT uuid_generate_v4() | Unique notification identifier |
| `idempotency_key` | VARCHAR(255) | UNIQUE, NOT NULL | Deduplication key. Format: `{approval_request_id}:{event_type}:{escalation_level}` |
| `recipient_email` | VARCHAR(255) | NOT NULL | Recipient email address |
| `subject` | TEXT | NOT NULL | Rendered email subject line |
| `body_html` | TEXT | NOT NULL | Rendered HTML email body |
| `body_text` | TEXT | NOT NULL | Rendered plain-text email body |
| `template_id` | VARCHAR(50) | NOT NULL | Template identifier used to render (e.g., `approval_request`, `escalation_l2`) |
| `event_type` | VARCHAR(30) | NOT NULL | One of: `approval_request`, `approval_decision`, `escalation`, `expiration`, `status_update`, `onboarding_summary` |
| `approval_request_id` | UUID | FOREIGN KEY → approval_requests(id), NULLABLE | Associated approval request (NULL for session-level emails like onboarding_summary) |
| `session_id` | UUID | FOREIGN KEY → onboarding_sessions(id), NULLABLE | Associated onboarding session |
| `status` | VARCHAR(20) | NOT NULL, DEFAULT 'queued' | Delivery state. One of: `queued`, `sending`, `sent`, `failed`, `bounced`, `suppressed`, `digest_pending` |
| `retry_count` | INTEGER | DEFAULT 0 | Number of delivery attempts made so far |
| `max_retries` | INTEGER | DEFAULT 3 | Maximum retry attempts before marking as permanently failed (FR-007) |
| `scheduled_at` | TIMESTAMP | DEFAULT NOW() | When to send. For digest mode, this is the digest window end time |
| `sent_at` | TIMESTAMP | NULLABLE | Timestamp when successfully delivered to SMTP relay |
| `created_at` | TIMESTAMP | DEFAULT NOW() | Record creation time |
| `correlation_id` | UUID | NOT NULL | Distributed tracing correlation ID (matches session or approval correlation_id) |

**Validation Rules**:
- `idempotency_key` MUST be unique — duplicate inserts are rejected at the DB constraint level
- `retry_count` MUST NOT exceed `max_retries`
- `recipient_email` MUST match standard email format (validated at Pydantic model level)
- `event_type` MUST be one of the 6 allowed values
- `status` transitions MUST follow the state machine defined in Section 3
- `sent_at` MUST be NULL when `status` is not `sent`

**Pydantic Model**: `src/db/models.py::EmailNotification`

---

### 1.2 EmailDeliveryLog (Persistent — database table)

**Table**: `email_delivery_log`
**Purpose**: Record of each delivery attempt for audit compliance and retry logic. One row per SMTP send attempt. Retention period matches the existing audit log retention policy (FR-018).

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `id` | SERIAL | PRIMARY KEY | Auto-incrementing identifier |
| `notification_id` | UUID | FOREIGN KEY → email_notifications(id), NOT NULL | Parent email notification |
| `attempt_number` | INTEGER | NOT NULL | 1-based attempt counter (1 = first attempt, 2 = first retry, etc.) |
| `status` | VARCHAR(20) | NOT NULL | Attempt outcome. One of: `sent`, `failed`, `bounced_hard`, `bounced_soft` |
| `smtp_response_code` | INTEGER | NULLABLE | SMTP response code (e.g., 250 = success, 451 = temp failure, 550 = permanent failure) |
| `error_message` | TEXT | NULLABLE | Error details if the attempt failed |
| `created_at` | TIMESTAMP | DEFAULT NOW() | Attempt timestamp |

**Validation Rules**:
- `attempt_number` MUST be >= 1
- `attempt_number` MUST NOT exceed `max_retries + 1` of the parent `email_notifications` row
- `smtp_response_code` SHOULD be set for all non-network-error failures
- Records are append-only (no UPDATE, no DELETE) — consistent with audit log immutability

**Pydantic Model**: `src/db/models.py::EmailDeliveryLog`

---

### 1.3 EmailTemplate (Not a DB table — file-based)

**Storage**: Templates stored as files in `/prompts/email/` directory. Each template consists of a subject pattern and body layout with Jinja2-style placeholders. Not a database entity — loaded from disk at application startup and cached in memory.

**Templates**:

| Template ID | File | Trigger Event | Description |
|-------------|------|---------------|-------------|
| `approval_request` | `approval_request.html` | New approval request created | Sent to the assigned approver with full request context and action links (FR-001) |
| `escalation_l2` | `escalation_l2.html` | Escalation to Level 2 | Sent to skip-level manager / IT lead with escalation context (FR-002) |
| `escalation_l3` | `escalation_l3.html` | Escalation to Level 3 | Sent to IT Security with high-urgency formatting and full escalation timeline (FR-002) |
| `expiration` | `expiration.html` | Approval request expired | Sent to all relevant parties when request expires after all escalation levels (FR-003) |
| `approval_approved` | `approval_approved.html` | Approval decision: approved | Sent to new hire confirming their resource was approved (FR-004) |
| `approval_rejected` | `approval_rejected.html` | Approval decision: rejected | Sent to new hire with rejection reason (FR-004) |
| `status_pending` | `status_pending.html` | Approval request submitted | Sent to new hire informing them onboarding is paused pending approval (FR-004) |
| `onboarding_summary` | `onboarding_summary.html` | Session completed | Sent to new hire with full provisioning summary and getting-started links (FR-004) |
| `digest_summary` | `digest_summary.html` | Digest batch fires | Consolidates multiple events into a single summary email (FR-012) |

**Template Data Contract**: Each template receives a context dictionary containing:
- Common fields: `recipient_name`, `recipient_email`, `unsubscribe_url`, `portal_url`, `timestamp`
- Approval-specific: `new_hire_name`, `new_hire_email`, `new_hire_role`, `business_unit`, `resource_type`, `resource_id`, `access_level`, `justification`, `sla_deadline`, `approve_url`, `reject_url`
- Escalation-specific: `escalation_level`, `time_pending_hours`, `previous_approver`, `escalation_history`
- Digest-specific: `events[]` (array of event summaries), `event_count`, `digest_period`

---

## 2. Existing Entities Modified

### 2.1 notification_preferences (Existing — extended with email columns)

**Table**: `notification_preferences`
**Change**: Add 5 new columns for email notification preferences. The existing push notification columns (`push_enabled`, `push_prompted_at`, `push_declined`) remain unchanged.

| New Field | Type | Default | Description |
|-----------|------|---------|-------------|
| `email_enabled` | BOOLEAN | TRUE | Master email notification toggle. When FALSE, no emails are sent regardless of per-event settings (FR-011) |
| `email_declined` | BOOLEAN | FALSE | User explicitly declined email notifications. Prevents re-prompting (mirrors `push_declined` behavior) |
| `email_event_types` | JSONB | NULL | Per-event-type opt-in/out map. Format: `{"approval_request": true, "escalation": true, "expiration": true, ...}`. NULL = all event types enabled (opt-out model per FR-015) |
| `email_digest_enabled` | BOOLEAN | FALSE | Digest mode toggle. When TRUE, emails are batched instead of sent immediately (FR-012) |
| `email_digest_interval_minutes` | INTEGER | 60 | Digest batch interval in minutes. Minimum 15, maximum 1440 (24 hours). Default 1 hour |

**Validation Rules**:
- `email_digest_interval_minutes` MUST be >= 15 and <= 1440 (15 minutes to 24 hours)
- `email_event_types` keys MUST be valid event type values: `approval_request`, `approval_decision`, `escalation`, `expiration`, `status_update`, `onboarding_summary`
- When `email_enabled` is FALSE, all email sending is suppressed regardless of `email_event_types`
- When `email_event_types` is NULL, the system defaults to all event types enabled (FR-015: opt-out model)

**Pydantic Model**: `src/db/models.py::NotificationPreference` (extended with new fields)

---

### 2.2 audit_log (Existing — new action values only)

**Table**: `audit_log`
**Change**: No schema changes. New `action` values added for email lifecycle auditing:

| New Action Value | Description |
|-----------------|-------------|
| `email_queued` | Email notification created and queued for delivery |
| `email_sent` | Email successfully delivered to SMTP relay |
| `email_failed` | Email delivery attempt failed |
| `email_bounced` | Email bounced (hard or soft) |
| `email_suppressed` | Email suppressed because approval status changed (FR-014) |
| `email_digest_batched` | Email added to digest batch instead of immediate delivery |

These use the existing `audit_log` schema and table; no DDL changes needed.

---

## Entity Relationships

```
approval_requests (existing)
    │
    └── 1:N → email_notifications (via approval_request_id)
                │
                └── 1:N → email_delivery_log (via notification_id)

onboarding_sessions (existing)
    │
    └── 1:N → email_notifications (via session_id)

notification_preferences (existing, extended)
    │
    └── 1:1 → user email preferences (email_enabled, email_event_types, etc.)

EmailTemplate (file-based, in /prompts/email/)
    │
    └── referenced by → email_notifications.template_id
```

---

## 3. State Transitions

### EmailNotification Status

```
                                    ┌─────────────────────────────────────────┐
                                    │                                         │
[email created] ──→ queued ──→ sending ──→ sent                              │
                      │           │                                           │
                      │           ├──→ failed ──(retry_count < max_retries)──→┘
                      │           │              (back to queued)
                      │           │
                      │           └──→ bounced ──(hard bounce: terminal)
                      │                         (soft bounce: retry → queued)
                      │
                      ├──→ suppressed (approval status changed before send, FR-014)
                      │
                      └──→ digest_pending ──(digest batch fires)──→ sending ──→ sent
                                                                       │
                                                                       └──→ failed / bounced
```

**Transition Rules**:
- `queued → sending`: Queue consumer picks up the email for delivery
- `sending → sent`: SMTP relay accepts the message (response code 250)
- `sending → failed`: SMTP error or network failure; if `retry_count < max_retries`, transition back to `queued` with incremented `retry_count` and exponential backoff
- `sending → bounced`: SMTP bounce response; hard bounce (5xx) is terminal, soft bounce (4xx) retries like `failed`
- `queued → suppressed`: Pre-send check finds the approval request is no longer `pending` (FR-014)
- `queued → digest_pending`: User has `email_digest_enabled = TRUE` in their preferences
- `digest_pending → sending`: Digest batch window closes and consolidated email is sent

---

## 4. Indexes

| Index Name | Table | Columns / Expression | Type | Purpose |
|------------|-------|---------------------|------|---------|
| `idx_email_notifications_idempotency` | `email_notifications` | `idempotency_key` | UNIQUE | Enforce idempotency — prevent duplicate emails for the same event |
| `idx_email_notifications_status_scheduled` | `email_notifications` | `status, scheduled_at` WHERE `status IN ('queued', 'digest_pending')` | Partial | Queue consumer query — efficiently find emails ready to send |
| `idx_email_notifications_approval_request` | `email_notifications` | `approval_request_id` | B-tree | Suppression check — find queued emails for a given approval request (FR-014) |
| `idx_email_notifications_session` | `email_notifications` | `session_id` | B-tree | Session-level email queries (e.g., onboarding summary lookup) |
| `idx_email_delivery_log_notification` | `email_delivery_log` | `notification_id` | B-tree | Attempt history lookup — retrieve all delivery attempts for a notification |

---

## 5. Validation Rules

### Database-Level Constraints

1. **Idempotency**: `idempotency_key` MUST be unique — duplicate inserts are rejected by the UNIQUE constraint. The application layer catches the unique violation and treats it as a no-op (idempotent behavior).

2. **Retry bounds**: `retry_count` MUST NOT exceed `max_retries`. Enforced at the application layer before incrementing; the queue consumer skips notifications where `retry_count >= max_retries`.

3. **Digest interval range**: `email_digest_interval_minutes` MUST be >= 15 and <= 1440 (15 minutes to 24 hours). Enforced at the Pydantic model level with `Field(ge=15, le=1440)`.

4. **Email format**: `recipient_email` MUST match standard email format (`^[^@]+@[^@]+\.[^@]+$`). Enforced at the Pydantic model level with `EmailStr` type.

5. **Status transitions**: All `status` changes MUST follow the state machine defined in Section 3. Enforced at the application layer in the email queue consumer service.

### Application-Level Invariants

6. **Fire-and-forget**: Email delivery failures MUST NOT block or affect the core approval workflow, escalation processing, or onboarding pipeline (FR-010). All email operations are async and decoupled.

7. **Pre-send suppression**: Before sending any queued email, the system MUST check whether the associated approval request is still in `pending` status. If not, the email is marked `suppressed` (FR-014).

8. **Rate limiting**: Global email sending rate MUST NOT exceed 10 emails/second (FR-017). Enforced by the queue consumer's token bucket rate limiter.

9. **Circuit breaker**: After 5 consecutive SMTP failures within 10 minutes, the circuit breaker opens and email delivery is paused for 60 seconds (FR-013). During this period, emails remain in `queued` status.

10. **Dry-run suppression**: No emails are sent for sessions where `onboarding_sessions.dry_run = TRUE` (FR-009). The email service checks this flag before queuing.

---

## 6. Migration SQL

**Migration file**: `src/db/migrations/005_email_notifications.sql`

```sql
-- Migration 005: Email notification tables for Feature 004
-- Email approval escalation notification system
--
-- New tables:
--   - email_notifications: Outbound email queue with lifecycle tracking
--   - email_delivery_log: Per-attempt delivery audit log
--
-- Modified tables:
--   - notification_preferences: Add email preference columns

-- ============================================================================
-- Table: email_notifications
-- ============================================================================

CREATE TABLE email_notifications (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    idempotency_key VARCHAR(255) UNIQUE NOT NULL,
    recipient_email VARCHAR(255) NOT NULL,
    subject TEXT NOT NULL,
    body_html TEXT NOT NULL,
    body_text TEXT NOT NULL,
    template_id VARCHAR(50) NOT NULL,
    event_type VARCHAR(30) NOT NULL,
    approval_request_id UUID REFERENCES approval_requests(id),
    session_id UUID REFERENCES onboarding_sessions(id),
    status VARCHAR(20) NOT NULL DEFAULT 'queued',
    retry_count INTEGER DEFAULT 0,
    max_retries INTEGER DEFAULT 3,
    scheduled_at TIMESTAMP DEFAULT NOW(),
    sent_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW(),
    correlation_id UUID NOT NULL
);

-- ============================================================================
-- Table: email_delivery_log
-- ============================================================================

CREATE TABLE email_delivery_log (
    id SERIAL PRIMARY KEY,
    notification_id UUID NOT NULL REFERENCES email_notifications(id),
    attempt_number INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL,
    smtp_response_code INTEGER,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================================================
-- Alter: notification_preferences (add email preference columns)
-- ============================================================================

ALTER TABLE notification_preferences
    ADD COLUMN email_enabled BOOLEAN DEFAULT TRUE,
    ADD COLUMN email_declined BOOLEAN DEFAULT FALSE,
    ADD COLUMN email_event_types JSONB,
    ADD COLUMN email_digest_enabled BOOLEAN DEFAULT FALSE,
    ADD COLUMN email_digest_interval_minutes INTEGER DEFAULT 60;

-- ============================================================================
-- Indexes
-- ============================================================================

-- Idempotency enforcement (also created by UNIQUE constraint, but explicit for clarity)
CREATE UNIQUE INDEX idx_email_notifications_idempotency
    ON email_notifications(idempotency_key);

-- Queue consumer: find emails ready to send
CREATE INDEX idx_email_notifications_status_scheduled
    ON email_notifications(status, scheduled_at)
    WHERE status IN ('queued', 'digest_pending');

-- Suppression check: find queued emails for a given approval request
CREATE INDEX idx_email_notifications_approval_request
    ON email_notifications(approval_request_id);

-- Session-level queries
CREATE INDEX idx_email_notifications_session
    ON email_notifications(session_id);

-- Delivery attempt history
CREATE INDEX idx_email_delivery_log_notification
    ON email_delivery_log(notification_id);
```

---

## Rollback SQL

```sql
-- Rollback Migration 005

DROP INDEX IF EXISTS idx_email_delivery_log_notification;
DROP INDEX IF EXISTS idx_email_notifications_session;
DROP INDEX IF EXISTS idx_email_notifications_approval_request;
DROP INDEX IF EXISTS idx_email_notifications_status_scheduled;
DROP INDEX IF EXISTS idx_email_notifications_idempotency;

ALTER TABLE notification_preferences
    DROP COLUMN IF EXISTS email_digest_interval_minutes,
    DROP COLUMN IF EXISTS email_digest_enabled,
    DROP COLUMN IF EXISTS email_event_types,
    DROP COLUMN IF EXISTS email_declined,
    DROP COLUMN IF EXISTS email_enabled;

DROP TABLE IF EXISTS email_delivery_log;
DROP TABLE IF EXISTS email_notifications;
```
