## 1. Project Foundation & Repository Setup

- [ ] 1.1 [docs] Initialize Python project structure: `src/agents/`, `src/tools/`, `src/db/`, `src/api/`, `src/ui/`, `prompts/`, `tests/`
- [ ] 1.2 [docs] Create `requirements.txt` with pinned versions: crewai, openai, asyncpg, fastapi, uvicorn, pydantic, python-dotenv, opentelemetry-sdk
- [ ] 1.3 [docs] Create `docker-compose.yml` for local dev: postgres, app service, pgadmin
- [ ] 1.4 [docs] Create `.env.example` with all required env vars: DB_URL, OPENAI_API_KEY, IAM_API_URL, GITHUB_TOKEN, NEXUS_API_URL, NEXUS_BACKOFFICE_URL, NEXUS_BEARER_TOKEN, NEXUS_USERNAME, NEXUS_PASSWORD, TEAMS_WEBHOOK_URL, VM_SETUP_* timeouts, VM_* software versions, DOCKER_REGISTRY_*, INPUT_TIMEOUT_SECS
- [ ] 1.5 [docs] Create `README.md` with setup instructions, architecture overview, and Phase 0 PoC guide

## 2. Database Schema & Migrations

- [ ] 2.1 [db] Create `src/db/migrations/001_initial_schema.sql` with all 6 tables: `entitlement_matrix`, `onboarding_sessions`, `audit_log`, `approval_requests`, `provisioning_tasks`, `onboarding_checklist`
- [ ] 2.2 [db] Create `src/db/migrations/002_indexes.sql` with all indexes from spec (idx_audit_session, idx_audit_correlation, idx_approval_status, idx_task_session, idx_task_idempotency, idx_checklist_session)
- [ ] 2.3 [db] Create `src/db/models.py` with Pydantic models for all 6 tables
- [ ] 2.4 [db] Create `src/db/repository.py` with async CRUD operations for each table using asyncpg
- [ ] 2.5 [db] Seed `entitlement_matrix` with sample data: 3 roles (backend-engineer, data-engineer, devops), 2 BUs, standard + privileged grants
- [ ] 2.6 [test] Write unit tests for all repository functions with a test PostgreSQL instance

## 3. LLM Configuration & Prompt Templates

- [ ] 3.1 [agent] Create `src/llm/config.py` with GPT-4o client (temp=0.2 for decisions, 0.7 for conversation) and GPT-3.5-turbo fallback
- [ ] 3.2 [agent] Create `prompts/onboarding_intake.md` — system prompt for role/team/BU profiling intake
- [ ] 3.3 [agent] Create `prompts/access_proposal.md` — prompt template for presenting proposed grants for confirmation
- [ ] 3.4 [agent] Create `prompts/approval_request.md` — prompt template for formatting approval requests for managers
- [ ] 3.5 [agent] Create `prompts/error_recovery.md` — prompt template for handling failures gracefully in conversation
- [ ] 3.6 [agent] Create `src/llm/guardrails.py` — output validation layer that checks all tool-call parameters against known resources from entitlement matrix before execution
- [ ] 3.7 [test] Write unit tests for guardrails: valid resource names pass, unknown names are rejected

## 4. Core Agent Framework (CrewAI)

- [ ] 4.1 [agent] Create `src/agents/orchestrator.py` — Onboarding Orchestrator Agent with tools: session_db, llm; manages state machine transitions
- [ ] 4.2 [agent] Create `src/agents/provisioning.py` — Access Provisioning Agent with tools: iam_tool, github_tool, nexus_tool, teams_tool; executes tasks per entitlement matrix
- [ ] 4.3 [agent] Create `src/agents/compliance.py` — Compliance Agent with tools: policy_db, audit_log; validates every proposed grant before execution
- [ ] 4.4 [agent] Create `src/agents/notification.py` — Notification Agent with tools: teams_api, email_api; sends approvals, status updates, escalations
- [ ] 4.5 [agent] Create `src/agents/crew.py` — CrewAI Crew definition wiring all 4 agents in sequential pipeline with handoffs
- [ ] 4.6 [test] Write integration tests for agent pipeline: mock all tools, verify sequential handoff order and Compliance Agent review before every provisioning action

## 5. Session State Machine

