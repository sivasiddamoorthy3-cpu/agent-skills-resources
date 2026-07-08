# Quickstart: Real-Time Onboarding Status Updates

**Feature**: 003-realtime-status-updates
**Date**: 2026-03-26

## Prerequisites

- Python 3.11+
- Node.js 18+ and npm
- PostgreSQL 16 running (or Docker Compose)
- Existing LaunchPad environment configured (`.env` file from `.env.example`)

## New Dependencies

### Backend

```bash
# From repository root
pip install pywebpush>=2.0.0
```

Or add to `requirements.txt`:
```
pywebpush>=2.0.0
```

No other new backend dependencies — FastAPI includes native WebSocket support via Starlette.

### Frontend

No new npm dependencies. The WebSocket client uses the browser-native `WebSocket` API. Push notifications use the browser-native `Notification` API and Service Worker `PushManager`.

## New Environment Variables

Add to `.env`:

```bash
# Web Push (VAPID) — generate once with: python -c "from pywebpush import webpush; from py_vapid import Vapid; v = Vapid(); v.generate_keys(); print(f'PRIVATE={v.private_pem()}\nPUBLIC={v.public_key}')"
VAPID_PRIVATE_KEY=<base64-encoded-private-key>
VAPID_PUBLIC_KEY=<base64-encoded-public-key>
VAPID_CONTACT_EMAIL=admin@yourcompany.com

# Real-time configuration (all optional — sensible defaults)
WS_MAX_CONNECTIONS=200          # Max concurrent WebSocket + SSE connections
WS_HEARTBEAT_INTERVAL_S=30     # Client heartbeat interval
WS_HEARTBEAT_TIMEOUT_S=90      # Server closes connection if no heartbeat
WS_BATCH_WINDOW_MS=500         # Event batching window
WS_MAX_BATCH_SIZE=20           # Max events per batch
WS_MAX_SUBSCRIPTIONS=10        # Max subscriptions per connection
WS_QUEUE_MAX_SIZE=100          # Max buffered events per subscriber
```

## Database Migration

Run the migration to create `push_subscriptions` and `notification_preferences` tables:

```bash
cd src/db
alembic upgrade head
```

Verify:
```bash
psql $DATABASE_URL -c "\dt push_subscriptions; \dt notification_preferences;"
```

## Running

### Backend

No changes to the start command — the WebSocket endpoint is registered in the existing FastAPI app:

```bash
uvicorn src.api.main:app --host 0.0.0.0 --port 8089 --reload
```

### Frontend

No changes to the start command:

```bash
cd src/ui && npm run dev
```

The Vite dev server proxy in `vite.config.ts` needs a WebSocket proxy entry:

```typescript
// Add to vite.config.ts server.proxy:
'/ws': {
  target: 'ws://localhost:8089',
  ws: true,
},
```

## Quick Verification

### 1. Check WebSocket endpoint is available

```bash
# Install wscat if needed: npm install -g wscat
# Get a JWT token first (use your existing auth flow)
wscat -c "ws://localhost:8089/ws?token=YOUR_JWT_HERE"
```

Expected: connection opens, you receive a `connected` message:
```json
{"type": "connected", "connection_id": "...", "server_time": "...", "missed_events": 0, "max_subscriptions": 10}
```

### 2. Subscribe to a session

Send:
```json
{"type": "subscribe", "topic": "session:YOUR_SESSION_ID"}
```

Expected: `{"type": "subscribed", "topic": "session:YOUR_SESSION_ID"}`

### 3. Check SSE fallback

```bash
curl -N -H "Authorization: Bearer YOUR_JWT" \
  "http://localhost:8089/api/events/stream?topics=session:YOUR_SESSION_ID"
```

Expected: SSE stream with `event: connected` followed by keepalive comments.

### 4. Check metrics endpoint

```bash
curl -H "Authorization: Bearer YOUR_ADMIN_JWT" \
  http://localhost:8089/api/realtime/metrics
```

Expected:
```json
{"status": "success", "data": {"active_connections": 1, ...}}
```

### 5. Check VAPID key endpoint

```bash
curl http://localhost:8089/api/push/vapid-key
```

Expected:
```json
{"status": "success", "data": {"public_key": "BNcR..."}}
```

## Testing

### Run new unit tests

```bash
pytest tests/unit/test_event_bus.py tests/unit/test_subscription_manager.py tests/unit/test_connection_manager.py tests/unit/test_event_models.py -v
```

### Run new integration tests

```bash
pytest tests/integration/test_websocket_endpoint.py tests/integration/test_sse_endpoint.py tests/integration/test_event_emission.py -v
```

### Run all tests

```bash
pytest -v --tb=short
```

## Key Files Added

| File | Purpose |
|------|---------|
| `src/events/__init__.py` | Event infrastructure package |
| `src/events/bus.py` | Async event bus with topic routing and batching |
| `src/events/models.py` | Pydantic models for 8 event types |
| `src/events/subscriptions.py` | Role-scoped subscription manager |
| `src/events/connection.py` | WebSocket/SSE connection lifecycle manager |
| `src/events/metrics.py` | Connection metrics collector |
| `src/api/routes/realtime.py` | WebSocket + SSE + metrics endpoints |
| `src/ui/src/lib/websocket.ts` | WebSocket client with reconnection |
| `src/ui/src/hooks/useRealtimeEvents.ts` | React hook for real-time subscriptions |
| `src/ui/src/components/shared/ConnectionStatus.tsx` | Connection status indicator |
| `src/ui/src/components/shared/ReconnectionToast.tsx` | Missed events toast |

## Key Files Modified

| File | Change |
|------|--------|
| `src/api/main.py` | Initialize EventBus in lifespan, include realtime router |
| `src/api/deps.py` | Add `get_event_bus()` dependency |
| `src/api/schemas.py` | Add event response schemas |
| `src/session/manager.py` | Emit `session_state_changed` events |
| `src/agents/crew.py` | Emit `task_completed` / `task_failed` events |
| `src/approval/manager.py` | Emit `approval_request` / `approval_decision` events |
| `src/audit/logger.py` | Emit `audit_entry_created` events |
| `src/checklist/verifier.py` | Emit `checklist_updated` events |
| `src/ui/src/stores/index.ts` | Add connection status state |
| `src/ui/src/types/index.ts` | Add event type definitions |
| `src/ui/src/components/dashboard/ProgressDashboard.tsx` | Consume real-time events |
| `src/ui/src/components/chat/ChatInterface.tsx` | Consume real-time events |
| `src/ui/src/components/admin/SystemHealthPanel.tsx` | Display WS metrics |
| `src/ui/vite.config.ts` | Add WebSocket proxy |
