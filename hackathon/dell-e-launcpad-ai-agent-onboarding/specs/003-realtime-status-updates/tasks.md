# Tasks: Real-Time Onboarding Status Updates

**Input**: Design documents from `/specs/003-realtime-status-updates/`
**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/

**Tests**: Included per Constitution Principle III (Test-First Quality & Standards). New modules target >90% coverage.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Backend**: `src/` at repository root (Python 3.11, FastAPI)
- **Frontend**: `src/ui/src/` (React 19, TypeScript 5.9, Vite 8)
- **Tests**: `tests/` at repository root (pytest 8.2+)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Install dependencies, create package structure, add environment configuration

- [ ] T001 Add `pywebpush>=2.0.0` to requirements.txt and install
- [ ] T002 [P] Create `src/events/__init__.py` package with public exports (EventBus, EventType, OnboardingEvent, ConnectionManager, SubscriptionManager, ConnectionMetrics)
- [ ] T003 [P] Add VAPID and WebSocket configuration variables to `.env.example` (VAPID_PRIVATE_KEY, VAPID_PUBLIC_KEY, VAPID_CONTACT_EMAIL, WS_MAX_CONNECTIONS, WS_HEARTBEAT_INTERVAL_S, WS_HEARTBEAT_TIMEOUT_S, WS_BATCH_WINDOW_MS, WS_MAX_BATCH_SIZE, WS_MAX_SUBSCRIPTIONS, WS_QUEUE_MAX_SIZE)
- [ ] T004 [P] Add real-time config settings to `src/api/deps.py` or existing settings module (Pydantic Settings class with WS_* and VAPID_* fields with defaults from research.md §R-006)
- [ ] T005 [P] Add WebSocket proxy entry to `src/ui/vite.config.ts` — add `'/ws': { target: 'ws://localhost:8089', ws: true }` to server.proxy

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core event infrastructure that ALL user stories depend on. Must complete before any story.

**CRITICAL**: No user story work can begin until this phase is complete.

### Event Models & Bus

- [ ] T006 Implement event Pydantic models in `src/events/models.py` — define EventType enum (9 values: state_change, task_completed, task_failed, checklist_update, approval_request, approval_decision, escalation, health_change, audit_entry), OnboardingEvent model (id, type, session_id, seq, timestamp, correlation_id, actor, payload), EventBatch model (events, batch_id, first_seq, last_seq), escalation payload schema (approval_id, session_id, resource_type, from_level, to_level, previous_approver_email, new_approver_emails, time_elapsed_hours, sla_breach_reason), per data-model.md §1-2
- [ ] T007 Implement EventBus in `src/events/bus.py` — async pub/sub with topic-based routing using `asyncio.Queue` per subscriber, `emit(topic, event)` fan-out, `subscribe(topic)` returning AsyncIterator, `unsubscribe()`, per research.md §R-002
- [ ] T008 Implement 500ms server-side batching in `src/events/bus.py` — BatchedQueue wrapper that accumulates events for 500ms or max 20 events (whichever first), single events delivered immediately when no burst, per research.md §R-003 and FR-018
- [ ] T009 Implement sequence number tracking in `src/events/bus.py` — per-session monotonically increasing AtomicInt64 counter, assigned to each event before emission, reset on server restart, per research.md §R-004

### Connection & Subscription Management

- [ ] T010 Implement ConnectionManager in `src/events/connection.py` — manage Connection objects (id, user_id, role, transport, status, last_heartbeat, tab_focused, queue, subscriptions, last_seq), track active connections, enforce MAX_WS_CONNECTIONS limit, handle connect/disconnect lifecycle, per data-model.md §4
- [ ] T011 Implement SubscriptionManager in `src/events/subscriptions.py` — create/remove Subscription objects, validate topic format against regex `^(session:[0-9a-f-]{36}|approvals:[^@]+@[^@]+|system:(health|audit))$`, enforce role-based authorization (new_hire: own session only, manager: team sessions + own approvals, admin: any topic), max 10 subscriptions per connection, per data-model.md §3 and research.md §R-010
- [ ] T012 Implement ConnectionMetrics in `src/events/metrics.py` — track active_connections (gauge), active_websocket, active_sse, event_delivery_latency_p95_ms (rolling 5-min window), connection_error_rate (rolling 5-min), total_events_emitted/delivered/dropped (counters), per data-model.md §7 and FR-019

