# Tasks: Email Notification System for Approval Workflow Escalations

**Input**: Design documents from `/specs/004-email-approval-escalation/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/email-api.md, contracts/email-templates.md, quickstart.md

**Tests**: Included per Constitution Principle III (Test-First Quality & Standards — NON-NEGOTIABLE). Tests are written before implementation in each phase.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3, US4)
- Include exact file paths in descriptions

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project scaffolding, new dependencies, and database migration

- [x] T001 Create `src/email/` package with `__init__.py` and stub modules (`config.py`, `sender.py`, `templates.py`, `tokens.py`, `queue.py`, `digest.py`, `service.py`) per plan.md structure
- [x] T002 Install new dependencies via `uv add aiosmtplib itsdangerous` per research.md R-001 and R-003
- [x] T003 [P] Create database migration file `src/db/migrations/005_email_notifications.sql` with DDL from data-model.md Section 6 (email_notifications table, email_delivery_log table, notification_preferences ALTER, all indexes)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core email infrastructure that MUST be complete before ANY user story can be implemented

**CRITICAL**: No user story work can begin until this phase is complete

### Tests (write first, ensure they FAIL)

- [x] T004 [P] Write unit tests for AsyncSMTPSender (SMTP connect, send, circuit breaker open/close/half-open, retry with exponential backoff, hard bounce vs soft bounce classification) in `tests/unit/test_email_sender.py`
- [x] T005 [P] Write unit tests for Jinja2 email template renderer (load template, render HTML+plaintext, variable injection, auto-escaping, missing variable error, base layout inheritance) in `tests/unit/test_email_templates.py`
- [x] T006 [P] Write unit tests for SignedTokenManager (create token, verify valid token, reject expired token >24h, reject tampered token, URL-safe encoding, payload extraction) in `tests/unit/test_email_tokens.py`
- [x] T007 [P] Write unit tests for EmailQueue (FIFO ordering, token bucket rate limit 10/sec, enqueue/dequeue, queue overflow handling, circuit breaker pause behavior) in `tests/unit/test_email_queue.py`

### Implementation

- [x] T008 [P] Add EmailNotification, EmailDeliveryLog Pydantic models and extend NotificationPreference model with email preference fields (`email_enabled`, `email_declined`, `email_event_types`, `email_digest_enabled`, `email_digest_interval_minutes`) in `src/db/models.py` per data-model.md Sections 1.1, 1.2, 2.1
- [x] T009 [P] Create `EmailSettings(BaseSettings)` config class with SMTP host/port/user/password/TLS, from address, action token secret, rate limit, retry max, and digest interval fields in `src/email/config.py` per research.md R-009
- [x] T010 [P] Implement `SignedTokenManager` using `itsdangerous.URLSafeTimedSerializer` with create/verify methods, 24h max_age, payload schema `{approval_id, action, approver_email, escalation_level}` in `src/email/tokens.py` per research.md R-003
- [x] T011 Implement `AsyncSMTPSender` using `aiosmtplib` with `CircuitBreaker` from `src/tools/circuit_breaker.py` (register as `email_smtp`), exponential backoff retry (1s, 4s, 16s, max 3 attempts), SMTP response code classification (250=sent, 4xx=soft bounce retry, 5xx=hard bounce terminal) in `src/email/sender.py` per research.md R-001, R-005, R-007
- [x] T012 Implement `EmailQueue` with `asyncio.Queue` and token bucket rate limiter (10 tokens/sec, single consumer `_email_sender_loop` task), FIFO ordering, circuit breaker pause handling in `src/email/queue.py` per research.md R-004
- [x] T013 Implement Jinja2 email template renderer with `Environment` configured for `prompts/email/` directory, auto-escaping for HTML, dual render method (HTML + plaintext), template caching in `src/email/templates.py` per research.md R-002
- [x] T014 [P] Create `_base_layout.html` shared HTML email layout with inline CSS, corporate branding header, `{% block content %}` injection point, footer with unsubscribe link placeholder, 600px max-width table layout in `prompts/email/_base_layout.html` per contracts/email-templates.md Shared Layout
- [x] T015 Implement `EmailRepository` with CRUD operations: insert notification (with idempotency_key conflict handling), update status, insert delivery log entry, query queued notifications, query by approval_request_id (for suppression), metrics aggregation queries in `src/db/repository.py` per data-model.md
- [x] T016 Implement `EmailNotificationService` orchestrator: event dispatch routing, template rendering, queue submission, idempotency check (key format `{approval_request_id}:{event_type}:{escalation_level}`), preference check (`email_enabled`, per-event-type opt-out), dry-run suppression (FR-009), pre-send approval status check (FR-014), audit log entries (`email_queued`, `email_sent`, `email_failed`, `email_bounced`, `email_suppressed`), fire-and-forget error handling (FR-010) in `src/email/service.py` per research.md R-008, data-model.md Section 3
- [x] T017 Register `EmailNotificationService` and `EmailQueue` in FastAPI lifespan (startup/shutdown), subscribe email service as event bus callback in `src/events/bus.py`, add `get_email_service` dependency provider in `src/api/deps.py`, update `src/api/main.py`

**Checkpoint**: Foundation ready — core email sending, queuing, rendering, and token infrastructure operational. User story implementation can now begin.

---

## Phase 3: User Story 1 — Manager Receives Email When Approval Is Requested (Priority: P1) MVP

**Goal**: When a new approval request is created, the assigned manager receives a formatted email within 2 minutes containing full request context and one-click approve/reject action links.

**Independent Test**: Trigger an approval request for a privileged resource and verify the assigned manager receives a formatted email within 2 minutes containing the new hire name, resource details, SLA deadline, and working approve/reject action links.

### Tests for User Story 1

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [x] T018 [P] [US1] Write integration test for approval request creation → email queued → SMTP delivery flow, including action link token generation and idempotency (duplicate event does not send duplicate email) in `tests/integration/test_email_integration.py`

### Implementation for User Story 1

- [x] T019 [P] [US1] Create `approval_request.html` and `approval_request.txt` email templates with variables: `new_hire_name`, `new_hire_email`, `role`, `business_unit`, `team`, `resource_type`, `resource_id`, `access_level`, `justification`, `sla_deadline`, `approve_url`, `reject_url`, `unsubscribe_url` in `prompts/email/approval_request.html` and `prompts/email/approval_request.txt` per contracts/email-templates.md Section 1
- [x] T020 [US1] Create `src/api/routes/email.py` with `GET /api/approvals/{request_id}/action` endpoint (validate signed token via `SignedTokenManager`, check token expiry and approval status, process approve action, return HTML confirmation page or JSON; for reject action render rejection reason form) and `POST /api/approvals/{request_id}/action` endpoint (accept form-urlencoded or JSON, validate token, require `rejection_reason` 1-2000 chars, call existing `ApprovalManager.decide()`) per contracts/email-api.md Sections 3-4. Register routes in `src/api/main.py`.
- [x] T021 [US1] Modify `src/approval/manager.py` to emit `approval_request_created` event with full context (new hire details, resource details, approver email, SLA deadline, correlation_id) to the event bus when a new approval request is created, triggering the email notification service
- [x] T022 [US1] Wire `approval_request_created` event handler in `EmailNotificationService` to render `approval_request` template with signed approve/reject URLs, create `EmailNotification` record with idempotency key, and enqueue for delivery in `src/email/service.py`

**Checkpoint**: At this point, managers receive email notifications for new approval requests with working one-click action links. This is the MVP — deploy/demo ready.

---

## Phase 4: User Story 2 — Escalation Recipients Receive Email Alerts at Each Level (Priority: P1)

**Goal**: When an approval request breaches its SLA and escalates, the new escalation approver receives an email alert with escalation context, urgency formatting, and action links.

**Independent Test**: Create an approval request, allow it to breach the Level 1 SLA (4 hours), and verify the Level 2 escalation recipient receives an email within 2 minutes with escalation context, time-pending indicator, and action links.

### Tests for User Story 2

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [x] T023 [P] [US2] Write unit tests for escalation email template rendering (L2 with `hours_pending` and `original_approver`, L3 with `escalation_history` timeline, expiration with `total_hours_pending`) in `tests/unit/test_email_templates.py`
- [x] T024 [P] [US2] Write integration test for escalation L1→L2 → email delivery and approval expiration → multi-recipient email delivery in `tests/integration/test_email_integration.py`

### Implementation for User Story 2

- [x] T025 [P] [US2] Create `escalation_l2.html/.txt` templates (escalation banner, urgency context with `hours_pending`, `original_approver`, approve/reject buttons) and `escalation_l3.html/.txt` templates (urgent red-accent header, full `escalation_history` timeline table, approve/reject buttons) in `prompts/email/` per contracts/email-templates.md Sections 2-3
- [x] T026 [P] [US2] Create `expiration.html/.txt` template with expiration summary, `total_hours_pending`, `escalation_history` timeline, and next-steps guidance in `prompts/email/expiration.html` and `prompts/email/expiration.txt` per contracts/email-templates.md Section 4
- [x] T027 [US2] Modify `src/approval/escalation.py` to emit `approval_escalated` event (with `escalation_level`, `new_approver_email`, `hours_pending`, `original_approver`, `escalation_history`) on level change (L1→L2, L2→L3) and emit `approval_expired` event (to original manager, new hire, IT admin) when request expires after L3
- [x] T028 [US2] Wire `approval_escalated` and `approval_expired` event handlers in `EmailNotificationService`: select template by escalation level (L2→`escalation_l2`, L3→`escalation_l3`), assemble escalation timeline data, generate signed action URLs for new approver, handle multi-recipient expiration emails in `src/email/service.py`

**Checkpoint**: Escalation emails delivered at each tier with increasing urgency. Expiration emails reach all relevant parties.

---

## Phase 5: User Story 3 — New Hire Receives Email Updates on Approval Status (Priority: P2)

**Goal**: New hires receive informational emails at key approval milestones: request submitted (pending), approved, rejected, and onboarding complete.

**Independent Test**: Run an onboarding session that requires approval, approve it, and verify the new hire receives emails at each milestone (approval pending, approved, onboarding complete).

### Tests for User Story 3

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [x] T029 [P] [US3] Write unit tests for new hire notification templates (status_pending with `estimated_timeline`, approval_approved with `approved_by`, approval_rejected with `rejection_reason`, onboarding_summary with `provisioned_resources` list and `rejected_items` list) in `tests/unit/test_email_templates.py`

### Implementation for User Story 3

- [x] T030 [P] [US3] Create `status_pending.html/.txt` template (reassuring tone, `estimated_timeline` from SLA, no-action-needed message) in `prompts/email/` per contracts/email-templates.md Section 7
- [x] T031 [P] [US3] Create `approval_approved.html/.txt` template (positive tone, resource details, `approved_by`) and `approval_rejected.html/.txt` template (neutral tone, `rejection_reason` quote, next-steps contact info) in `prompts/email/` per contracts/email-templates.md Sections 5-6
- [x] T032 [P] [US3] Create `onboarding_summary.html/.txt` template (welcome message, `provisioned_resources` table, conditional `rejected_items` section, `time_to_ready`, getting-started links) in `prompts/email/` per contracts/email-templates.md Section 8
- [x] T033 [US3] Modify `src/approval/manager.py` to emit `approval_status_pending` event on approval request submission (new hire email, `estimated_timeline`) and emit `approval_decided` event on approve/reject decision (new hire email, decision, reason if rejected, `approved_by`/`rejected_by`)
- [x] T034 [US3] Wire `approval_status_pending`, `approval_decided`, and `session_completed` event handlers in `EmailNotificationService` to render appropriate new hire templates and enqueue delivery in `src/email/service.py`

**Checkpoint**: New hires are informed at every milestone without checking the portal. All User Stories 1-3 functional.

---

## Phase 6: User Story 4 — Users Manage Email Notification Preferences (Priority: P3)

**Goal**: Users can enable/disable email notifications, customize per-event-type preferences, and opt into digest mode for batched email delivery.

**Independent Test**: Change a manager's email preference to "disabled", trigger an approval request, and verify no email is sent while the Teams DM still delivers.

### Tests for User Story 4

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [x] T035 [P] [US4] Write unit tests for email preference CRUD (get/update preferences, opt-out enforcement, digest mode toggle, interval validation 15-1440 range, default opt-out model when `email_event_types` is NULL) and digest processor (batch collection, interval check, consolidated rendering) in `tests/unit/test_email_preferences.py`

### Implementation for User Story 4

- [x] T036 [P] [US4] Create `digest_summary.html/.txt` template (greeting, high-priority events section, chronological event list with type badge/summary/action_url, digest mode footer note) in `prompts/email/digest_summary.html` and `prompts/email/digest_summary.txt` per contracts/email-templates.md Section 9
- [x] T037 [US4] Implement `GET /api/email/preferences` and `POST /api/email/preferences` endpoints (JWT auth, validate event type keys, validate digest interval range 15-1440, return response envelope) in `src/api/routes/email.py` per contracts/email-api.md Sections 1-2
- [x] T038 [US4] Implement `POST /api/email/unsubscribe` endpoint (validate signed token, set `email_enabled=false` and `email_declined=true`, return confirmation, no JWT required) in `src/api/routes/email.py` per contracts/email-api.md Section 5
- [x] T039 [US4] Implement `DigestProcessor` background task: 60-second polling loop, query `digest_pending` notifications grouped by `recipient_email`, check per-user digest interval elapsed, render `digest_summary` template with consolidated events, enqueue single digest email, mark individual notifications as processed in `src/email/digest.py` per research.md R-010
- [x] T040 [US4] Register `DigestProcessor` in FastAPI lifespan (startup creates task, shutdown cancels gracefully), wire digest-mode routing in `EmailNotificationService` (set `status=digest_pending` when user has `email_digest_enabled=true`) in `src/api/main.py` and `src/email/service.py`

**Checkpoint**: Full preference management and digest mode operational. All four user stories independently functional.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Admin tooling, frontend components, observability, and final validation

- [x] T041 [P] Implement `GET /api/email/metrics` admin-only endpoint (JWT auth + admin role check, aggregate 24h sent/failed/bounced/suppressed counts, queue depth, delivery rate %, avg delivery time, circuit breaker status) in `src/api/routes/email.py` per contracts/email-api.md Section 6
- [x] T042 [P] Create `EmailMetricsPanel.tsx` admin dashboard component displaying delivery stats, circuit breaker status, and queue depth in `src/ui/src/components/admin/EmailMetricsPanel.tsx`
- [x] T043 [P] Create `EmailPreferences.tsx` page with email toggle, per-event-type checkboxes, digest mode toggle, and interval selector calling `GET/POST /api/email/preferences` in `src/ui/src/pages/EmailPreferences.tsx`
- [x] T044 Add OpenTelemetry spans for `email_render`, `email_send`, `email_retry`, `email_bounce` lifecycle events in `src/email/sender.py` and `src/email/service.py` per Constitution Principle V
- [x] T045 Run full test suite (`python -m pytest tests/unit/test_email_*.py tests/integration/test_email_integration.py -v --cov=src/email --cov-report=term-missing`), verify >90% coverage for `src/email/`, fix any failures
- [x] T046 Code cleanup: verify all type annotations pass `mypy --strict` on `src/email/`, run `ruff check src/email/`, validate quickstart.md setup end-to-end with MailHog per quickstart.md

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion — BLOCKS all user stories
- **User Story 1 (Phase 3)**: Depends on Foundational (Phase 2) — no dependencies on other stories
- **User Story 2 (Phase 4)**: Depends on Foundational (Phase 2) — no dependencies on other stories
- **User Story 3 (Phase 5)**: Depends on Foundational (Phase 2) — no dependencies on other stories
- **User Story 4 (Phase 6)**: Depends on Foundational (Phase 2) — no dependencies on other stories
- **Polish (Phase 7)**: Depends on all user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: Can start after Phase 2 — independent. Adds `approval_request_created` event + action link endpoints.
- **User Story 2 (P1)**: Can start after Phase 2 — independent. Adds `approval_escalated` + `approval_expired` events. Uses existing escalation timer infrastructure.
- **User Story 3 (P2)**: Can start after Phase 2 — independent. Adds `approval_status_pending`, `approval_decided`, `session_completed` event handlers. Uses existing approval decision events.
- **User Story 4 (P3)**: Can start after Phase 2 — independent. Adds preference management endpoints + digest background processor.

### Within Each User Story

- Tests MUST be written and FAIL before implementation
- Templates can be created in parallel with tests (different files)
- Event emitters (approval/manager.py, approval/escalation.py) before service wiring
- Service wiring after templates and event emitters are ready

### Parallel Opportunities

- **Phase 1**: T003 (migration) runs in parallel with T001-T002
- **Phase 2**: T004-T007 (all tests) run in parallel; T008-T010 (models, config, tokens) run in parallel; T014 (base layout) runs in parallel with T011-T013
- **Phase 3**: T018 (test) and T019 (template) run in parallel
- **Phase 4**: T023-T024 (tests) run in parallel; T025-T026 (templates) run in parallel
- **Phase 5**: T029 (test) and T030-T032 (templates) all run in parallel
- **Phase 6**: T035 (test) and T036 (template) run in parallel
- **Phase 7**: T041-T043 all run in parallel (different files)
- **Cross-story**: US1, US2, US3, US4 can all proceed in parallel after Phase 2 (if team capacity allows)

---

## Parallel Example: User Story 1

```bash
# Launch test and template in parallel:
Task: T018 "Integration test for approval request email flow in tests/integration/test_email_integration.py"
Task: T019 "Create approval_request templates in prompts/email/"

