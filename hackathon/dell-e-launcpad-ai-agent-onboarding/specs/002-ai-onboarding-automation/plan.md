# Implementation Plan: AI-Powered Employee Onboarding Automation

**Branch**: `002-ai-onboarding-automation` | **Date**: 2026-03-26 | **Spec**: `/specs/002-ai-onboarding-automation/spec.md`
**Input**: Feature specification from `/specs/002-ai-onboarding-automation/spec.md`

**Note**: This template is filled in by the `/speckit.plan` command. See `.specify/templates/plan-template.md` for the execution workflow.

## Summary

AI-powered employee onboarding automation that reduces new hire setup time from days to hours. The system uses a 4-agent CrewAI pipeline (Orchestrator, Provisioning, Compliance, Notification) coordinating across IAM, GitHub, Nexus (VM provisioning + automated environment setup), and Microsoft Teams to automatically provision identity groups, code repository access, development VMs with full environment setup, and collaboration channels. Newly provisioned Nexus VMs are automatically configured via SSH — the Provisioning Agent waits for VM readiness (two-phase: API status poll + SSH probe), auto-detects the OS, then runs `VMSetup.run_full_setup()` which executes steps 1-7 sequentially (system update, certs, Git, Docker, Python, Java, Maven), then runs steps 8-11 **in parallel** via `asyncio.gather()` (Go binary download, Node.js via nvm, kubectl, Kafka CLI — 4 independent binary-download steps tagged with `parallel_group="tool_downloads"`), then runs steps 12+ sequentially (repo clone, make targets). The `SetupStep` dataclass uses a `parallel_group` field to declaratively tag concurrent steps, executed by `_execute_parallel_group()`. Checkpoint/resume support covers both sequential and parallel steps. The implementation follows a saga pattern with compensation-based rollback, idempotent provisioning, 3-level approval escalation for privileged access, dry-run simulation mode, personalized onboarding checklists, and an immutable audit trail for SOX/GDPR compliance.

## Technical Context

**Language/Version**: Python 3.11+
**Primary Dependencies**: CrewAI 1.8.1+ (agent orchestration), FastAPI 0.111.0 (REST API), OpenAI GPT-4o (LLM), Pydantic 2.7+ (data validation), tenacity 8.3+ (retry), structlog 24.2+ (logging), httpx 0.27+ (HTTP client), Paramiko (SSH for VM setup), Playwright (Nexus browser automation)
**Storage**: PostgreSQL 16 (via asyncpg 0.29+, SQLAlchemy 1.4+, Alembic 1.13+ migrations). The app auto-creates the database and applies pending migrations on first connection (`ensure_database_exists()` + `Database.ensure_schema()` with `_applied_migrations` tracking), eliminating the need for Docker pre-setup of the database.
**Testing**: pytest 8.2+ with pytest-asyncio 0.23+, pytest-cov 5.0+, respx 0.21+ (HTTP mocking), factory-boy 3.3+ (fixtures), faker 25.0+ (test data)
**Target Platform**: Linux server (Docker container, python:3.11-slim), deployed via Docker Compose (PostgreSQL 16 + pgAdmin + app)
**Project Type**: Web service (multi-agent AI system with REST API)
**Performance Goals**: p50 <200ms, p95 <500ms, p99 <1s API latency; 50 concurrent onboarding sessions; VM setup <15 minutes
**Constraints**: <512MB resident memory; API timeout <30s per external call; circuit breaker opens after 5 failures; retry max 3 with exponential backoff (1s, 4s, 16s)
**Scale/Scope**: 50 concurrent sessions; 4 external integrations (IAM, GitHub, Nexus, Teams); 6 database tables; 13-state session lifecycle; 22 functional requirements; 8 user stories

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Principle | Status | Assessment |
|---|-----------|--------|------------|
| I | Saga-First Resilience | PASS | Spec FR-011 mandates rollback instructions before execution; FR-012 requires 3 retries with exponential backoff; FR-013 requires circuit breakers per system. Existing `src/saga/` module implements compensation, idempotency, and circuit breakers. |
| II | Idempotency by Design | PASS | Spec FR-010 mandates unique deduplication keys in format `{session}:{task_type}:{resource}`. Existing `IdempotencyManager` and UNIQUE constraint on `provisioning_tasks.idempotency_key`. |
| III | Test-First Quality & Standards | PASS | Existing 17 unit test files with pytest + pytest-asyncio. Constitution requires >80% overall, >90% new modules. Test infrastructure (respx, factory-boy, faker) is in place. CI gating, test categorization, and flaky test policy defined. |
| IV | 100% Audit Trail | PASS | Spec FR-014 mandates immutable audit log with session_id, actor, action, resource, system, status, correlation_id, timestamp. Existing `audit_log` table and `AuditLogger` class. |
| V | Observability-Driven Operations | PASS | OpenTelemetry SDK + instrumentation (FastAPI, asyncpg) in requirements. structlog for JSON logging. Constitution requires distributed tracing and metrics dashboards. |
| VI | State Machine Integrity | PASS | Spec FR-002 mandates explicit lifecycle states with valid transitions. Existing `SessionStateMachine` with 13 states and `VALID_TRANSITIONS` map. |
| VII | Least-Privilege Security | PASS | Spec FR-019 mandates rejecting grants not in entitlement matrix. FR-005/FR-006 require approval gates for privileged access. Existing `GuardrailsValidator` prevents hallucinated grants. |
| VIII | Code Quality Standards | PASS | Constitution requires ruff linting, mypy strict typing, PEP 8, cyclomatic complexity <15, no dead code. All code uses async/await, Pydantic models, type annotations. |
| IX | User Experience Consistency | PASS | Spec FR-017 mandates real-time notifications. API follows REST conventions with uniform response envelope. Version-controlled prompt templates in `/prompts/`. |
| X | Performance Requirements | PASS | Spec SC-005 requires 50 concurrent sessions. SC-009 requires VM setup <15 minutes. Constitution requires p50 <200ms API latency, <512MB memory, indexed queries. |

