# Implementation Plan: Email Notification System for Approval Workflow Escalations

**Branch**: `004-email-approval-escalation` | **Date**: 2026-03-26 | **Spec**: `specs/004-email-approval-escalation/spec.md`
**Input**: Feature specification from `/specs/004-email-approval-escalation/spec.md`

**Note**: This template is filled in by the `/speckit.plan` command. See `.specify/templates/plan-template.md` for the execution workflow.

## Summary

Add an email notification channel to the existing approval workflow escalation system. Currently, managers are notified only via Microsoft Teams DM when approval requests are created, escalated, or expired. This feature adds email as a parallel, durable notification channel with:

1. **Core email delivery** — async SMTP sending via `aiosmtplib` with circuit breaker (reusing `src/tools/circuit_breaker.py`), exponential backoff retry (3 attempts), and idempotency keys to prevent duplicate sends.
2. **Approval action links** — time-limited signed tokens (24h expiry via `itsdangerous`) embedded in emails enabling one-click approve/reject without portal login.
3. **Escalation-aware templates** — Jinja2-rendered HTML+plaintext multipart emails for 9 event types (approval request, L2/L3 escalation, expiration, approve/reject decisions, status pending, onboarding summary, digest).
4. **Rate-limited outbound queue** — token bucket algorithm with `asyncio.Queue` enforcing 10 emails/second global rate limit, FIFO delivery order.
5. **User preferences** — per-user email opt-out, per-event-type granularity, digest mode (batched at configurable interval, default 1 hour).
6. **Fire-and-forget architecture** — email failures never block the core approval/onboarding pipeline (FR-010). Teams DM remains the primary channel.

Technical approach: new `src/email/` package with 7 modules, integrated into the existing event bus (`src/events/bus.py`) as a subscriber. No external message broker — email queue runs in-process via `asyncio`. Database tables for notification tracking and delivery audit log.

## Technical Context

**Language/Version**: Python 3.11 (backend), TypeScript 5.9 (frontend — minimal changes)
**Primary Dependencies**: FastAPI 0.111+, aiosmtplib (NEW), itsdangerous (NEW), Jinja2 (existing transitive dep), asyncpg
**Storage**: PostgreSQL 16 via asyncpg — 2 new tables (`email_notifications`, `email_delivery_log`), 1 altered table (`notification_preferences`)
**Testing**: pytest 8.2+ with pytest-asyncio, aiosmtplib mocking for SMTP tests
**Target Platform**: Linux server (Docker), any SMTP relay
**Project Type**: Web service (FastAPI backend + React SPA frontend)
**Performance Goals**: 95% of emails delivered within 2 minutes of trigger event (SC-001, SC-002). 10 emails/second sustained throughput.
**Constraints**: Email failures must not impact API latency or onboarding pipeline. Rate limit must not cause any email to miss the 2-minute SLA under normal load.
**Scale/Scope**: ~50 emails/day typical, burst of 50+ during batch escalation events. Same user base as existing system.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Principle | Status | Notes |
|---|-----------|--------|-------|
| I | Saga-First Resilience | N/A | Email is fire-and-forget (FR-010), not saga-based. No compensation needed — failed emails don't create inconsistent state. Circuit breaker (FR-013) aligns. |
| II | Idempotency by Design | PASS | Each EmailNotification has a UNIQUE `idempotency_key`: `{approval_request_id}:{event_type}:{escalation_level}`. Prevents duplicate sends from event replays or retry storms. Uses pattern from existing `IdempotencyManager` (`src/saga/idempotency.py`). |
| III | Test-First Quality & Standards | PASS | Tests written before implementation per standard. Unit tests for each module in `src/email/`. Integration tests for SMTP sending, action link processing, event bus integration. >90% coverage target. |
| IV | 100% Audit Trail | PASS | FR-008 requires logging all email send attempts. `EmailDeliveryLog` table records every attempt with SMTP response codes. Audit log entries created with `correlation_id` for traceability. |
| V | Observability-Driven Operations | PASS | Email delivery metrics exposed via `GET /api/email/metrics` (admin-only). Circuit breaker state visible. OTel spans for email sending lifecycle. |
| VI | State Machine Integrity | N/A | No new session states. Email triggers on existing state transitions and approval events — the state machine remains untouched. |
| VII | Least-Privilege Security | PASS | Signed tokens in action links are scoped to a specific `approval_request_id` + `action` (approve/reject). Tokens validate authenticity, expiry, and current approval status. No broad-scope tokens. |
| VIII | Code Quality Standards | PASS | Full type annotations on all new modules. Pydantic models for all data structures. Standard code quality gates apply. |
| IX | User Experience Consistency | PASS | Email templates follow corporate formatting. Unsubscribe link in every email (FR-016). Action links provide clear feedback on success, expiry, and already-decided states. |
| X | Performance Requirements | PASS | Async SMTP sending via `aiosmtplib` — non-blocking. Rate limiter ensures 10/sec sustained. Queue-based architecture decouples event emission from email delivery. |

