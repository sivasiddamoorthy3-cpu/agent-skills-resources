# Research: Real-Time Onboarding Status Updates

**Feature**: 003-realtime-status-updates
**Date**: 2026-03-26
**Status**: Complete

## Research Tasks

### R-001: WebSocket vs SSE for Primary Real-Time Channel

**Decision**: WebSocket as primary channel; SSE as fallback.

**Rationale**:
- FastAPI has native WebSocket support via Starlette (`fastapi.WebSocket`). No additional dependencies needed.
- WebSocket provides bidirectional communication — needed for the subscription protocol (client sends `subscribe`/`unsubscribe` messages to change which events it receives without reconnecting).
- SSE is unidirectional (server → client only) and requires a separate mechanism for subscription changes (query params or REST calls).
- The spec requires connection status visibility (FR-013) and automatic reconnection (FR-008), both of which are better served by a stateful WebSocket connection where the server can track connection health.
- SSE is simpler and works through more proxies, making it the right fallback (FR-010).

**Alternatives considered**:
1. **SSE-only**: Simpler, but lacks bidirectional subscription management. Client would need to close/reopen SSE connections to change subscriptions. Rejected because managers need to switch between team view and approval view without reconnecting.
2. **Long polling**: Most compatible but highest latency and server load. Rejected because it doesn't meet the 2-second delivery target under load.
3. **Socket.IO**: Adds a large dependency (~300 KB client bundle) and has its own protocol overhead. The project already uses plain `fetch` (no Axios), so a lightweight native WebSocket client is more consistent.
4. **GraphQL subscriptions**: Would require introducing Apollo/Relay on the frontend and graphql-ws on the backend. Massive scope increase for this feature. Rejected.

---

### R-002: In-Process Event Bus Architecture

**Decision**: Custom `asyncio`-based event bus using `asyncio.Queue` per subscriber, with topic-based routing.

**Rationale**:
- At the target scale (200 concurrent connections), an in-process bus is sufficient. External brokers (Redis Pub/Sub, RabbitMQ) add operational complexity, a new dependency, and network latency — all unnecessary at this scale.
- `asyncio.Queue` is the natural primitive for async Python producer/consumer patterns. Each subscriber gets its own queue; the bus fans out events to all matching queues.
- Topic format: `session:{session_id}`, `approvals:{approver_email}`, `system:health`, `system:audit`. Subscriptions match on topic prefix.
- Memory per subscriber: ~64 bytes per queue + ~1 KB per buffered event. At 200 connections with 10 buffered events each: ~200 KB total. Well within the 512 MB container limit.

**Alternatives considered**:
1. **Redis Pub/Sub**: Production-proven, supports horizontal scaling. Rejected for now — adds a new infrastructure dependency (Redis container), and the spec assumes single-instance deployment. The event bus interface is designed so Redis can be swapped in later without changing consumers.
2. **Python `asyncio.Event` + shared list**: Simpler but doesn't support per-subscriber buffering or topic filtering. Rejected because we need role-scoped subscriptions.
3. **Third-party library (broadcaster, python-socketio)**: `broadcaster` supports Redis/Kafka backends but is unmaintained (last commit 2023). `python-socketio` is well-maintained but brings its own protocol (Socket.IO) which conflicts with our plain WebSocket decision. Rejected.

**Design**:
```mermaid
classDiagram
    class EventBus {
        -_subscribers : dict~str, list~Queue~~
        +emit(topic, event)
        +subscribe(topic) AsyncIterator~Event~
        +unsubscribe(topic, queue)
        -_batch_loop()
    }
    note for EventBus "_subscribers: topic → subscriber queues mapping
    emit(): fan-out to all matching queues
    _batch_loop(): 500ms batching per queue"
```

---

### R-003: Server-Side 500ms Event Batching

**Decision**: Per-subscriber batching with a 500ms window using `asyncio.wait_for` on the subscriber queue.

**Rationale**:
- FR-018 requires batching events within a 500ms window for the same subscription. This prevents UI thrashing during rapid provisioning (e.g., 10 grants provisioned in quick succession).
- Implementation: each subscriber has a `BatchedQueue` wrapper that accumulates events for up to 500ms or until a maximum batch size (20 events) is reached, whichever comes first.
- The batch is delivered as a single WebSocket frame containing an array of events, preserving sequence order.
- During quiet periods (>500ms between events), single events are delivered immediately (the batch window starts on the first event arrival).

**Alternatives considered**:
1. **Client-side batching**: Shift batching to the React frontend using `requestAnimationFrame` or `setTimeout`. Rejected because it increases bandwidth (individual events still sent over the wire) and violates FR-018's explicit requirement for server-side batching.
2. **Fixed-interval flush (e.g., every 500ms regardless)**: Simpler but adds artificial latency even when only one event arrives. Rejected because it would degrade perceived responsiveness during normal operation.
3. **Debouncing**: Wait 500ms after the *last* event before sending. Rejected because continuous provisioning could delay delivery indefinitely.

---

### R-004: Reconnection and Catch-Up Protocol