### WebSocket & SSE Endpoints

- [ ] T013 Implement WebSocket endpoint in `src/api/routes/realtime.py` — `ws /ws` route with JWT query-param auth (validate before accept, close 4001/4003/4029), message loop handling subscribe/unsubscribe/heartbeat client messages, send connected/subscribed/unsubscribed/event/event_batch/error/heartbeat_ack server messages, heartbeat timeout (90s), per contracts/websocket-api.md
- [ ] T014 Implement SSE fallback endpoint in `src/api/routes/realtime.py` — `GET /api/events/stream` with Authorization header auth, topics from query params, StreamingResponse with text/event-stream, 30s keepalive comments, same event delivery as WebSocket, per contracts/rest-events-api.md §1
- [ ] T015 Implement connection metrics endpoint in `src/api/routes/realtime.py` — `GET /api/realtime/metrics` returning ConnectionMetrics data, admin-only auth, per contracts/rest-events-api.md §4
- [ ] T016 Add event response schemas to `src/api/schemas.py` — EventResponse, EventBatchResponse, ConnectedResponse, ConnectionMetricsResponse, matching contracts
- [ ] T017 Register realtime router and initialize EventBus in `src/api/main.py` — add EventBus to app lifespan (create on startup, cleanup on shutdown), include realtime router, add `get_event_bus()` dependency to `src/api/deps.py`

### Database Migration (Persistent Entities)

- [ ] T018 Create Alembic migration in `src/db/migrations/versions/003_add_push_subscriptions_and_notification_preferences.py` — push_subscriptions table (id, user_id, endpoint UNIQUE, p256dh_key, auth_key, user_agent, created_at, expires_at, is_active) and notification_preferences table (id, user_id UNIQUE, push_enabled, push_prompted_at, push_declined, updated_at) with indexes, per data-model.md §5-6
- [ ] T019 Add PushSubscription and NotificationPreference Pydantic models to `src/db/models.py` — matching data-model.md §5-6 field definitions
- [ ] T020 Add PushSubscriptionRepository and NotificationPreferenceRepository to `src/db/repository.py` — CRUD operations for push_subscriptions and notification_preferences tables

### Event Emission Hooks

- [ ] T021 Add event emission to `src/session/manager.py` — inject EventBus via constructor, emit `state_change` event after `transition()` completes (after update_status + audit log), fire-and-forget with try/except wrapping per FR-020 (non-fatal), per research.md §R-008
- [ ] T022 [P] Add event emission to `src/agents/crew.py` — inject EventBus, emit `task_completed` after successful grant provision and `task_failed` after failed provision in `run_onboarding()`, fire-and-forget with try/except wrapping per FR-020, per research.md §R-008
- [ ] T023 [P] Add event emission to `src/approval/manager.py` — inject EventBus, emit `approval_request` on new request creation, `approval_decision` on approve/reject, and `escalation` on SLA breach escalation (from_level, to_level, new approvers), fire-and-forget per FR-020, per research.md §R-008 and FR-021
- [ ] T024 [P] Add event emission to `src/audit/logger.py` — inject EventBus, emit `audit_entry` after `log()` persists to repo, fire-and-forget per FR-020, per research.md §R-008
- [ ] T025 [P] Add event emission to `src/checklist/verifier.py` — inject EventBus, emit `checklist_update` after item status change, fire-and-forget per FR-020, per research.md §R-008

### Frontend Foundation

- [ ] T026 Add event TypeScript types to `src/ui/src/types/index.ts` — EventType enum, OnboardingEvent interface, EventBatch interface, ConnectionStatus type ('connected' | 'reconnecting' | 'disconnected' | 'polling_fallback'), WebSocket message types (subscribe, unsubscribe, heartbeat, connected, subscribed, event, event_batch, error, heartbeat_ack)
- [ ] T027 Implement WebSocket client in `src/ui/src/lib/websocket.ts` — class with JWT auth via query param, exponential backoff reconnection (1s/2s/4s/8s/16s/30s + jitter), 30s heartbeat with tab_focused state, sequence number tracking (last_seq), event dispatching to callback, subscribe/unsubscribe methods, fallback detection (5 consecutive WS failures → SSE → polling), per research.md §R-009 and contracts/websocket-api.md §Reconnection
- [ ] T028 Implement useRealtimeEvents React hook in `src/ui/src/hooks/useRealtimeEvents.ts` — wraps WebSocket client, exposes connectionStatus/lastEvent/subscribe/unsubscribe, calls queryClient.invalidateQueries() on event arrival, manages connection lifecycle with useEffect cleanup, per research.md §R-009
- [ ] T029 Add connection status to Zustand store in `src/ui/src/stores/index.ts` — add connectionStatus, lastSeq, missedEventCount fields to session store