**Gate result**: ALL PASS — proceed to Phase 0.

## Project Structure

### Documentation (this feature)

```text
specs/004-email-approval-escalation/
├── plan.md              # This file
├── research.md          # Phase 0 output — 10 research decisions (R-001 through R-010)
├── data-model.md        # Phase 1 output — 2 new tables, 1 altered table, state machine
├── quickstart.md        # Phase 1 output — dev setup, deps, env vars, implementation order
├── contracts/           # Phase 1 output
│   ├── email-api.md     # 6 REST API endpoints
│   └── email-templates.md # 9 email template specifications
└── tasks.md             # Phase 2 output (NOT created by /speckit.plan)
```

### Source Code (repository root)

```text
src/
├── email/                         # NEW: email notification package
│   ├── __init__.py
│   ├── config.py                  # EmailSettings(BaseSettings) — SMTP config, rate limits
│   ├── sender.py                  # AsyncSMTPSender — aiosmtplib with circuit breaker
│   ├── templates.py               # Jinja2 template renderer — HTML+plaintext multipart
│   ├── tokens.py                  # SignedTokenManager — itsdangerous create/verify
│   ├── queue.py                   # EmailQueue — asyncio.Queue with token bucket rate limiter
│   ├── digest.py                  # DigestProcessor — periodic batch email consolidation
│   └── service.py                 # EmailNotificationService — orchestrates render → queue → send
├── api/
│   ├── main.py                    # MODIFY: initialize email service in lifespan, register routes
│   ├── deps.py                    # MODIFY: add get_email_service dependency
│   └── routes/
│       └── email.py               # NEW: email preferences, action links, unsubscribe, metrics
├── approval/
│   ├── escalation.py              # MODIFY: emit email notification on escalation
│   └── manager.py                 # MODIFY: emit email notification on approval decision
├── events/
│   └── bus.py                     # MODIFY: add email service as delivery callback subscriber
├── db/
│   ├── models.py                  # MODIFY: add EmailNotification, EmailDeliveryLog Pydantic models
│   ├── repository.py              # MODIFY: add EmailRepository for notification CRUD
│   └── migrations/
│       └── 005_email_notifications.sql  # NEW: DDL for email tables
└── tools/
    └── circuit_breaker.py         # EXISTING: reused for email SMTP circuit breaker

prompts/
└── email/                         # NEW: email template files
    ├── _base_layout.html          # Shared HTML base (header, footer, styles)
    ├── approval_request.html/.txt
    ├── escalation_l2.html/.txt
    ├── escalation_l3.html/.txt
    ├── expiration.html/.txt
    ├── approval_approved.html/.txt
    ├── approval_rejected.html/.txt
    ├── status_pending.html/.txt
    ├── onboarding_summary.html/.txt
    └── digest_summary.html/.txt

src/ui/src/
├── components/admin/
│   └── EmailMetricsPanel.tsx      # NEW: email delivery metrics in admin dashboard
└── pages/
    └── EmailPreferences.tsx       # NEW: email preference management page (minimal)

tests/
├── unit/
│   ├── test_email_sender.py       # NEW: SMTP sending, circuit breaker, retry logic
│   ├── test_email_templates.py    # NEW: template rendering, variable injection
│   ├── test_email_tokens.py       # NEW: token creation, validation, expiry
│   ├── test_email_queue.py        # NEW: rate limiting, FIFO ordering, overflow
│   └── test_email_preferences.py  # NEW: preference CRUD, opt-out enforcement
├── integration/
│   └── test_email_integration.py  # NEW: end-to-end email flow, event bus → email
└── e2e/                           # Future: Playwright tests for action links
```