**Decision**: Client-side reconnection with exponential backoff; server-side catch-up via REST endpoint returning current state + missed event count.

**Rationale**:
- FR-008 requires automatic reconnection without user action. FR-009 requires instant catch-up (jump to current state, not replay).
- **Reconnection**: The WebSocket client implements exponential backoff (1s, 2s, 4s, 8s, max 30s) with jitter. On each attempt, it sends the JWT and last-seen sequence number.
- **Catch-up**: On reconnection, the client calls `GET /api/sessions/{id}?since_seq={last_seq}` (existing endpoint, extended with `since_seq` param). The server returns the current state and a `missed_event_count` field. The client updates its UI to the current state and displays a toast: "N updates while you were offline."
- No event replay — the spec explicitly forbids sequential replay of missed events (FR-009). The client simply refreshes its data from REST and shows the missed count.

**Alternatives considered**:
1. **Server-side event log with replay**: Store events in a database table and replay from the last sequence number. Rejected because FR-009 explicitly says "No sequential replay of missed events" and this adds write load + storage for transient data.
2. **Redis Streams**: Durable event log with consumer group support. Rejected — same as above, plus adds Redis dependency.
3. **Client polls on reconnect without count**: Simpler but doesn't satisfy the UX requirement for showing "N updates while you were offline."

**Sequence number tracking**:
- Server maintains a monotonically increasing `AtomicInt64` per session (in-memory, reset on server restart).
- Each event carries `seq: int` in its payload.
- Client stores `last_seq` in the Zustand session store.
- On reconnect, client sends `last_seq` in the WebSocket handshake query param. Server responds with `missed_count = current_seq - last_seq`.

---

### R-005: Web Push Notification Integration

**Decision**: Use the Web Push API (VAPID protocol) via the `pywebpush` library on the backend, with the Notifications API on the frontend.

**Rationale**:
- FR-014 requires browser push notifications for key events when the tab is not focused. FR-015 requires a permission prompt on first visit.
- The Web Push API (W3C standard) is supported in all target browsers (Chrome 50+, Firefox 44+, Edge 17+, Safari 16+). It works even when the tab is closed (via service worker).
- **Backend**: `pywebpush` library (~50 KB, well-maintained) handles VAPID key generation and push message encryption. New dependency: `pywebpush>=2.0.0`.
- **Frontend**: Service worker registers for push events. `Notification.requestPermission()` called on first visit per FR-015. Permission state stored in `localStorage` to avoid re-prompting.
- **Deduplication (FR-017)**: When the WebSocket connection is active and the tab is focused (`document.hasFocus()`), push notifications are suppressed. The server tracks each client's `tab_focused` state (sent via WebSocket heartbeat). Push is only sent when `tab_focused = false`.

**Alternatives considered**:
1. **No push notifications (WebSocket only)**: Simpler but fails FR-014. Users who switch tabs during 15-30 minute provisioning would miss the completion event.
2. **Firebase Cloud Messaging (FCM)**: Google's push service. Works well but adds a Google dependency and requires a Firebase project. Rejected for vendor neutrality.
3. **Teams-only notifications**: Already implemented for key events. But Teams DMs require the Teams app to be open; browser push notifications are more immediate. Both channels serve different purposes per FR-017.

**VAPID key management**:
- Generate VAPID key pair during initial setup, store in environment variables (`VAPID_PRIVATE_KEY`, `VAPID_PUBLIC_KEY`, `VAPID_CONTACT_EMAIL`).
- Public key exposed via `GET /api/push/vapid-key` endpoint for the frontend service worker.
- Push subscriptions stored in a new `push_subscriptions` database table (user_id, endpoint, keys, created_at, expires_at).

---

### R-006: Memory and Connection Capacity

**Decision**: In-process event bus with 200-connection target fits within the 512 MB container memory budget.

**Rationale**:
- **Per-WebSocket memory**: Uvicorn/Starlette allocates ~10 KB per WebSocket connection (socket buffers + protocol state). At 200 connections: ~2 MB.
- **Per-subscriber queue**: `asyncio.Queue` with max 100 buffered events at ~1 KB each = 100 KB per subscriber. At 200 subscribers: ~20 MB.
- **Event bus routing table**: Dict of topics → subscriber sets. At 200 sessions with 3 subscribers each: negligible (<1 KB).
- **Batching buffers**: 500ms worth of events per subscriber. At peak (10 events/sec during bulk provisioning): 5 events × 1 KB × 200 = ~1 MB.
- **Total overhead**: ~23 MB for the real-time subsystem. Current baseline memory usage is ~150-200 MB (FastAPI + asyncpg pool + CrewAI + OpenAI client). Total: ~225 MB, well within 512 MB.
- **Connection limit configuration**: Uvicorn `--limit-max-requests` and a custom `MAX_WS_CONNECTIONS=200` setting to reject connections beyond the limit with a 503 status.

**Alternatives considered**:
1. **External message broker (Redis)**: Offloads pub/sub memory to Redis but adds 50-100 MB for the Redis container itself plus network overhead. Net negative at this scale.
2. **Lower connection limit (50)**: Reduces memory further but the spec requires 200 (SC-002).