- [ ] 5.1 [agent] Create `src/session/state_machine.py` — SessionStateMachine class with all 13 states (INITIATED, PROFILING, POLICY_LOOKUP, DRY_RUN_REVIEW, APPROVAL_PENDING, ESCALATED, PROVISIONING, VERIFICATION, COMPLETED, FAILED, PARTIALLY_COMPLETED, RETRY, ARCHIVED) and valid transitions
- [ ] 5.2 [agent] Create `src/session/manager.py` — SessionManager with: create_session (with deduplication), get_session, transition_state, archive_session
- [ ] 5.3 [db] Add state transition logging to `audit_log` on every SessionStateMachine transition with correlation_id
- [ ] 5.4 [test] Write unit tests for all valid and invalid state transitions; verify FAILED triggers compensation

## 6. Policy Engine

- [ ] 6.1 [agent] Create `src/policy/engine.py` — PolicyEngine class with: lookup_entitlements(role, bu, team), validate_grant(grant, entitlement_row), split_access_plan(grants) → (standard, privileged)
- [ ] 6.2 [agent] Implement least-privilege enforcement: reject any grant not in entitlement matrix; log violation to audit_log
- [ ] 6.3 [agent] Implement time-based access: schedule revocation job using APScheduler when duration_days is set; send 24h expiry reminder via Notification Agent
- [ ] 6.4 [test] Write unit tests for PolicyEngine: valid grants pass, unknown grants rejected, access level escalation blocked, split_access_plan returns correct groups

## 7. API Integrations (Tools)

- [ ] 7.1 [integration] Create `src/tools/iam_tool.py` — IAM API tool: add_user_to_group(user_id, group_id), remove_user_from_group, verify_membership; OAuth 2.0 auth; circuit breaker + retry
- [ ] 7.2 [integration] Create `src/tools/github_tool.py` — GitHub API tool: grant_repo_access(user, repo, level), revoke_repo_access, add_team_member, generate_ssh_key, add_ssh_key_to_profile; circuit breaker + retry
- [ ] 7.3 [integration] Create `src/tools/nexus_tool.py` — Nexus Infrastructure Management tool: provision_vm(spec), destroy_vm(reservation_id), get_vm_status, list_catalog, list_reservations; supports Ubuntu + OpenSUSE via backoffice REST API with Bearer token auth; circuit breaker + retry
- [ ] 7.3b [integration] Create `src/tools/nexus_browser.py` — Nexus browser automation tool: Playwright + Xvfb headless Okta SSO login → catalog navigation → reservation form fill → submission; auto-detects VM IP from portal
- [ ] 7.3c [integration] Create `src/tools/nexus_cookie_auth.py` — Cookie-based Nexus auth: interactive headed browser for manual SSO login, cookies saved to `.nexus_cookies.json` for reuse
- [ ] 7.3d [integration] Create `src/tools/vm_setup.py` — VMSetup tool: SSH-based full dev environment install (system packages, Dell CA certs, Git, Docker, Python, Java 21, Maven, Go, Node.js, kubectl, Kafka CLI); OSConfig dataclass per OS (Ubuntu, OpenSUSE); checkpoint-based resume; interactive credential forwarding; configurable timeouts and software versions via .env
- [ ] 7.4 [integration] Create `src/tools/teams_tool.py` — Teams API tool: add_to_channel(user, channel), send_dm(user, message), send_adaptive_card(user, card), post_channel_message; circuit breaker + retry
- [ ] 7.5 [integration] Create `src/tools/circuit_breaker.py` — CircuitBreaker class: opens after 5 consecutive failures, half-open after 60s, per-system state
- [ ] 7.6 [integration] Create `src/tools/retry.py` — retry decorator with exponential backoff: max 3 retries, delays 1s/4s/16s
- [ ] 7.7 [test] Write unit tests for each tool with WireMock/responses mocks; test circuit breaker state transitions; test retry exhaustion

## 8. Idempotency & Saga Compensation

- [ ] 8.1 [agent] Create `src/saga/idempotency.py` — IdempotencyManager: check_and_create_task(session_id, task_type, target_resource) → returns existing task if idempotency_key exists, else creates new
- [ ] 8.2 [agent] Create `src/saga/compensation.py` — SagaCompensator: store_compensation_action(task_id, action_json), execute_compensation(session_id) → runs all compensation actions in reverse order
- [ ] 8.3 [agent] Implement compensation matrix in `src/saga/compensation_actions.py`: remove_iam_group, revoke_github_access, remove_teams_channel, destroy_nexus_vm, revoke_ssh_key
- [ ] 8.4 [agent] Implement partial completion logic: classify tasks as critical/non-critical; non-critical failures → PARTIALLY_COMPLETED; critical failures → FAILED + full compensation
- [ ] 8.5 [test] Write integration tests for saga: simulate step-3-of-5 failure, verify compensation executes steps 2, 1 in reverse order; verify idempotency prevents duplicate provisioning on retry

