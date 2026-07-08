# Research: AI-Powered Employee Onboarding Automation

**Feature Branch**: `002-ai-onboarding-automation`
**Date**: 2026-03-26
**Status**: Complete

## Research Summary

No NEEDS CLARIFICATION items were identified in the Technical Context — the existing codebase provides all necessary technology choices, patterns, and infrastructure. Research focused on validating existing patterns against the feature spec requirements, identifying gaps, and documenting decisions for each major integration and architectural concern.

---

## 1. Multi-Agent Orchestration (CrewAI)

**Decision**: Continue using CrewAI 1.8.1+ as the agent orchestration framework.

**Rationale**: CrewAI is already integrated and proven in the codebase (`src/agents/crew.py`). The 4-agent pipeline (Orchestrator, Provisioning, Compliance, Notification) maps directly to the separation of concerns required by the spec. CrewAI supports sequential and hierarchical task execution, tool binding, and LLM configuration per agent.

**Alternatives Considered**:
- **LangGraph**: More flexible state machine control, but would require rewriting all agent definitions and tool bindings. The existing CrewAI integration is stable and well-tested.
- **AutoGen**: Better for multi-turn conversations but less suited for deterministic pipeline orchestration. The onboarding workflow is largely procedural, not conversational.
- **Custom orchestrator**: Maximum control but high maintenance burden. CrewAI already handles tool dispatch, error propagation, and agent coordination.

**Gap Identified**: The spec requires concurrent provisioning of independent grants (FR-004). CrewAI's default sequential task execution may need to be supplemented with `asyncio.gather()` for parallel provisioning tasks within the Provisioning Agent. This is an implementation detail, not a framework change. **Update**: This pattern has been implemented in `VMSetup.run_full_setup()` — the `SetupStep` dataclass now has a `parallel_group` field, and steps tagged with the same group (e.g., `"tool_downloads"`) are executed concurrently via `_execute_parallel_group()` using `asyncio.gather()`. Steps 8-11 of the VM setup (Go, Node.js, kubectl, Kafka — 4 independent binary-download steps) run in parallel.

---

## 2. Saga Pattern & Compensation

**Decision**: Retain the existing saga implementation in `src/saga/` with no architectural changes needed.

**Rationale**: The existing implementation already satisfies the constitution's Saga-First Resilience principle:
- `SagaCompensator` executes rollbacks in reverse order (FR-011)
- `compensation_actions.py` has idempotent rollback implementations
- `IdempotencyManager` uses `{session_id}:{task_type}:{target_resource}` keys (FR-010)
- Compensation actions stored in `provisioning_tasks.compensation_action` JSONB before execution

**Alternatives Considered**:
- **Temporal.io**: Enterprise-grade workflow orchestration with built-in saga support. Overkill for current scale (50 concurrent sessions) and would introduce significant infrastructure complexity.
- **Database-backed outbox pattern**: More reliable for eventual consistency but adds complexity without clear benefit given the current synchronous compensation model.

**Gap Identified**: None. The spec's rollback requirements (US-4) are fully covered by the existing saga module. Emergency rollback (FR-022) routes through the same `SagaCompensator` with an admin-triggered entry point.

---

## 3. Approval Workflow & Escalation

**Decision**: Use the existing 3-level escalation model with APScheduler for SLA timeout detection.

**Rationale**: The spec defines a clear escalation chain (FR-006):
- Level 1 (0-4h): Direct manager approves/rejects
- Level 2 (4-8h): Skip-level manager + IT lead
- Level 3 (8h+): Auto-approve standard grants + security alert

The existing `EscalationService` (`src/approval/escalation.py`) implements this chain. APScheduler (already in requirements) can trigger periodic SLA checks.

**Alternatives Considered**:
- **Celery Beat**: More robust for distributed task scheduling, but introduces Redis/RabbitMQ dependency. APScheduler is sufficient for the current single-instance deployment.
- **Database polling**: Simpler but less responsive. A scheduled job every 60 seconds provides acceptable granularity for 4-hour SLA windows.

**Gap Identified**: The approval request table has `expires_at` but the periodic SLA checker that triggers escalation needs to be implemented as a background task. This is a task-level gap, not an architectural one.

---

## 4. VM Provisioning via Nexus