### Unit Tests (Foundational)

- [ ] T030 [P] Write unit tests in `tests/unit/test_event_models.py` — test EventType enum values (9 types), OnboardingEvent serialization/deserialization for all event types including escalation payload, EventBatch creation with seq validation, payload schema validation per data-model.md event payloads
- [ ] T031 [P] Write unit tests in `tests/unit/test_event_bus.py` — test emit/subscribe/unsubscribe, topic-based fan-out, 500ms batching (events within window grouped, single events delivered immediately), sequence number monotonicity, queue overflow behavior (drop oldest at 100), concurrent emit safety
- [ ] T032 [P] Write unit tests in `tests/unit/test_subscription_manager.py` — test topic format validation (valid/invalid patterns), role-based authorization (new_hire restricted to own session, manager to team + approvals, admin unrestricted), max subscriptions enforcement, subscribe/unsubscribe lifecycle
- [ ] T033 [P] Write unit tests in `tests/unit/test_connection_manager.py` — test connection add/remove, max connections enforcement (200 limit), heartbeat timeout detection, tab_focused tracking, multi-tab per user, connection metrics updates

**Checkpoint**: Foundation ready — event bus operational, WebSocket/SSE endpoints accepting connections, event emission hooks in place, frontend client built. User story implementation can now begin in parallel.

---

## Phase 3: User Story 1 — New Hire Sees Live Provisioning Progress (Priority: P1) MVP

**Goal**: New hires see each provisioning step (state changes, task completions, checklist updates) appear in real time on the progress dashboard and chat view. Reconnection shows catch-up toast. Push notifications for backgrounded tabs. Teams DM on failure.

**Independent Test**: Start an onboarding session, watch the progress dashboard, confirm each provisioning event appears within 2 seconds without page refresh. Disconnect network, reconnect, verify toast shows missed count and UI shows current state.

### Tests for User Story 1

- [ ] T034 [P] [US1] Write integration test in `tests/integration/test_websocket_endpoint.py` — test WebSocket connect with valid JWT, subscribe to session topic, receive state_change event within 2s of SessionManager.transition(), test invalid JWT rejection (4001), test max connections (4029)
- [ ] T035 [P] [US1] Write integration test in `tests/integration/test_event_emission.py` — test end-to-end: trigger SessionManager.transition() → verify state_change event delivered via WebSocket, trigger crew grant provision → verify task_completed event, trigger checklist verify → verify checklist_update event

### Implementation for User Story 1

- [ ] T036 [US1] Implement reconnection catch-up in `src/api/routes/sessions.py` — extend `GET /api/sessions/{session_id}` with optional `since_seq` query parameter, return `realtime: {current_seq, missed_event_count}` field when since_seq is provided, per contracts/rest-events-api.md §5
- [ ] T037 [US1] Implement ConnectionStatus component in `src/ui/src/components/shared/ConnectionStatus.tsx` — visual indicator showing connected (green dot), reconnecting (yellow pulse), polling_fallback (gray dot with "polling" label), per FR-013
- [ ] T038 [US1] Implement ReconnectionToast component in `src/ui/src/components/shared/ReconnectionToast.tsx` — brief toast showing "N updates while you were offline" after reconnection catch-up, auto-dismiss after 5s, per FR-009 and acceptance scenario US1.4
- [ ] T039 [US1] Integrate real-time events into `src/ui/src/components/dashboard/ProgressDashboard.tsx` — use useRealtimeEvents hook to subscribe to `session:{id}`, update status badge on state_change events, update checklist on checklist_update events, update task list on task_completed/task_failed events, show ConnectionStatus, per acceptance scenarios US1.1, US1.3
- [ ] T040 [US1] Integrate real-time events into `src/ui/src/components/chat/ChatInterface.tsx` — use useRealtimeEvents hook, show inline status notifications on task_completed events during provisioning, per acceptance scenario US1.2
- [ ] T041 [US1] Add ConnectionStatus to Layout in `src/ui/src/components/shared/Layout.tsx` — render ConnectionStatus in the sidebar or header so it's visible on all pages