---

### R-007: FastAPI WebSocket Authentication Pattern

**Decision**: JWT token passed as query parameter during WebSocket handshake, validated before `accept()`.

**Rationale**:
- WebSocket connections cannot use HTTP `Authorization` headers in the browser's `new WebSocket()` API. The standard patterns are: (1) query parameter, (2) first-message auth, (3) cookie-based.
- Query parameter (`/ws?token=<jwt>`) is the most common pattern and is used by major platforms (Slack, Discord). The token is validated server-side before calling `websocket.accept()`. If invalid, the server closes with code 4001 (unauthorized).
- The project already uses JWT (python-jose) for REST endpoint auth. The same token validation logic is reused.
- TLS (required in production) encrypts the query string, mitigating the token-in-URL concern.

**Alternatives considered**:
1. **Cookie-based auth**: Works well but the project uses token-based auth (no cookies set currently). Adding cookie support would require changes to the auth middleware. Rejected for consistency.
2. **First-message auth**: Client sends a `{"type": "auth", "token": "..."}` message after connection. This means the connection is accepted before authentication, briefly allowing unauthenticated connections. Rejected for security.
3. **Sec-WebSocket-Protocol header**: Some implementations pass the token as a subprotocol. Non-standard and poorly supported. Rejected.

---

### R-008: Event Emission Hook Strategy

**Decision**: Inject event bus into `SessionManager`, `ApprovalManager`, `AuditLogger`, and `OnboardingCrew` via constructor dependency injection. Emit events after successful state mutations.

**Rationale**:
- The codebase already uses constructor injection (e.g., `SessionManager.__init__(sessions, audit_logger, ...)`). Adding `event_bus: EventBus` follows the existing pattern.
- Events are emitted *after* the state change is persisted (post-commit), not before. This ensures events are never emitted for failed operations.
- The event bus `emit()` is fire-and-forget (no await on subscriber delivery). If the bus is unavailable, the state change still succeeds — real-time updates are best-effort, and the polling fallback provides consistency.

**Emission points** (from codebase analysis):
1. `SessionManager.transition()` → `session_state_changed` (after `update_status` + audit log)
2. `OnboardingCrew.run_onboarding()` → `task_completed` / `task_failed` (after each grant provision)
3. `ApprovalManager.approve()` / `reject()` → `approval_decision` (after status update)
4. `ApprovalManager.escalate()` → `escalation` (after escalation_level update + new approver assignment)
5. `AuditLogger.log()` → `audit_entry_created` (after repo persist)
6. `ChecklistVerifier.verify()` → `checklist_updated` (after item status change)
7. Health check endpoint → `health_changed` (when status transitions)

---

### R-009: Frontend WebSocket Client Design

**Decision**: Lightweight custom WebSocket client class (~150 LOC) with React hook wrapper, integrated with Zustand store.

**Rationale**:
- The frontend uses plain `fetch` (no Axios) and Zustand for state management. A custom WebSocket client is consistent with this lightweight approach.
- The client handles: connection lifecycle, JWT auth, automatic reconnection with exponential backoff, heartbeat (ping/pong every 30s), sequence number tracking, and event dispatching to Zustand.
- A `useRealtimeEvents(sessionId)` React hook wraps the client, providing `connectionStatus`, `lastEvent`, and `subscribe`/`unsubscribe` methods.
- React Query's `queryClient.invalidateQueries()` is called when real-time events arrive, keeping the polling-based data fresh without duplicating state.

**Alternatives considered**:
1. **Socket.IO client**: Full-featured but 60 KB gzipped, has its own reconnection/namespace protocol that would conflict with our custom subscription system. Rejected.
2. **TanStack React Query WebSocket plugin**: Doesn't exist as a first-party plugin. Third-party solutions are poorly maintained.
3. **Zustand middleware for WebSocket**: Possible but mixes transport concerns with state management. Rejected for separation of concerns.

---

### R-010: Role-Scoped Subscription Filtering

**Decision**: Server-side subscription filtering based on JWT claims (role, email, team). Client subscribes to topic patterns; server validates against JWT before granting subscription.

**Rationale**:
- FR-011 requires that users only receive events relevant to their role and context.
- **New hire**: Can only subscribe to `session:{their_session_id}`. JWT contains `session_id` claim.
- **Manager**: Can subscribe to `session:{any_team_member_session_id}` and `approvals:{their_email}`. Server validates team membership via the session's `team` field matching the manager's JWT `team` claim.
- **IT Admin**: Can subscribe to any session, `system:health`, and `system:audit`. JWT contains `role=admin`.
- All subscription requests are validated server-side. A client sending `subscribe(session:XXXX)` for a session they don't own/manage gets a `4003 Forbidden` close code.

**Alternatives considered**:
1. **Client-side filtering**: Server sends all events; client filters by role. Rejected — violates least-privilege (VII) and wastes bandwidth.
2. **Separate WebSocket endpoints per role**: `/ws/newhire`, `/ws/manager`, `/ws/admin`. Simpler auth but duplicates connection management code. Rejected for DRY.
