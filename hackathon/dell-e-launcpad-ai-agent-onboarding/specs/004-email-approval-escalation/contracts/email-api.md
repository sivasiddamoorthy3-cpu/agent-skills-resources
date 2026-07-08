# Email Notification API Contract

**Feature**: 004-email-approval-escalation
**Date**: 2026-03-26

This document defines the REST endpoints for the email notification system supporting approval workflow escalations. These endpoints handle email preference management, one-click approval/rejection from email action links, email unsubscribe, and delivery metrics.

---

## New Endpoints

### 1. Update Email Notification Preferences

**`POST /api/email/preferences`**

Update email notification preferences for the authenticated user.

**Headers**:
```
Authorization: Bearer <jwt>
Content-Type: application/json
```

**Request Body**:
```json
{
  "email_enabled": true,
  "email_event_types": {
    "approval_request": true,
    "escalation": true,
    "approval_decision": true,
    "status_update": true,
    "onboarding_summary": true
  },
  "digest_enabled": false,
  "digest_interval_minutes": 60
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `email_enabled` | bool | No | Master toggle for email notifications |
| `email_event_types` | object | No | Per-event-type opt-in/opt-out map. Keys: `approval_request`, `escalation`, `approval_decision`, `status_update`, `onboarding_summary` |
| `email_event_types.*` | bool | No | Whether the user wants emails for this event type |
| `digest_enabled` | bool | No | Enable digest mode (batch emails) instead of immediate delivery |
| `digest_interval_minutes` | int | No | Digest batching interval in minutes. Default: 60. Min: 15, Max: 1440 |

**Response**: `200 OK`
```json
{
  "status": "success",
  "data": {
    "user_id": "user@company.com",
    "email_enabled": true,
    "email_event_types": {
      "approval_request": true,
      "escalation": true,
      "approval_decision": true,
      "status_update": true,
      "onboarding_summary": true
    },
    "digest_enabled": false,
    "digest_interval_minutes": 60,
    "updated_at": "2026-03-26T12:00:00Z"
  }
}
```

**Error Responses**:

| Status | Code | Description |
|--------|------|-------------|
| 400 | `INVALID_EVENT_TYPE` | An unrecognized event type key was provided in `email_event_types` |
| 400 | `INVALID_DIGEST_INTERVAL` | `digest_interval_minutes` is outside the allowed range (15-1440) |
| 401 | `UNAUTHORIZED` | Invalid or expired JWT |

---

### 2. Get Email Notification Preferences

**`GET /api/email/preferences`**

Returns the authenticated user's current email notification preferences.

**Headers**:
```
Authorization: Bearer <jwt>
```

**Response**: `200 OK`
```json
{
  "status": "success",
  "data": {
    "user_id": "user@company.com",
    "email_enabled": true,
    "email_declined": false,
    "email_event_types": null,
    "digest_enabled": false,
    "digest_interval_minutes": 60,
    "updated_at": "2026-03-26T12:00:00Z"
  }
}
```

| Field | Type | Description |
|-------|------|-------------|
| `user_id` | string | Email address of the authenticated user |
| `email_enabled` | bool | Whether email notifications are enabled |
| `email_declined` | bool | Whether the user has explicitly declined email notifications |
| `email_event_types` | object \| null | Per-event-type preferences. `null` when user has not customized (defaults apply per FR-015: all event types enabled) |
| `digest_enabled` | bool | Whether digest mode is active |
| `digest_interval_minutes` | int | Current digest batching interval in minutes |
| `updated_at` | string | ISO 8601 timestamp of last preference update |

**Error Responses**:

| Status | Code | Description |
|--------|------|-------------|
| 401 | `UNAUTHORIZED` | Invalid or expired JWT |

**Notes**:
- When `email_event_types` is `null`, the system defaults to sending emails for all event types (opt-out model, per FR-015).
- This endpoint extends the existing notification preference system alongside push notification preferences from Feature 003.

---

### 3. Process Email Approval/Rejection Action

**`GET /api/approvals/{request_id}/action`**

Process a one-click approval or rejection from an email action link. The signed token is a time-limited token (24-hour expiry) created by `itsdangerous`, encoding the approver identity and request context.

**Query Parameters**:

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `token` | string | Yes | Time-limited signed token (24h expiry) encoding approver identity and request context |
| `action` | string | Yes | Action to take: `approve` or `reject` |

**Response (approve action)**: `200 OK`
```json
{
  "status": "success",
  "data": {
    "request_id": "550e8400-e29b-41d4-a716-446655440000",
    "action": "approve",
    "decided_at": "2026-03-26T12:00:00Z"
  }
}
```

**Notes**: On successful approval, the server also returns an HTML confirmation page suitable for display in the browser. The JSON response is returned when the request includes `Accept: application/json`.

**Response (reject action)**: `200 OK` (HTML)

Returns an HTML page containing a form with:
- Pre-filled context (new hire name, resource, request ID)
- A text area for the rejection reason
- A submit button that POSTs the rejection decision

The form submits to `POST /api/approvals/{request_id}/action` with the rejection reason in the body.

**Error Responses**:

| Status | Code | Description |
|--------|------|-------------|
| 400 | `TOKEN_EXPIRED` | The signed action token has expired (>24 hours) |
| 400 | `TOKEN_INVALID` | The signed token is malformed or has an invalid signature |
| 400 | `INVALID_ACTION` | The `action` parameter is not `approve` or `reject` |
| 409 | `ALREADY_DECIDED` | The approval request has already been resolved |

**Error Response Examples**:

Token expired:
```json
{
  "status": "error",
  "error": {
    "code": "TOKEN_EXPIRED",
    "message": "This action link has expired. Please log in to the portal to complete this action."
  }
}
```

Token invalid:
```json
{
  "status": "error",
  "error": {
    "code": "TOKEN_INVALID",
    "message": "This action link is invalid."
  }
}
```

Already decided:
```json
{
  "status": "error",
  "error": {
    "code": "ALREADY_DECIDED",
    "message": "This approval request has already been resolved.",
    "details": {
      "current_status": "approved",
      "decided_by": "manager@company.com",
      "decided_at": "2026-03-26T10:00:00Z"
    }
  }
}
```

**Notes**:
- This endpoint does NOT require JWT authentication. The signed token serves as proof of identity and authorization.
- Expired tokens redirect the user to the portal login page with the approval context preserved (per FR-005).
- The system validates the current approval status before processing any action (per FR-014). If the request is no longer pending, the action is rejected with `ALREADY_DECIDED`.
- The token encodes: approver email, request ID, action, and creation timestamp.

---

### 4. Submit Rejection Reason

**`POST /api/approvals/{request_id}/action`**

Submit a rejection with a reason (from the rejection form rendered by the GET endpoint).

**Content-Type**: `application/x-www-form-urlencoded` or `application/json`

**Request Body** (JSON):
```json
{
  "token": "signed-token-string",
  "action": "reject",
  "rejection_reason": "The requested access level exceeds what is needed for this role."
}
```

**Request Body** (Form):
```
token=signed-token-string&action=reject&rejection_reason=The+requested+access+level+exceeds+what+is+needed+for+this+role.
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `token` | string | Yes | Same signed token from the email action link |
| `action` | string | Yes | Must be `reject` |
| `rejection_reason` | string | Yes | Free-text reason for rejection. Min: 1 char, Max: 2000 chars |