### Push Notifications for User Story 1

- [ ] T042 [US1] Implement push notification endpoints in `src/api/routes/realtime.py` — add `POST /api/push/subscribe`, `DELETE /api/push/subscribe`, `GET /api/push/vapid-key` endpoints using PushSubscriptionRepository, per contracts/rest-events-api.md §2
- [ ] T043 [US1] Implement push notification sender in `src/events/push.py` — new module using pywebpush to send Web Push notifications, look up active PushSubscriptions for user, check NotificationPreference.push_enabled and tab_focused state, send only when tab not focused (FR-017), handle 410 Gone by deactivating subscription
- [ ] T044 [US1] Wire push notification sender into EventBus in `src/events/bus.py` — on key events (state_change to COMPLETED/FAILED/PARTIALLY_COMPLETED), check if connection's tab_focused is false, if so trigger push notification via push sender, per FR-014 and FR-017
- [ ] T045 [US1] Implement notification preference endpoints in `src/api/routes/realtime.py` — add `GET /api/notifications/preferences` and `PATCH /api/notifications/preferences` using NotificationPreferenceRepository, per contracts/rest-events-api.md §3
- [ ] T046 [US1] Create service worker for push notifications in `src/ui/public/sw.js` — register for push events, display browser Notification on push message, handle notification click (focus portal tab)
- [ ] T047 [US1] Implement push permission prompt in `src/ui/src/components/shared/PushPermissionPrompt.tsx` — on first visit call Notification.requestPermission(), explain what notifications user will receive, store permission state in localStorage, don't re-prompt if declined (FR-015), register PushSubscription with backend on grant

### Teams DM & Notification Agent Enhancement for User Story 1

- [ ] T048 [US1] Wire event bus to Notification Agent in `src/agents/notification.py` — subscribe to EventBus for key events (state_change to COMPLETED/FAILED, approval_request, escalation), trigger existing Teams DM methods, independent of portal being open, per FR-016
- [ ] T049 [US1] Add manager summary email trigger to Notification Agent in `src/agents/notification.py` — subscribe to state_change events for COMPLETED/PARTIALLY_COMPLETED, trigger summary email with grants provisioned, checklist status, time-to-ready metric, per FR-022 and OpenSpec notification-service spec
- [ ] T050 [US1] Add IT ops P1 alert trigger to Notification Agent in `src/agents/notification.py` — subscribe to task_failed events where retry_count >= max_retries, trigger PagerDuty/Opsgenie P1 alert with session ID, task type, target system, error message, audit log link, per FR-023

**Checkpoint**: User Story 1 complete. New hire sees live provisioning, reconnection works with toast, push notifications fire when tab backgrounded, Teams DM on failure, manager summary email on completion, P1 alert on exhausted retries. Verify with acceptance scenarios US1.1–US1.6.

---

## Phase 4: User Story 2 — Manager Sees Approval Requests and Team Progress in Real Time (Priority: P2)

**Goal**: Managers see new approval requests and team session state changes instantly. Push notifications + Teams DM for approvals when not viewing portal.

**Independent Test**: Trigger an approval request from one browser, confirm it appears in the manager's approval queue in another browser within 2 seconds.

### Tests for User Story 2

- [ ] T051 [P] [US2] Write integration test in `tests/integration/test_websocket_endpoint.py` — test manager subscribing to `approvals:{email}` topic, receive approval_request event within 2s, receive escalation event when approval escalates, test manager subscribing to team member's session topic (authorized), test manager subscribing to non-team session (rejected 4003)

### Implementation for User Story 2