## 9. Approval Workflow

- [ ] 9.1 [agent] Create `src/approval/manager.py` — ApprovalManager: create_approval_request(session_id, grant, approver_email), approve(request_id, note), reject(request_id, note), check_sla_breaches()
- [ ] 9.2 [agent] Implement 3-level escalation in `src/approval/escalation.py`: Level 1 (0-4h) → direct manager, Level 2 (4-8h) → skip-level + IT lead, Level 3 (8h+) → auto-approve standard + alert security
- [ ] 9.3 [agent] Create APScheduler job to run `check_sla_breaches()` every 15 minutes and trigger escalation as needed
- [ ] 9.4 [agent] Log every approval decision (approve/reject/escalate/expire) to `audit_log` via Compliance Agent
- [ ] 9.5 [test] Write unit tests for ApprovalManager; write integration test for escalation: mock time progression, verify level transitions and notifications sent

## 10. Audit Trail & Observability

- [ ] 10.1 [agent] Create `src/audit/logger.py` — AuditLogger: log_action(session_id, action, actor, actor_type, target_resource, target_system, status, details, correlation_id); append-only, no updates/deletes
- [ ] 10.2 [agent] Integrate OpenTelemetry: add tracing spans to all agent actions, API calls, and state transitions; propagate correlation_id as span attribute
- [ ] 10.3 [api] Create `GET /api/audit` endpoint: filter by session_id, actor, target_system, status, date range, correlation_id; support JSON and CSV export
- [ ] 10.4 [api] Create `POST /api/sessions/{id}/rollback` endpoint: RBAC-gated (rollback permission), preview mode + confirm mode; executes SagaCompensator.execute_compensation
- [ ] 10.5 [test] Write unit tests for AuditLogger: verify append-only, verify all required fields present; write integration test for rollback endpoint

## 11. Dry-Run Mode

- [ ] 11.1 [agent] Add `dry_run: bool` flag to session creation; when True, all provisioning tool calls are intercepted and return simulated responses
- [ ] 11.2 [agent] Create `src/dryrun/simulator.py` — DryRunSimulator: simulate_grant(grant) → returns simulated result without API call; generate_grant_preview_report(session_id) → structured report with justification
- [ ] 11.3 [agent] Implement compliance pre-check in dry-run: run PolicyEngine validation and flag violations with severity (BLOCK/WARN) in the preview report
- [ ] 11.4 [agent] Implement diff report: compare current access state (empty for new hires) vs proposed post-onboarding state, formatted per system
- [ ] 11.5 [test] Write unit tests for DryRunSimulator: verify no real API calls made, verify grant preview report contains all grants with justification, verify violations flagged correctly

## 12. Onboarding Checklist

- [ ] 12.1 [agent] Create `src/checklist/generator.py` — ChecklistGenerator: generate_checklist(session_id, role, team, bu) → creates standard + role-specific items in `onboarding_checklist`
- [ ] 12.2 [agent] Create `src/checklist/verifier.py` — ChecklistVerifier: verify_ssh_connection(vm_ip, user), verify_github_commit(github_user, repos), verify_teams_membership(user, channels); marks items complete with verified_by=agent
- [ ] 12.3 [agent] Create APScheduler job to run ChecklistVerifier every 10 minutes for active sessions
- [ ] 12.4 [agent] Implement 48h reminder: send Teams/email to manager if manual checklist items remain pending after 48h
- [ ] 12.5 [test] Write unit tests for ChecklistGenerator: verify correct items generated per role; write unit tests for ChecklistVerifier with mocked SSH/GitHub/Teams responses

## 13. REST API Layer

- [ ] 13.1 [api] Create FastAPI app in `src/api/main.py` with health endpoints: `GET /health`, `GET /ready`, `GET /metrics`
- [ ] 13.2 [api] Create `POST /api/sessions` — create or resume onboarding session (with deduplication)
- [ ] 13.3 [api] Create `GET /api/sessions/{id}` — get session status, state, and provisioning task summary
- [ ] 13.4 [api] Create `POST /api/sessions/{id}/chat` — send message to Onboarding Orchestrator Agent; returns agent response
- [ ] 13.5 [api] Create `GET /api/sessions/{id}/checklist` — get checklist items with status
- [ ] 13.6 [api] Create `POST /api/sessions/{id}/checklist/{item_id}/complete` — manual sign-off on checklist item
- [ ] 13.7 [api] Create `GET /api/approvals` — list pending approvals for a manager (filter by approver_email)
- [ ] 13.8 [api] Create `POST /api/approvals/{id}/decide` — approve or reject with optional note
- [ ] 13.9 [api] Create `GET /api/entitlements` — list entitlement matrix rows with filter by role/bu/team
- [ ] 13.10 [api] Create `POST /api/entitlements` — create new entitlement row (RBAC: policy_admin)
- [ ] 13.11 [api] Add OAuth 2.0 middleware for all endpoints; add RBAC decorator for privileged endpoints
- [ ] 13.12 [test] Write integration tests for all API endpoints using FastAPI TestClient; test RBAC enforcement