**Structure Decision**: Follows existing monorepo layout. New `src/email/` package mirrors the pattern established by `src/events/` (Feature 003). Email templates go in `prompts/email/` alongside existing `prompts/` templates. Frontend changes are minimal — a metrics panel and preferences page.

## Complexity Tracking

> No Constitution violations detected. Table left empty.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| — | — | — |

## Constitution Check — Post-Design Re-evaluation

*Re-checked after Phase 1 design artifacts (data-model.md, contracts/, quickstart.md) are complete.*

| # | Principle | Status | Post-Design Notes |
|---|-----------|--------|-------------------|
| I | Saga-First Resilience | N/A | Confirmed: email is fire-and-forget. `EmailNotificationService.send()` catches all exceptions and logs them — never propagates to caller. No compensation flows needed. |
| II | Idempotency by Design | PASS | Confirmed: `idempotency_key` UNIQUE constraint on `email_notifications` table. Format: `{approval_request_id}:{event_type}:{escalation_level}`. Duplicate INSERT raises IntegrityError → caught and skipped. |
| III | Test-First Quality & Standards | PASS | Test plan defined: 5 unit test files, 1 integration test file. SMTP mocking via `unittest.mock.AsyncMock` (aiosmtplib not installed in test env). >90% coverage target for `src/email/`. |
| IV | 100% Audit Trail | PASS | `email_delivery_log` table records every SMTP attempt with response code. 6 new audit action values (`email_queued`, `email_sent`, `email_failed`, `email_bounced`, `email_suppressed`, `email_digest_batched`). All entries carry `correlation_id`. |
| V | Observability-Driven Operations | PASS | `GET /api/email/metrics` endpoint exposes: total sent/failed/bounced/suppressed (24h), delivery rate %, avg delivery time, circuit breaker state, queue depth. OTel spans: `email_render`, `email_send`, `email_retry`, `email_bounce`. |
| VI | State Machine Integrity | N/A | Confirmed: no new session states. Email triggers after existing `approval_escalated`, `approval_decided`, `approval_expired` events. Action links call existing `ApprovalManager.decide()` — no bypass of state machine. |
| VII | Least-Privilege Security | PASS | Signed tokens encode: `{request_id, action, approver_email, created_at}`. Validated with `itsdangerous.TimedSerializer` (24h max_age). Token is single-use-effective: action link checks current approval status before processing. Unsubscribe tokens similarly scoped to user email. |
| VIII | Code Quality Standards | PASS | All new entities have Pydantic models with field validators. SQL DDL uses snake_case, proper FKs, partial indexes for queue queries. EmailNotification status transitions enforced in application layer. |
| IX | User Experience Consistency | PASS | API endpoints follow existing response envelope `{status, data, error}`. Email templates use consistent corporate formatting with `_base_layout.html`. Action link responses provide clear feedback for all states (success, expired, invalid, already-decided). Unsubscribe link in every email footer (FR-016). |
| X | Performance Requirements | PASS | Async SMTP via `aiosmtplib` — non-blocking I/O. Token bucket rate limiter (10/sec) prevents SMTP relay overload. Queue consumer runs as background task — decoupled from request handling. Batch escalation of 50 emails delivered in ~5 seconds (well within 2-minute SLA). |

**Post-design gate result**: ALL PASS — ready for `/speckit.tasks`.
