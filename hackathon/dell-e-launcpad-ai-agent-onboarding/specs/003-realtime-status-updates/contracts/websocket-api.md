# WebSocket API Contract

**Feature**: 003-realtime-status-updates
**Endpoint**: `ws://{host}/ws?token={jwt}`
**Protocol**: WebSocket (RFC 6455)
**Date**: 2026-03-26

## Connection

### Handshake

```
GET /ws?token=<jwt>&last_seq=<int> HTTP/1.1
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Version: 13
```

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `token` | string | Yes | JWT access token (same as REST API auth) |
| `last_seq` | int | No | Last seen sequence number for reconnection catch-up. Default: 0 |

### Authentication

- Server validates JWT before calling `websocket.accept()`.
- Invalid/expired token → close with code `4001` (Unauthorized).
- Insufficient role for requested subscriptions → close with code `4003` (Forbidden).
- Server capacity exceeded (>200 connections) → close with code `4029` (Too Many Connections).

### Close Codes

| Code | Meaning | Client Action |
|------|---------|---------------|
| 1000 | Normal closure | None |
| 1001 | Server going away (restart) | Reconnect with backoff |
| 4001 | Unauthorized (invalid/expired JWT) | Refresh token via REST, then reconnect |
| 4003 | Forbidden (insufficient role) | Display error, do not reconnect |
| 4029 | Too many connections | Retry after 30s or fall back to SSE |

---

## Message Protocol

All messages are JSON-encoded. Every message has a `type` field.

### Client → Server Messages

#### 1. `subscribe`

Subscribe to a topic to receive events.