**Response**: `200 OK`
```json
{
  "status": "success",
  "data": {
    "request_id": "550e8400-e29b-41d4-a716-446655440000",
    "action": "reject",
    "rejection_reason": "The requested access level exceeds what is needed for this role.",
    "decided_at": "2026-03-26T12:00:00Z"
  }
}
```

**Error Responses**: Same as the GET action endpoint (`TOKEN_EXPIRED`, `TOKEN_INVALID`, `ALREADY_DECIDED`), plus:

| Status | Code | Description |
|--------|------|-------------|
| 400 | `MISSING_REASON` | `rejection_reason` is empty or not provided |

---

### 5. Unsubscribe from Email Notifications

**`POST /api/email/unsubscribe`**

Process an unsubscribe request from the action link in email footers. Disables email notifications for the user identified by the signed token.

**Query Parameters**:

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `token` | string | Yes | Signed token encoding the user's email address |

**Response**: `200 OK`
```json
{
  "status": "success",
  "data": {
    "email_enabled": false,
    "message": "You have been unsubscribed from email notifications."
  }
}
```

**Error Responses**:

| Status | Code | Description |
|--------|------|-------------|
| 400 | `TOKEN_EXPIRED` | The unsubscribe token has expired |
| 400 | `TOKEN_INVALID` | The unsubscribe token is malformed or has an invalid signature |

**Notes**:
- This endpoint does NOT require JWT authentication. The signed token serves as proof of identity.
- Per FR-016, every email includes an unsubscribe link pointing to this endpoint.
- Unsubscribing via this link sets `email_enabled = false` for the user. Other notification channels (Teams DM, push) are unaffected.
- The user can re-enable email notifications through the portal preferences page.

---

### 6. Email Delivery Metrics

**`GET /api/email/metrics`**

Returns email delivery operational metrics for the System Health Panel. Requires `admin` role.

**Headers**:
```
Authorization: Bearer <jwt>
```