# Then sequentially (same or dependent files):
Task: T020 "Action link endpoints in src/api/routes/email.py"
Task: T021 "Emit event from src/approval/manager.py"
Task: T022 "Wire event handler in src/email/service.py"
```

## Parallel Example: User Story 2

```bash
# Launch tests in parallel:
Task: T023 "Unit tests for escalation templates in tests/unit/test_email_templates.py"
Task: T024 "Integration test for escalation email flow in tests/integration/test_email_integration.py"

# Launch templates in parallel:
Task: T025 "Create escalation_l2 and escalation_l3 templates in prompts/email/"
Task: T026 "Create expiration template in prompts/email/"

# Then sequentially:
Task: T027 "Emit events from src/approval/escalation.py"
Task: T028 "Wire event handlers in src/email/service.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (T001-T003)
2. Complete Phase 2: Foundational (T004-T017) — CRITICAL, blocks all stories
3. Complete Phase 3: User Story 1 (T018-T022)
4. **STOP and VALIDATE**: Trigger an approval request, verify manager receives email with working action links
5. Deploy/demo if ready

### Incremental Delivery

1. Setup + Foundational → Email infrastructure operational
2. Add User Story 1 → Managers get approval emails with action links → Deploy/Demo (MVP!)
3. Add User Story 2 → Escalation emails at L2/L3/expiry → Deploy/Demo
4. Add User Story 3 → New hires get status updates → Deploy/Demo
5. Add User Story 4 → Preference management + digest mode → Deploy/Demo
6. Polish → Admin metrics, frontend, observability → Final release

### Parallel Team Strategy

With multiple developers:

1. Team completes Setup + Foundational together
2. Once Foundational is done:
   - Developer A: User Story 1 (approval request emails)
   - Developer B: User Story 2 (escalation emails)
   - Developer C: User Story 3 (new hire status emails)
   - Developer D: User Story 4 (preferences + digest)
3. Stories complete and integrate independently
4. Team collaborates on Polish phase

---

## Notes

- [P] tasks = different files, no dependencies on incomplete tasks
- [Story] label maps task to specific user story for traceability
- Each user story is independently completable and testable
- Verify tests fail before implementing (Red-Green-Refactor per Constitution III)
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
- All email failures are fire-and-forget (FR-010) — never block the onboarding pipeline
- Use MailHog (`docker run -d -p 1025:1025 -p 8025:8025 mailhog/mailhog`) for local email testing
