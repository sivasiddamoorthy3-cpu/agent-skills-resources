# REST Events API Contract

**Feature**: 003-realtime-status-updates
**Date**: 2026-03-26

This document defines the REST endpoints added or modified to support real-time status updates. These complement the WebSocket API by providing SSE fallback, push notification management, and connection metrics.

---

## New Endpoints

### 1. SSE Event Stream (Fallback)

**`GET /api/events/stream`**

Server-Sent Events endpoint used as a fallback when WebSocket connections cannot be established (e.g., corporate proxy blocking).

**Headers**:
```
Authorization: Bearer <jwt>
Accept: text/event-stream
```

**Query Parameters**:

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `topics` | string | Yes | Comma-separated topic list (e.g., `session:uuid,approvals:email@co.com`) |
| `last_seq` | int | No | Last seen sequence number for catch-up. Default: 0 |

**Response**: `200 OK`, `Content-Type: text/event-stream`

```
event: connected
data: {"connection_id": "uuid", "server_time": "2026-03-26T14:30:00Z", "missed_events": 0}

event: state_change
id: 42
data: {"id": "uuid", "event_type": "state_change", "session_id": "uuid", "seq": 42, "timestamp": "2026-03-26T14:30:01Z", "correlation_id": "uuid", "actor": "system", "payload": {"from_state": "PROVISIONING", "to_state": "VERIFICATION"}}

event: event_batch
id: 46
data: {"batch_id": "uuid", "first_seq": 43, "last_seq": 46, "events": [...]}
```

**SSE Fields**:
- `event`: Event type name (`connected`, `state_change`, `task_completed`, `event_batch`, etc.)
- `id`: Sequence number (used by browser for `Last-Event-ID` reconnection)
- `data`: JSON-encoded event payload (same schema as WebSocket `event` / `event_batch` messages)
- `retry`: Reconnection interval in ms (sent once on connect: `retry: 5000`)

**Error Responses**:

| Status | Code | Description |
|--------|------|-------------|
| 401 | `UNAUTHORIZED` | Invalid or expired JWT |
| 403 | `FORBIDDEN` | Topic not authorized for this user's role |
| 429 | `TOO_MANY_CONNECTIONS` | Server connection limit exceeded |

**Notes**:
- SSE connections follow the same authorization rules as WebSocket subscriptions.
- Unlike WebSocket, topic selection is fixed at connection time (query params). To change topics, the client must close and reopen the SSE connection.
- Server sends a `:keepalive` comment every 30 seconds to prevent proxy timeouts.

---

### 2. Push Notification Subscription

#### Register Push Subscription

**`POST /api/push/subscribe`**

Register a browser push notification subscription endpoint.

**Headers**:
```
Authorization: Bearer <jwt>
Content-Type: application/json
```

**Request Body**:
```json
{
  "endpoint": "https://fcm.googleapis.com/fcm/send/...",
  "keys": {
    "p256dh": "BNcR...",
    "auth": "tBH..."
  }
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `endpoint` | string | Yes | Push service endpoint URL (from `PushSubscription.endpoint`) |
| `keys.p256dh` | string | Yes | Client public key (from `PushSubscription.getKey('p256dh')`) |
| `keys.auth` | string | Yes | Client auth key (from `PushSubscription.getKey('auth')`) |

**Response**: `201 Created`
```json
{
  "status": "success",
  "data": {
    "subscription_id": "uuid",
    "created_at": "2026-03-26T14:30:00Z"
  }
}
```

**Error Responses**:

| Status | Code | Description |
|--------|------|-------------|
| 400 | `INVALID_ENDPOINT` | Push endpoint URL is not valid HTTPS |
| 401 | `UNAUTHORIZED` | Invalid JWT |
| 409 | `ALREADY_REGISTERED` | Endpoint already registered for this user |

---

#### Unregister Push Subscription

**`DELETE /api/push/subscribe`**

Remove a browser push notification subscription.

**Headers**:
```
Authorization: Bearer <jwt>
Content-Type: application/json
```

**Request Body**:
```json
{
  "endpoint": "https://fcm.googleapis.com/fcm/send/..."
}
```

**Response**: `204 No Content`

---

#### Get VAPID Public Key

**`GET /api/push/vapid-key`**

Returns the server's VAPID public key needed by the browser to register for push notifications.

**Response**: `200 OK`
```json
{
  "status": "success",
  "data": {
    "public_key": "BNcR..."
  }
}
```

**Notes**: This endpoint does not require authentication (the VAPID public key is not a secret).

---

### 3. Notification Preferences

#### Get Notification Preferences

**`GET /api/notifications/preferences`**

Returns the authenticated user's notification preferences.

**Headers**:
```
Authorization: Bearer <jwt>
```

**Response**: `200 OK`
```json
{
  "status": "success",
  "data": {
    "push_enabled": true,
    "push_prompted_at": "2026-03-26T14:00:00Z",
    "push_declined": false
  }
}
```

---

#### Update Notification Preferences

**`PATCH /api/notifications/preferences`**

Update the authenticated user's notification preferences.

**Headers**:
```
Authorization: Bearer <jwt>
Content-Type: application/json
```

**Request Body**:
```json
{
  "push_enabled": true
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `push_enabled` | bool | No | Enable/disable browser push notifications |
| `push_declined` | bool | No | Mark that user explicitly declined push permission |

**Response**: `200 OK`
```json
{
  "status": "success",
  "data": {
    "push_enabled": true,
    "push_prompted_at": "2026-03-26T14:00:00Z",
    "push_declined": false,
    "updated_at": "2026-03-26T14:30:00Z"
  }
}
```

---

### 4. Connection Metrics

**`GET /api/realtime/metrics`**

Returns real-time connection operational metrics for the System Health Panel (FR-019). Requires `admin` role.

**Headers**:
```
Authorization: Bearer <jwt>
```

**Response**: `200 OK`
```json
{
  "status": "success",
  "data": {
    "active_connections": 45,
    "active_websocket": 40,
    "active_sse": 5,
    "event_delivery_latency_p95_ms": 120.5,
    "connection_error_rate": 0.02,
    "total_events_emitted": 15234,
    "total_events_delivered": 14980,
    "total_events_dropped": 3,
    "uptime_seconds": 86400
  }
}
```

**Error Responses**:

| Status | Code | Description |
|--------|------|-------------|
| 401 | `UNAUTHORIZED` | Invalid JWT |
| 403 | `FORBIDDEN` | Not an admin user |

---

## Modified Endpoints

### 5. Get Session Status (Extended)

**`GET /api/sessions/{session_id}`** *(existing endpoint, extended)*

Added optional `since_seq` query parameter for reconnection catch-up.

**New Query Parameter**:

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `since_seq` | int | No | Last seen sequence number. When provided, response includes `missed_event_count`. |

**Extended Response Fields** (added to existing `SessionResponse`):

```json
{
  "id": "uuid",
  "status": "PROVISIONING",
  "employee_id": "EMP001",
  "email": "user@company.com",
  "...existing fields...",
  "realtime": {
    "current_seq": 42,
    "missed_event_count": 5
  }
}
```

The `realtime` field is only present when `since_seq` is provided in the request.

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
- HTTP status codes follow REST semantics (201 for creation, 204 for deletion, 400/401/403/404/409/429 for errors).
