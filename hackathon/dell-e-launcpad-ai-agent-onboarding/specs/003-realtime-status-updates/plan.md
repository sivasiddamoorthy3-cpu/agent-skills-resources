# Implementation Plan: Real-Time Onboarding Status Updates

**Branch**: `003-realtime-status-updates` | **Date**: 2026-03-26 | **Spec**: `specs/003-realtime-status-updates/spec.md`
**Input**: Feature specification from `/specs/003-realtime-status-updates/spec.md`

**Note**: This template is filled in by the `/speckit.plan` command. See `.specify/templates/plan-template.md` for the execution workflow.

## Summary

Add WebSocket-based real-time event delivery to the LaunchPad AI Agent onboarding system. Currently the React frontend polls REST endpoints every 5–30 seconds for status updates, creating a delayed, choppy experience during provisioning. This feature introduces:

1. **Server-side event bus** — an in-process async pub/sub system that emits events from the existing `SessionManager.transition()`, `OnboardingCrew.run_onboarding()`, `ApprovalManager`, `AuditLogger`, and health-check codepaths. Includes escalation events from the approval SLA checker (FR-021).
2. **WebSocket gateway** — a FastAPI WebSocket endpoint (`/ws`) with JWT authentication, role-scoped subscriptions, automatic reconnection support, and 500 ms server-side batching.
3. **Polling fallback** — SSE alternative endpoint (`/api/events/stream`) for environments where WebSocket is blocked; automatic client-side detection and fallback.
4. **Browser push notifications** — Web Push API integration for backgrounded-tab alerts on key events (session completion/failure, new approval requests).
5. **Teams DM enhancement** — trigger Teams DMs from the event bus via the existing Notification Agent for key lifecycle events (including escalation per FR-021).
6. **Observability** — active connection count, p95 event delivery latency, and connection error rate exposed in the System Health Panel.
7. **Unified notification backbone** — event bus serves as the delivery backbone for manager summary emails (FR-022) and IT ops P1 alerts via PagerDuty/Opsgenie (FR-023). Event delivery is non-fatal to the core pipeline (FR-020).

Technical approach: in-process `asyncio`-based event bus (no external message broker for the 200-connection target), with the option to swap in Redis Pub/Sub later if horizontal scaling is needed. Requirements consolidated from OpenSpec capability specs (notification-service, approval-workflow, manager-dashboard, it-admin-console) to ensure completeness.

## Technical Context

**Language/Version**: Python 3.11 (backend), TypeScript 5.9 (frontend)
**Primary Dependencies**: FastAPI 0.111+, Uvicorn (ASGI), React 19, Vite 8, TanStack React Query 5, Zustand 5, CrewAI 1.8+
**Storage**: PostgreSQL 16 via asyncpg (connection pool min 2, max 10), Alembic migrations. Database and schema auto-created on first connection (`ensure_database_exists()` + `Database.ensure_schema()` in `src/db/repository.py`; idempotent migrations).
**Testing**: pytest 8.2+ with pytest-asyncio, respx for HTTP mocking; Vite/Vitest for frontend
**Target Platform**: Linux server (Docker), modern browsers (Chrome, Firefox, Edge, Safari)
**Project Type**: Web service (FastAPI backend + React SPA frontend)
**Performance Goals**: Event delivery <2 s p95, 200 concurrent WebSocket connections, 500 ms batching window
**Constraints**: <512 MB resident memory, no external message broker required at current scale, corporate proxy fallback mandatory
**Scale/Scope**: Low hundreds of concurrent users, ~14 UI routes across 3 portals, 6 existing DB tables, 4 CrewAI agents

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Principle | Status | Notes |
|---|-----------|--------|-------|
| I | Saga-First Resilience | PASS | WebSocket/event bus is read-only; no new provisioning actions. Connection lifecycle does not require saga compensation. |
| II | Idempotency by Design | PASS | Events carry monotonic sequence numbers per session. Clients use sequence numbers for deduplication on reconnect. No new write operations introduced. |
| III | Test-First Quality & Standards | PASS | Plan includes unit tests for event bus, integration tests for WebSocket endpoints, E2E tests for reconnection/fallback. >90% coverage target for new modules. |
| IV | 100% Audit Trail | PASS | Event emission hooks into existing `AuditLogger.log()`. WebSocket connections and disconnections will be logged with correlation IDs. |
| V | Observability-Driven Operations | PASS | FR-019 requires active connection count, p95 latency, error rate in System Health Panel. OpenTelemetry spans for WebSocket lifecycle. |
| VI | State Machine Integrity | PASS | No new states added. Events are emitted *after* existing `SessionStateMachine.transition()` succeeds — the state machine remains the source of truth. |
| VII | Least-Privilege Security | PASS | WebSocket connections authenticated via JWT (same as REST). Subscriptions scoped by role: new hires see only their session; managers see their team; admins see system-wide. |
| VIII | Code Quality Standards | PASS | New modules will have type annotations, pass ruff + mypy --strict, cyclomatic complexity <15. |
| IX | User Experience Consistency | PASS | Connection status indicator (connected/reconnecting/polling) shown in UI. Reconnection toast follows existing notification patterns. Push notifications use approved templates. |
| X | Performance Requirements | PASS | 200-connection target with <2 s p95 delivery. 500 ms batching reduces per-client event volume. Memory budget validated in research phase. |