- [ ] T052 [US2] Integrate real-time events into `src/ui/src/components/dashboard/ApprovalQueue.tsx` — use useRealtimeEvents hook to subscribe to `approvals:{manager_email}`, add new approval_request events to queue in real time, remove/update approvals on approval_decision events, update escalation level display on escalation events, per acceptance scenarios US2.1, US2.3, US2.5
- [ ] T053 [US2] Integrate real-time events into `src/ui/src/components/dashboard/TeamOnboardingStatus.tsx` — use useRealtimeEvents hook to subscribe to `session:{team_member_id}` for each team member, update status table on state_change events, per acceptance scenario US2.2
- [ ] T054 [US2] Add push notification for new approval requests and escalations — extend push sender logic in `src/events/push.py` to send push for approval_request and escalation events to manager when tab not focused, per acceptance scenario US2.4
- [ ] T055 [US2] Wire approval and escalation events to Notification Agent Teams DM — extend event bus subscription in `src/agents/notification.py` for approval_request and escalation events, trigger Teams DM to approver(s), per acceptance scenarios US2.4, US2.5

**Checkpoint**: User Story 2 complete. Manager sees live approval queue (with escalation updates) and team progress updates. Verify with acceptance scenarios US2.1–US2.5.

---

## Phase 5: User Story 3 — IT Admin Monitors System Health and Audit Events Live (Priority: P3)

**Goal**: IT admins see system health changes, audit log entries, and rollback progress in real time. System Health Panel shows WebSocket connection metrics.

**Independent Test**: Trigger a health status change (e.g., circuit breaker trip), confirm admin panel reflects it within 2 seconds.

### Tests for User Story 3

- [ ] T056 [P] [US3] Write integration test in `tests/integration/test_sse_endpoint.py` — test SSE fallback endpoint with admin JWT, subscribe to system:health and system:audit topics, receive health_change event, verify keepalive comments, test auth rejection

### Implementation for User Story 3

- [ ] T057 [US3] Add health_change event emission to health endpoint in `src/api/main.py` — compare current health status with previous, emit health_change event via EventBus when status transitions (healthy → degraded, degraded → unhealthy, etc.), include circuit breaker state, per FR-006
- [ ] T058 [US3] Integrate real-time events into `src/ui/src/components/admin/SystemHealthPanel.tsx` — use useRealtimeEvents hook to subscribe to `system:health`, update health indicators on health_change events, add ConnectionMetrics display section (active connections, p95 latency, error rate) by polling `GET /api/realtime/metrics`, per acceptance scenarios US3.1, US3.4
- [ ] T059 [US3] Integrate real-time events into `src/ui/src/components/admin/AuditLogViewer.tsx` — use useRealtimeEvents hook to subscribe to `system:audit`, prepend new audit_entry events to the log in real time, per acceptance scenario US3.2
- [ ] T060 [US3] Integrate real-time events into `src/ui/src/components/admin/EmergencyRollback.tsx` — use useRealtimeEvents hook to subscribe to session topic during rollback, update rollback progress display as each compensation step completes (task_completed events), per acceptance scenario US3.3

**Checkpoint**: User Story 3 complete. Admin sees live health, audit, and rollback updates. System Health Panel shows WS metrics. Verify with acceptance scenarios US3.1–US3.4.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Edge cases, performance validation, security hardening, audit compliance