**Gate Result**: ALL PASS. No violations requiring justification. Proceeding to Phase 0.

## Project Structure

### Documentation (this feature)

```text
specs/002-ai-onboarding-automation/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output
│   ├── rest-api.md      # REST API contracts
│   └── agent-tools.md   # Agent tool interface contracts
└── tasks.md             # Phase 2 output (NOT created by /speckit.plan)
```

### Source Code (repository root)

```text
dell-e-launcpad-ai-agent-onboarding/
├── src/
│   ├── agents/              # 4 CrewAI agents + orchestration
│   │   ├── crew.py          # OnboardingCrew coordinator (Crew + Task wiring)
│   │   ├── crewai_tools.py  # CrewAI BaseTool wrappers for async services
│   │   │                    # Includes: review_compliance, provision_standard_grants,
│   │   │                    # setup_provisioned_vms, submit_privileged_approvals, etc.
│   │   ├── orchestrator.py  # Session lifecycle, LLM dialog
│   │   ├── provisioning.py  # IAM, GitHub, Nexus, Teams provisioning + VM env setup via SSH
│   │   ├── compliance.py    # Policy validation, guardrails
│   │   └── notification.py  # Teams DMs, approvals, status updates
│   ├── api/                 # FastAPI REST API
│   │   ├── main.py          # App, middleware, lifespan
│   │   ├── deps.py          # Dependency injection
│   │   ├── schemas.py       # Pydantic request/response models
│   │   └── routes/          # Endpoint handlers
│   │       ├── sessions.py
│   │       ├── approvals.py
│   │       ├── checklist.py
│   │       ├── entitlements.py
│   │       └── audit.py
│   ├── db/                  # Database layer
│   │   ├── models.py        # Pydantic data models
│   │   ├── repository.py    # Data access layer (includes ensure_database_exists(dsn), Database.ensure_schema())
│   │   └── migrations/      # SQL migration files (idempotent — IF NOT EXISTS)
│   ├── session/             # Session management
│   │   ├── state_machine.py # 13-state machine with valid transitions
│   │   └── manager.py       # Session CRUD + state transitions
│   ├── policy/              # Policy engine
│   │   └── engine.py        # Entitlement matrix lookup, AccessPlan
│   ├── approval/            # Approval workflow
│   │   ├── manager.py       # Approval CRUD, approve/reject
│   │   └── escalation.py    # 3-level SLA escalation
│   ├── audit/               # Audit logging
│   │   └── logger.py        # Immutable append-only audit log
│   ├── checklist/           # Onboarding checklist
│   │   ├── generator.py     # Role-specific checklist generation
│   │   └── verifier.py      # Auto-verify SSH, commits
│   ├── saga/                # Saga pattern & compensation
│   │   ├── compensation.py  # Rollback orchestration
│   │   ├── compensation_actions.py  # Rollback implementations
│   │   └── idempotency.py   # Deduplication keys
│   ├── dryrun/              # Dry-run simulation
│   │   └── simulator.py     # Simulate without real API calls
│   ├── llm/                 # LLM configuration
│   │   ├── config.py        # Model config, prompt loading
│   │   └── guardrails.py    # Parameter validation
│   └── tools/               # External system integrations
│       ├── iam_tool.py      # IAM (OAuth 2.0)
│       ├── github_tool.py   # GitHub (PAT)
│       ├── nexus_tool.py    # Nexus REST API + wait_for_vm_ready
│       ├── nexus_browser.py # Nexus Playwright automation
│       ├── teams_tool.py    # Teams (Graph API)
│       ├── vm_setup.py      # SSH-based VM env setup (parallel binary downloads via asyncio.gather, checkpoint/resume)
│       ├── circuit_breaker.py
│       └── retry.py
├── prompts/                 # Version-controlled LLM prompts
├── tests/
│   └── unit/                # 17 existing unit test files
├── Dockerfile               # Multi-stage build
├── docker-compose.yml       # PostgreSQL + pgAdmin + app
├── requirements.txt         # Python dependencies
└── pytest.ini               # Test configuration
```

**Structure Decision**: Single project layout (Option 1 from template). The existing codebase already follows this structure with `src/` for source, `tests/` for tests, and clear module boundaries. No changes to project structure needed.

## Complexity Tracking

> No violations detected. Constitution Check passed all 10 gates without deviation.