```json
{
  "type": "subscribe",
  "topic": "session:550e8400-e29b-41d4-a716-446655440000",
  "request_id": "abc123"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `type` | `"subscribe"` | Yes | Message type |
| `topic` | string | Yes | Topic to subscribe to |
| `request_id` | string | No | Client-generated ID for correlating ack/error responses |

**Valid topic patterns**:
- `session:{uuid}` — Events for a specific onboarding session
- `approvals:{email}` — Approval events for a specific approver
- `system:health` — System health status changes
- `system:audit` — Audit log entries (admin only)

**Authorization rules**:
- `new_hire` role: Can only subscribe to `session:{their_own_session_id}`
- `manager` role: Can subscribe to `session:{team_member_session_id}` and `approvals:{their_email}`
- `admin` role: Can subscribe to any topic

#### 2. `unsubscribe`

Remove a subscription.

```json
{
  "type": "unsubscribe",
  "topic": "session:550e8400-e29b-41d4-a716-446655440000",
  "request_id": "abc124"
}
```

#### 3. `heartbeat`

Client heartbeat (sent every 30 seconds).

```json
{
  "type": "heartbeat",
  "tab_focused": true,
  "timestamp": "2026-03-26T14:30:00Z"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `tab_focused` | bool | Yes | Whether the browser tab currently has focus (controls push notification suppression) |
| `timestamp` | string | Yes | Client timestamp (ISO 8601) |

---

### Server → Client Messages

#### 1. `connected`

Sent immediately after successful authentication.

```json
{
  "type": "connected",
  "connection_id": "uuid",
  "server_time": "2026-03-26T14:30:00Z",
  "missed_events": 5,
  "max_subscriptions": 10
}
```

| Field | Type | Description |
|-------|------|-------------|
| `connection_id` | string | Server-assigned connection identifier |
| `server_time` | string | Server timestamp for clock sync |
| `missed_events` | int | Number of events missed since `last_seq` (0 on first connect) |
| `max_subscriptions` | int | Maximum number of concurrent subscriptions allowed |

#### 2. `subscribed`

Acknowledgment of a successful subscription.

```json
{
  "type": "subscribed",
  "topic": "session:550e8400-e29b-41d4-a716-446655440000",
  "request_id": "abc123"
}
```

#### 3. `unsubscribed`

Acknowledgment of a successful unsubscription.

```json
{
  "type": "unsubscribed",
  "topic": "session:550e8400-e29b-41d4-a716-446655440000",
  "request_id": "abc124"
}
```

#### 4. `event`

A single event delivery (when no batching window is active).

```json
{
  "type": "event",
  "event": {
    "id": "uuid",
    "event_type": "state_change",
    "session_id": "uuid",
    "seq": 42,
    "timestamp": "2026-03-26T14:30:01Z",
    "correlation_id": "uuid",
    "actor": "system",
    "payload": {
      "from_state": "PROVISIONING",
      "to_state": "VERIFICATION"
    }
  }
}
```

#### 5. `event_batch`

Multiple events batched within a 500ms window.

```json
{
  "type": "event_batch",
  "batch_id": "uuid",
  "first_seq": 10,
  "last_seq": 14,
  "events": [
    {
      "id": "uuid",
      "event_type": "task_completed",
      "session_id": "uuid",
      "seq": 10,
      "timestamp": "2026-03-26T14:30:01.000Z",
      "correlation_id": "uuid",
      "actor": "provisioning_agent",
      "payload": {
        "task_type": "iam_group_add",
        "target_system": "iam",
        "target_resource": "engineering-team",
        "duration_ms": 850
      }
    },
    {
      "id": "uuid",
      "event_type": "task_completed",
      "session_id": "uuid",
      "seq": 11,
      "timestamp": "2026-03-26T14:30:01.200Z",
      "correlation_id": "uuid",
      "actor": "provisioning_agent",
      "payload": {
        "task_type": "github_repo_access",
        "target_system": "github",
        "target_resource": "org/main-repo",
        "duration_ms": 1200
      }
    }
  ]
}
```

#### 6. `error`

Error response to a client message.

```json
{
  "type": "error",
  "code": "FORBIDDEN",
  "message": "You do not have permission to subscribe to this topic",
  "request_id": "abc123"
}
```

| Error Code | Description |
|------------|-------------|
| `INVALID_MESSAGE` | Message is not valid JSON or missing required fields |
| `UNKNOWN_TYPE` | Message `type` is not recognized |
| `INVALID_TOPIC` | Topic format is invalid |
| `FORBIDDEN` | User lacks permission for the requested subscription |
| `MAX_SUBSCRIPTIONS` | Maximum subscription count (10) exceeded |
| `INTERNAL_ERROR` | Unexpected server error |

#### 7. `heartbeat_ack`

Server acknowledgment of client heartbeat.

```json
{
  "type": "heartbeat_ack",
  "server_time": "2026-03-26T14:30:30Z"
}
```

---

## Reconnection Protocol

### Client Behavior

1. On WebSocket `close` or `error` event:
   - If close code is `4001` (Unauthorized): refresh JWT via REST, then reconnect.
   - If close code is `4003` (Forbidden): display error, do NOT reconnect.
   - Otherwise: reconnect with exponential backoff.

2. Backoff schedule: 1s → 2s → 4s → 8s → 16s → 30s (max). Add ±500ms jitter.

3. On reconnect:
   - Pass `last_seq` query parameter (stored in Zustand).
   - Server responds with `connected` message containing `missed_events` count.
   - Client fetches current state via REST (`GET /api/sessions/{id}`).
   - Client displays toast: "N updates while you were offline".
   - Client re-sends all previous `subscribe` messages.

4. If 5 consecutive reconnection attempts fail: fall back to SSE. If SSE also fails: fall back to polling.

### Server Behavior

1. On disconnect: remove connection from ConnectionManager, clean up subscriptions, log `ws_disconnected` audit entry.
2. On reconnect with `last_seq`: compute `missed_events = current_seq - last_seq` and include in `connected` message.
3. Heartbeat timeout: if no client heartbeat received for 90 seconds, server closes the connection with code `1001`.

---

## Rate Limits

| Limit | Value | Scope |
|-------|-------|-------|
| Max connections per server | 200 | Global |
| Max connections per user | 5 | Per user (email) |
| Max subscriptions per connection | 10 | Per connection |
| Max client messages per second | 10 | Per connection |
| Heartbeat interval | 30s | Per connection |
| Heartbeat timeout | 90s | Per connection |
| Batch window | 500ms | Per subscriber |
| Max batch size | 20 events | Per delivery |

---

## Example Session: New Hire Onboarding

```
Client                                    Server
  │                                          │
  │──── GET /ws?token=xxx&last_seq=0 ───────→│
  │                                          │
  │←──── { type: "connected",               │
  │        connection_id: "...",             │
  │        missed_events: 0 }               │
  │                                          │
  │──── { type: "subscribe",                │
  │       topic: "session:abc-123" } ───────→│
  │                                          │
  │←──── { type: "subscribed",              │
  │        topic: "session:abc-123" }       │
  │                                          │
  │        ... provisioning begins ...       │
  │                                          │
  │←──── { type: "event",                   │
  │        event: { event_type:             │
  │          "state_change", seq: 1,        │
  │          payload: { from: "PROFILING",  │
  │            to: "POLICY_LOOKUP" }}}      │
  │                                          │
  │←──── { type: "event_batch",             │
  │        events: [                         │
  │          { event_type: "task_completed", │
  │            seq: 5, ... },               │
  │          { event_type: "task_completed", │
  │            seq: 6, ... }                │
  │        ]}                                │
  │                                          │
  │──── { type: "heartbeat",                │
  │       tab_focused: true } ──────────────→│
  │                                          │
  │←──── { type: "heartbeat_ack" }          │
  │                                          │
  │   ... network drops ...                  │
  │                                          │
  │──── GET /ws?token=xxx&last_seq=6 ───────→│
  │                                          │
  │←──── { type: "connected",               │
  │        missed_events: 3 }               │
  │                                          │
  │──── GET /api/sessions/abc-123 ──────────→│ (REST catch-up)
  │                                          │
  │──── { type: "subscribe",                │
  │       topic: "session:abc-123" } ───────→│
  │                                          │
```