- [ ] T061 Implement multi-tab support validation — test that multiple browser tabs open to different portal pages all receive updates correctly without conflicts (FR-012), ensure per-user connection tracking in ConnectionManager handles 5 connections per user limit
- [ ] T062 [P] Implement WebSocket lifecycle audit logging — log ws_connected, ws_disconnected, ws_auth_failed actions to existing AuditLog via AuditLogger with correlation IDs, per data-model.md §Existing Entities Modified
- [ ] T063 [P] Add OpenTelemetry spans for WebSocket lifecycle in `src/events/connection.py` and `src/events/bus.py` — spans for ws_connect, ws_authenticate, event_emit, event_deliver, push_send, per Constitution V
- [ ] T064 [P] Add push notification prompt template to `prompts/push_notification.txt` — template for push notification content for key events (session complete, session failed, new approval, escalation), per Constitution IX
- [ ] T065 Implement queue overflow handling in `src/events/bus.py` — when subscriber queue reaches 100 events, drop oldest events and log queue_overflow warning, per data-model.md §Validation Rules
- [ ] T066 [P] Implement JWT expiry grace period — WebSocket connections with JWTs expiring within 5 minutes: send warning message, close with 4001 after grace period allowing client to refresh token and reconnect, per data-model.md §Validation Rules
- [ ] T067 [P] Add non-fatality unit test in `tests/unit/test_event_bus.py` — verify EventBus.emit() catches and logs exceptions without propagating to caller, verify event bus failure doesn't affect SessionManager.transition() or OnboardingCrew.run_onboarding(), per FR-020
- [ ] T068 Run quickstart.md validation — follow all 5 verification steps in quickstart.md (wscat WebSocket test, subscribe test, SSE curl test, metrics endpoint test, VAPID key endpoint test) and confirm all pass
- [ ] T069 Run full test suite — execute `pytest -v --tb=short` and confirm all existing 122 tests plus new tests pass, verify no regressions
- [ ] T070 Run frontend build — execute `cd src/ui && npm run build` and confirm zero errors with new components

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion — BLOCKS all user stories
- **User Story 1 (Phase 3)**: Depends on Foundational (Phase 2)
- **User Story 2 (Phase 4)**: Depends on Foundational (Phase 2). May start in parallel with US1 but shares push sender (T043) and notification agent wiring (T048–T050) — if sequential, start after US1.
- **User Story 3 (Phase 5)**: Depends on Foundational (Phase 2). Fully independent of US1/US2 — can run in parallel.
- **Polish (Phase 6)**: Depends on all user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: No dependencies on other stories. Creates push notification infrastructure (T042–T047) and notification agent backbone (T048–T050) reused by US2.
- **User Story 2 (P2)**: Reuses push sender from US1 (T043) and notification agent wiring (T048). If running in parallel with US1, push tasks need coordination.
- **User Story 3 (P3)**: Fully independent. Uses only EventBus and ConnectionManager from foundational phase.

### Within Each User Story

- Tests written FIRST (must FAIL before implementation)
- Backend changes before frontend integration
- Core real-time integration before push notifications
- Story complete before moving to next priority

### Parallel Opportunities

**Phase 1** (all [P] tasks):
```
T002 (events package) || T003 (.env.example) || T004 (config settings) || T005 (vite proxy)
```

**Phase 2** (event emission hooks, unit tests):
```
T022 (crew emission) || T023 (approval+escalation emission) || T024 (audit emission) || T025 (checklist emission)
T030 (test models) || T031 (test bus) || T032 (test subscriptions) || T033 (test connections)
```

**Phase 3 US1** (tests, then parallel impl):
```
T034 (WS integration test) || T035 (event emission test)
T037 (ConnectionStatus) || T038 (ReconnectionToast) — both are new independent components
T042 (push endpoints) || T045 (preference endpoints) — different endpoint groups
T049 (manager summary) || T050 (P1 alerts) — independent notification agent subscribers
```

**Cross-story parallelism** (after Phase 2):
```
US1 tasks || US3 tasks  — fully independent
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (T001–T005)
2. Complete Phase 2: Foundational (T006–T033) — CRITICAL, blocks all stories
3. Complete Phase 3: User Story 1 (T034–T050)
4. **STOP and VALIDATE**: Verify all US1 acceptance scenarios (1.1–1.6)
5. Deploy/demo — new hires see live provisioning updates

### Incremental Delivery

1. Setup + Foundational → Event bus operational, WebSocket accepting connections
2. Add User Story 1 → New hire live progress + reconnection + push + Teams DM + manager summary + P1 alerts → Deploy (MVP!)
3. Add User Story 2 → Manager live approvals (with escalation) + team status → Deploy
4. Add User Story 3 → Admin live health + audit → Deploy
5. Polish → Multi-tab, audit logging, OTel spans, JWT grace period, non-fatality tests → Deploy

### Parallel Team Strategy

With multiple developers after Foundational completes:

- **Developer A**: User Story 1 (P1) — core value, push notifications, Teams DM, manager summary, P1 alerts
- **Developer B**: User Story 3 (P3) — fully independent admin monitoring
- **Developer C**: User Story 2 (P2) — depends on push infra from US1, so start after T043

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story for traceability
- Each user story is independently completable and testable
- Constitution III mandates test-first: write and fail tests before implementing
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
- Total: 70 tasks across 6 phases
- New FRs from OpenSpec consolidation: FR-020 (non-fatality), FR-021 (escalation events), FR-022 (manager summary email), FR-023 (P1 IT ops alerts)