**Response**: `200 OK`
```json
{
  "status": "success",
  "data": {
    "total_sent_24h": 156,
    "total_failed_24h": 3,
    "total_bounced_24h": 1,
    "total_suppressed_24h": 5,
    "total_queued": 2,
    "total_digest_pending": 8,
    "delivery_rate_percent": 98.1,
    "avg_delivery_time_ms": 1250,
    "circuit_breaker_status": "closed"
  }
}
```

| Field | Type | Description |
|-------|------|-------------|
| `total_sent_24h` | int | Total emails successfully sent in the last 24 hours |
| `total_failed_24h` | int | Total emails that failed permanently (after all retries) in the last 24 hours |
| `total_bounced_24h` | int | Total hard bounces in the last 24 hours |
| `total_suppressed_24h` | int | Total emails suppressed (stale approval status, user opt-out, dry-run) in the last 24 hours |
| `total_queued` | int | Current number of emails in the outbound queue |
| `total_digest_pending` | int | Current number of events pending digest aggregation |
| `delivery_rate_percent` | float | Delivery success rate over the last 24 hours (`sent / (sent + failed + bounced) * 100`) |
| `avg_delivery_time_ms` | float | Average time from event trigger to email delivery confirmation (last 24 hours) |
| `circuit_breaker_status` | string | Current circuit breaker state: `closed` (normal), `open` (tripped, emails paused), `half_open` (testing recovery) |

**Error Responses**:

| Status | Code | Description |
|--------|------|-------------|
| 401 | `UNAUTHORIZED` | Invalid or expired JWT |
| 403 | `FORBIDDEN` | Not an admin user |

**Notes**:
- The circuit breaker opens after 5 consecutive failures within 10 minutes (per spec edge case). When open, the system pauses email delivery for 60 seconds and relies on Teams DM as the primary channel.
- `total_suppressed_24h` counts emails that were queued but discarded before sending because the approval status changed (per FR-014), the user opted out, or the session is in dry-run mode (per FR-009).

---

## Response Envelope

All new REST endpoints follow the existing response envelope convention:

```json
{
  "status": "success" | "error",
  "data": { ... },
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable error description"
  }
}
```

- `data` is present when `status` is `"success"`.
- `error` is present when `status` is `"error"`.
- HTTP status codes follow REST semantics (200 for success, 400 for client errors, 401 for auth errors, 403 for authorization errors, 409 for conflicts).

---

## Authentication Model

| Endpoint | Auth Method | Notes |
|----------|-------------|-------|
| `POST /api/email/preferences` | JWT (Bearer token) | Standard authenticated endpoint |
| `GET /api/email/preferences` | JWT (Bearer token) | Standard authenticated endpoint |
| `GET /api/approvals/{request_id}/action` | Signed token (query param) | No JWT required; token proves identity |
| `POST /api/approvals/{request_id}/action` | Signed token (body/query) | No JWT required; token proves identity |
| `POST /api/email/unsubscribe` | Signed token (query param) | No JWT required; token proves identity |
| `GET /api/email/metrics` | JWT (Bearer token) | Requires `admin` role |

**Signed Token Details**:
- Created using `itsdangerous.URLSafeTimedSerializer`
- Payload: `{ "email": "approver@company.com", "request_id": "uuid", "action": "approve|reject" }`
- Expiry: 24 hours from creation
- Expired tokens display a user-friendly message directing to the portal login page

---

## Rate Limits

| Limit | Value | Scope |
|-------|-------|-------|
| Global email send rate | 10 emails/second | System-wide (FR-017) |
| Email retry attempts | 3 | Per email (FR-007) |
| Circuit breaker threshold | 5 consecutive failures in 10 min | System-wide |
| Circuit breaker cooldown | 60 seconds | System-wide |
| Action token expiry | 24 hours | Per token (FR-005) |
| Delivery SLA | 2 minutes | Per email (FR-006) |

---

## Relationship to Existing APIs

- **Notification Preferences**: The `POST/GET /api/email/preferences` endpoints extend the existing notification preference system from Feature 003 (`GET/PATCH /api/notifications/preferences`). Email preferences are stored alongside push notification preferences.
- **Approval Workflow**: The `GET/POST /api/approvals/{request_id}/action` endpoints interact with the existing approval workflow. Approval/rejection decisions made via email action links follow the same business logic and audit trail as portal-based decisions.
- **Audit Trail**: All email delivery attempts, action link clicks, and preference changes are logged to the existing audit trail (per FR-008).
- **Dry-Run Mode**: Endpoints respect dry-run mode — no emails are sent for dry-run sessions, but the system logs what would have been sent (per FR-009).