**Gate result**: ALL PASS — proceed to Phase 0.

## Project Structure

### Documentation (this feature)

```text
specs/003-realtime-status-updates/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output
│   ├── websocket-api.md
│   └── rest-events-api.md
└── tasks.md             # Phase 2 output (NOT created by /speckit.plan)
```

### Source Code (repository root)

```text
src/
├── agents/                    # Existing: 4 CrewAI agents + Crew/Task pipeline
│   ├── crew.py                # MODIFY: emit events after state transitions (uses CrewAI Crew + Task)
│   ├── crewai_tools.py        # MODIFY: added setup_provisioned_vms tool, _emit_vm_setup_event helper
│   └── notification.py        # MODIFY: subscribe to event bus for Teams DMs, manager summaries, P1 alerts
├── api/
│   ├── main.py                # MODIFY: initialize event bus in lifespan, add WS route
│   ├── deps.py                # MODIFY: add get_event_bus dependency (also calls ensure_database_exists + ensure_schema on first connection)
│   ├── routes/
│   │   ├── sessions.py        # Existing (unchanged)
│   │   ├── approvals.py       # Existing (unchanged)
│   │   ├── checklist.py       # Existing (unchanged)
│   │   ├── entitlements.py    # Existing (unchanged)
│   │   ├── audit.py           # Existing (unchanged)
│   │   └── realtime.py        # NEW: WebSocket + SSE endpoints
│   └── schemas.py             # MODIFY: add event schemas
├── approval/
│   └── manager.py             # MODIFY: emit approval and escalation events
├── audit/
│   └── logger.py              # MODIFY: emit audit_logged events
├── db/
│   ├── models.py              # Existing (unchanged — events are transient, not persisted)
│   └── repository.py          # Existing (includes ensure_database_exists(dsn) + Database.ensure_schema() for auto-create DB)
├── events/                    # NEW: event infrastructure
│   ├── __init__.py
│   ├── bus.py                 # EventBus: async pub/sub with batching
│   ├── models.py              # Event Pydantic models (8 event types)
│   ├── subscriptions.py       # SubscriptionManager: role-scoped filtering
│   ├── connection.py          # ConnectionManager: WebSocket lifecycle
│   ├── metrics.py             # ConnectionMetrics: active count, latency, errors
│   └── push.py                # NEW: Web Push notification sender (pywebpush)
├── session/
│   ├── state_machine.py       # Existing (unchanged)
│   └── manager.py             # MODIFY: emit session_state_changed events
├── checklist/
│   └── verifier.py            # MODIFY: emit checklist_updated events
└── tools/                     # Existing (unchanged by this feature; vm_setup.py uses parallel binary downloads for steps 8-11)

src/ui/src/
├── lib/
│   ├── api.ts                 # Existing (unchanged)
│   └── websocket.ts           # NEW: WebSocket client with reconnection
├── hooks/
│   ├── queries.ts             # Existing (unchanged)
│   └── useRealtimeEvents.ts   # NEW: React hook for real-time subscriptions
├── stores/
│   └── index.ts               # MODIFY: add connection status to session store
├── components/
│   ├── shared/
│   │   ├── ConnectionStatus.tsx    # NEW: connection indicator component
│   │   ├── ReconnectionToast.tsx   # NEW: missed-events toast
│   │   └── PushPermissionPrompt.tsx # NEW: push notification permission prompt
│   ├── dashboard/
│   │   └── ProgressDashboard.tsx   # MODIFY: consume real-time events
│   ├── chat/
│   │   └── ChatInterface.tsx       # MODIFY: consume real-time events
│   └── admin/
│       └── SystemHealthPanel.tsx   # MODIFY: display WS metrics
└── types/
    └── index.ts               # MODIFY: add event type definitions

tests/
├── unit/
│   ├── test_event_bus.py          # NEW: EventBus unit tests
│   ├── test_subscription_manager.py # NEW: subscription filtering tests
│   ├── test_connection_manager.py   # NEW: connection lifecycle tests
│   └── test_event_models.py        # NEW: event serialization tests
├── integration/
│   ├── test_websocket_endpoint.py   # NEW: WebSocket endpoint integration
│   ├── test_sse_endpoint.py         # NEW: SSE fallback integration
│   └── test_event_emission.py       # NEW: end-to-end event flow
└── e2e/                             # Future: Playwright tests
```