## 14. React UI — New Hire Portal

- [ ] 14.1 [ui] Initialize React + TypeScript app in `src/ui/` with Vite; install: react-query, zustand, tailwindcss, shadcn/ui, lucide-react
- [ ] 14.2 [ui] Create `ChatInterface` component: message history, input box, real-time status update cards via WebSocket/SSE
- [ ] 14.3 [ui] Create `ProgressDashboard` component: completion percentage bar, checklist items with status icons, provisioned resources list with links
- [ ] 14.4 [ui] Create `ResourceHub` component: repo links, VM SSH instructions, Teams channel links, runbooks
- [ ] 14.5 [ui] Create `FAQSection` component: searchable FAQ with relevance ranking
- [ ] 14.6 [test] Write Playwright E2E tests: new hire opens portal, sends first message, sees provisioning status update, views checklist

## 15. React UI — Manager Dashboard

- [ ] 15.1 [ui] Create `TeamOnboardingStatus` component: table of active sessions with state, completion %, elapsed time, link to detail
- [ ] 15.2 [ui] Create `ApprovalQueue` component: sorted by escalation level then time pending; approve/reject buttons with optional note field
- [ ] 15.3 [ui] Create `PolicyMatrixManager` component: table view of entitlement rows for manager's team; add/edit/deactivate rows (policy_admin only)
- [ ] 15.4 [ui] Create `AnalyticsDashboard` component: time-to-first-commit avg, automation rate, ticket reduction; date range filter
- [ ] 15.5 [test] Write Playwright E2E tests: manager views approval queue, approves request, sees session status update

## 16. React UI — IT Admin Console

- [ ] 16.1 [ui] Create `SystemHealthPanel` component: green/yellow/red status per component, last-checked timestamp, link to error logs
- [ ] 16.2 [ui] Create `EntitlementMatrixAdmin` component: full CRUD for entitlement_matrix; CSV bulk import with validation report
- [ ] 16.3 [ui] Create `AuditLogViewer` component: searchable/filterable audit log table; JSON and CSV export
- [ ] 16.4 [ui] Create `EmergencyRollback` component: session selector, rollback preview list, confirm button, real-time rollback progress
- [ ] 16.5 [ui] Create `FAQManager` component: create/edit/delete FAQ entries
- [ ] 16.6 [test] Write Playwright E2E tests: IT admin views audit log, filters by session, exports CSV; IT admin previews and confirms rollback

## 17. Containerization & Deployment

- [ ] 17.1 [docs] Create `Dockerfile` for backend (multi-stage: builder + runtime, non-root user)
- [ ] 17.2 [docs] Create `Dockerfile` for frontend (multi-stage: node builder + nginx runtime)
- [ ] 17.3 [docs] Create `helm/` chart with values for dev/staging/production environments
- [ ] 17.4 [docs] Create `terraform/` modules for PostgreSQL, blob storage, and network configuration
- [ ] 17.5 [docs] Create `.github/workflows/ci.yml` with pipeline stages: lint → unit tests → integration tests → security scan → build → deploy to staging → smoke tests → manual gate → deploy to production

## 18. Integration & E2E Testing

- [ ] 18.1 [test] Create `tests/integration/` with WireMock/responses stubs for IAM, GitHub, Nexus, Teams APIs
- [ ] 18.2 [test] Write full happy-path E2E test: trigger session → profiling → policy lookup → standard grants → approval → privileged grant → VM provisioning → checklist → COMPLETED
- [ ] 18.3 [test] Write saga compensation E2E test: simulate Nexus VM failure at step 3, verify IAM and GitHub grants are rolled back
- [ ] 18.4 [test] Write idempotency E2E test: trigger same session twice, verify no duplicate provisioning tasks created
- [ ] 18.5 [test] Write approval escalation E2E test: mock time progression, verify 3-level escalation fires correctly
- [ ] 18.6 [test] Write dry-run E2E test: verify no real API calls made, verify grant preview report and diff report generated correctly
- [ ] 18.7 [test] Write load test with k6: 50 concurrent sessions, verify p95 response time < 2s for chat, < 5min for standard provisioning