**Decision**: Continue with the dual-auth approach (REST API + Playwright browser automation) for Nexus integration.

**Rationale**: The existing codebase supports three authentication methods for Nexus:
1. Bearer token via REST API (`nexus_tool.py`) — primary, fastest
2. Okta SSO via Playwright (`nexus_browser.py`) — fallback when bearer token is unavailable
3. Cookie-based auth (`nexus_cookie_auth.py`) — manual login reuse

The spec (US-3) requires VM provisioning with OS auto-detection (Ubuntu 24.04/22.04, OpenSUSE Leap 15.x). The existing `vm_setup.py` (1600+ lines) already handles all of this including checkpoint-based resume (FR-009).

**Alternatives Considered**:
- **Terraform provider**: Would standardize infrastructure-as-code but Nexus doesn't have an official Terraform provider. Custom provider development is out of scope.
- **Direct API only**: Simpler but some Nexus operations require browser interaction through the portal. Keeping Playwright as fallback ensures reliability.

**Gap Identified**: The spec requires rollback on VM provisioning failure (US-3, acceptance scenario 5). The existing `compensation_actions.py` should include a `terminate_vm` action that calls `nexus_tool.terminate_vm()`. This needs verification during implementation.

---

## 5. External Integration Patterns

**Decision**: Maintain per-system circuit breakers, retry decorators, and tool abstraction layer.

**Rationale**: Each external system (IAM, GitHub, Nexus, Teams) has its own tool class in `src/tools/` with:
- Circuit breaker (5 failures → open, 60s half-open) per constitution
- Retry with exponential backoff (1s, 4s, 16s) per FR-012
- Idempotency checks before mutation per FR-010

| System | Auth Method | Existing Tool | Compensation Action |
|--------|-------------|---------------|---------------------|
| IAM | OAuth 2.0 client credentials | `iam_tool.py` | `remove_user_from_group` |
| GitHub | Personal Access Token | `github_tool.py` | `revoke_repo_access` |
| Nexus | Bearer token / Okta SSO | `nexus_tool.py` + `nexus_browser.py` | `terminate_vm` |
| Teams | OAuth 2.0 (Graph API) | `teams_tool.py` | `remove_from_channel` |

**Alternatives Considered**:
- **Unified API gateway**: Would centralize auth and retry logic but adds latency and a single point of failure. Per-tool circuit breakers provide better isolation.
- **Event-driven integration**: Publish provisioning events to a message queue. Would improve decoupling but the current request-reply pattern is simpler and sufficient for 50 concurrent sessions.

---

## 6. Database & Data Model

**Decision**: Continue with PostgreSQL 16, asyncpg, and raw SQL migrations (no ORM for queries).

**Rationale**: The existing schema (6 tables in `001_initial_schema.sql`) covers all entities from the spec. SQLAlchemy is listed in requirements but the codebase primarily uses asyncpg with raw SQL for performance. Pydantic models in `src/db/models.py` handle validation.

**Alternatives Considered**:
- **SQLAlchemy ORM (async)**: Would provide object mapping but adds overhead. The existing raw SQL + Pydantic pattern is faster and more predictable for the query patterns used (mostly lookups by session_id, employee_id, or composite keys).
- **Event sourcing**: Would provide a complete history of state changes. The audit log already serves this purpose without the complexity of event replay.

**Gap Identified**: The spec introduces time-based access grants (FR-020) with auto-expiration and manager notification 24h before expiry. The `entitlement_matrix` table has `duration_days` but there's no scheduled job to check for expiring grants. This needs a new background task.

**Update (auto-create DB)**: The application now auto-creates the database and applies migrations on startup. `ensure_database_exists(dsn)` in `src/db/repository.py` creates the database if missing, `Database.ensure_schema()` applies pending migrations tracked via an `_applied_migrations` table, and `get_db()` in `src/api/deps.py` invokes both on first connection. Migration 005 made idempotent (`IF NOT EXISTS`). This eliminates the Docker pre-setup requirement for the database.

---

## 7. Dry-Run Mode

**Decision**: Use the existing `DryRunSimulator` with no architectural changes.

**Rationale**: The spec (FR-016, US-5) requires simulating the entire workflow without real API calls. The existing `DryRunSimulator` (`src/dryrun/simulator.py`) intercepts provisioning calls and returns simulated results. The `onboarding_sessions.dry_run` flag and `provisioning_tasks.status = 'simulated'` state are already in the schema.