**Structure Decision**: Follows existing monorepo layout. New `src/events/` package encapsulates all event infrastructure. Frontend additions follow the existing pattern of `lib/` for clients, `hooks/` for React hooks, `components/shared/` for reusable UI.

## Complexity Tracking

> No Constitution violations detected. Table left empty.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| — | — | — |

## Constitution Check — Post-Design Re-evaluation

*Re-checked after Phase 1 design artifacts (data-model.md, contracts/, quickstart.md) are complete.*

| # | Principle | Status | Post-Design Notes |
|---|-----------|--------|-------------------|
| I | Saga-First Resilience | PASS | Confirmed: no new write operations requiring compensation. The event bus is fire-and-forget; failed event delivery does not corrupt state. PushSubscription table writes are simple CRUD with no cascading side effects. |
| II | Idempotency by Design | PASS | Confirmed: events carry `id` (uuid4) and `seq` (monotonic per session). Client deduplication on reconnect uses `last_seq`. Push subscription registration uses `endpoint` UNIQUE constraint to prevent duplicates. |
| III | Test-First Quality & Standards | PASS | Test plan defined: 4 unit test files, 3 integration test files. New modules target >90% coverage. Tests use factories (factory-boy) for PushSubscription/NotificationPreference fixtures. |
| IV | 100% Audit Trail | PASS | WebSocket lifecycle audited via 3 new action values (`ws_connected`, `ws_disconnected`, `ws_auth_failed`) using existing AuditLog schema. Correlation IDs carried through from WebSocket connection to event delivery. |
| V | Observability-Driven Operations | PASS | `ConnectionMetrics` entity defined with 8 metrics. Exposed via `GET /api/realtime/metrics` (admin-only). OpenTelemetry spans planned for: ws_connect, ws_authenticate, event_emit, event_deliver, push_send. |
| VI | State Machine Integrity | PASS | Confirmed: no new states added. Event emission occurs *after* `SessionStateMachine.transition()` succeeds. The event bus never triggers state transitions — it only broadcasts what already happened. |
| VII | Least-Privilege Security | PASS | Subscription authorization rules defined per role (data-model.md §Subscription). JWT validated before `websocket.accept()`. Topic-level access control prevents cross-session/cross-team data leakage. |
| VIII | Code Quality Standards | PASS | All new entities have full Pydantic type annotations. Event payload schemas documented per type. SQL DDL uses snake_case, indexed lookups, no full table scans. |
| IX | User Experience Consistency | PASS | All REST endpoints follow existing response envelope (`{status, data, error}`). WebSocket protocol uses consistent JSON message format. Push notifications will use `/prompts/` templates. ConnectionStatus component follows existing UI patterns. |
| X | Performance Requirements | PASS | Memory analysis complete (research.md §R-006): ~23 MB overhead for 200 connections, total ~225 MB well within 512 MB. 500ms batching prevents UI thrashing. Queue overflow at 100 events drops oldest (graceful degradation). |

**Post-design gate result**: ALL PASS — ready for `/speckit.tasks`.