**Alternatives Considered**:
- **Feature flag per tool**: More granular control but more complex. A session-level dry-run flag is simpler and matches the spec's model.
- **Separate dry-run endpoint**: Would duplicate the workflow code. Using the same endpoint with a `dry_run` parameter keeps the code DRY.

---

## 8. Checklist & Progress Tracking

**Decision**: Use the existing checklist infrastructure with auto-verification hooks.

**Rationale**: The spec (FR-015, US-6) requires personalized checklists with auto-verified and manual items. The existing `ChecklistGenerator` produces role-specific items and the `ChecklistVerifier` can auto-check SSH connectivity and first commits.

**Gap Identified**: The 48-hour notification for incomplete required items (US-6, acceptance scenario 4) needs a scheduled background task similar to the approval SLA checker.

---

## 9. Notification Delivery

**Decision**: Microsoft Teams via Graph API as the primary notification channel.

**Rationale**: The spec (FR-017) requires real-time status notifications and one-click approval buttons. The existing `TeamsTool` supports DMs, channel messages, and adaptive cards for approval actions. Webhook fallback is available via `TEAMS_WEBHOOK_URL`.

**Alternatives Considered**:
- **Email as primary**: More universally accessible but slower delivery and no interactive buttons. Teams is the organization's primary collaboration platform.
- **Multi-channel (Teams + Email + Slack)**: Better coverage but increases complexity. The spec doesn't require multi-channel; Teams is sufficient per the assumptions section.

**Gap Identified**: Notification failures must not abort the provisioning pipeline (edge case in spec). The existing notification agent needs a fire-and-forget pattern with failure logging but no retry-induced delay on the critical path.

---

## 10. Security & Compliance

**Decision**: OAuth 2.0 for external API access, mTLS for internal service-to-service (future), RBAC at API endpoints.

**Rationale**: The constitution mandates OAuth 2.0, mTLS, RBAC, and secrets management. The existing codebase uses:
- OAuth 2.0 client credentials for IAM and Teams
- PAT for GitHub (standard for GitHub API automation)
- Bearer token / Okta SSO for Nexus
- python-jose for JWT validation
- passlib for password hashing

**Gap Identified**: The `.env` file must be in `.gitignore` (constitution requirement). Verify this is enforced. Secrets in environment variables should be loaded via `pydantic-settings` (already in use) and never logged.

---

## Research Conclusions

### No Architectural Changes Required

The existing codebase architecture fully supports the feature spec. All 22 functional requirements map to existing modules or straightforward extensions of existing patterns.

### Implementation Gaps (Task-Level)

| # | Gap | Module | Priority |
|---|-----|--------|----------|
| 1 | Parallel provisioning within ProvisioningAgent | `src/agents/provisioning.py`, `src/tools/vm_setup.py` | P1 — **Implemented**: `VMSetup` uses `SetupStep.parallel_group` + `_execute_parallel_group()` + `asyncio.gather()` for parallel binary downloads (steps 8-11: Go, Node.js, kubectl, Kafka) |
| 2 | Approval SLA timeout checker (background task) | `src/approval/escalation.py` | P1 |
| 3 | VM terminate compensation action verification | `src/saga/compensation_actions.py` | P1 |
| 4 | Time-based grant expiration checker | `src/policy/engine.py` | P2 |
| 5 | 48-hour checklist incomplete notification | `src/checklist/verifier.py` | P2 |
| 6 | Notification fire-and-forget (non-blocking) | `src/agents/notification.py` | P2 |
| 7 | `.gitignore` verification for `.env` | Repository root | P1 |
| 8 | Auto-create database and apply migrations on startup | `src/db/repository.py`, `src/api/deps.py` | P1 — **Implemented**: `ensure_database_exists(dsn)` + `Database.ensure_schema()` with `_applied_migrations` tracking table; idempotent migrations (`IF NOT EXISTS`); invoked by `get_db()` on first connection |

### Technology Stack Confirmed

No new dependencies are required. All features can be implemented using the existing technology stack (Python 3.11, CrewAI, FastAPI, PostgreSQL 16, asyncpg, OpenTelemetry, pytest).
