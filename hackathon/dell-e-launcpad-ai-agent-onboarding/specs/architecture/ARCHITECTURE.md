# LaunchPad AI Agent for Onboarding — Architecture Decision Records

> **Version:** 1.0.0
> **Last Updated:** 2026-04-10
> **Status:** Living Document
> **Maintainers:** DCM Platform Engineering

---

## Table of Contents

1. [System Context Diagram](#1-system-context-diagram)
2. [Component Architecture](#2-component-architecture)
3. [Data Flow Diagram](#3-data-flow-diagram)
4. [State Machine Diagram](#4-state-machine-diagram)
5. [Database ER Diagram](#5-database-er-diagram)
6. [Event-Driven Architecture](#6-event-driven-architecture)
7. [Saga Compensation Pattern](#7-saga-compensation-pattern)
8. [Security Architecture](#8-security-architecture)
9. [Key Architecture Decisions (ADRs)](#9-key-architecture-decisions-adrs)
10. [LabVM Setup — Nexus UI Integration](#10-labvm-setup--nexus-ui-integration)
11. [Deployment Architecture](#11-deployment-architecture)

---

## 1. System Context Diagram

The LaunchPad AI Agent for Onboarding automates employee onboarding across
Dell's enterprise ecosystem. Three user personas interact with a React SPA
that communicates with a FastAPI backend orchestrating a multi-agent AI pipeline.

```mermaid
graph TD
    NH((New Hire)) -->|Chat, Progress,<br/>Access Requests,<br/>Checklist, FAQ| SPA
    MG((Manager)) -->|Approvals,<br/>Analytics,<br/>Team Status| SPA
    IT((IT Admin)) -->|Audit, Rollback,<br/>Entitlements,<br/>System Health| SPA

    SPA[React SPA<br/>TypeScript + Vite<br/>TailwindCSS<br/>Port 3000/5173]

    SPA -->|HTTP REST / JSON API<br/>WebSocket ws://| API

    API[FastAPI Backend<br/>Uvicorn ASGI<br/>Port 8089 (dev) / 8000 (container)<br/>CrewAI 4-Agent Pipeline]

    API --> PG[(PostgreSQL 16<br/>asyncpg)]
    API --> OAI[OpenAI<br/>GPT-4o / GPT-3.5]
    API --> IAM[IAM SSO<br/>OAuth2]
    API --> GH[GitHub GHE<br/>REST API]
    API --> NX[Nexus VMs<br/>REST API]
    API --> TM[Teams<br/>Graph API<br/>Webhook]
    API --> SN[ServiceNow<br/>Catalog<br/>Mock/Real]
    API --> SM[SMTP Email<br/>aiosmtplib<br/>async sender]
```

### External System Descriptions

| System       | Protocol   | Purpose                                      | Source File                          |
|-------------|------------|----------------------------------------------|--------------------------------------|
| PostgreSQL  | asyncpg    | Persistent storage, ACID transactions        | `src/db/repository.py`               |
| OpenAI      | HTTPS      | LLM profiling, conversation, error recovery  | `src/llm/config.py`                  |
| IAM/SSO     | OAuth2     | Identity group membership management         | `src/tools/iam_tool.py`              |
| GitHub      | REST API   | Repository access, team membership, SSH keys | `src/tools/github_tool.py`           |
| Nexus       | REST API   | VM provisioning and lifecycle management     | `src/tools/nexus_tool.py`            |
| Teams       | Graph API  | Channel membership, DMs, Adaptive Cards      | `src/tools/teams_tool.py`            |
| ServiceNow  | REST API   | Service catalog, access request tickets      | `src/servicenow/mock_client.py`      |
| SMTP        | aiosmtplib | Email notifications, approval escalation     | `src/email/sender.py`                |

---

## 2. Component Architecture

The system follows a strict layered architecture with clear dependency flow
from top (Presentation) to bottom (Data). Each layer only depends on the
layer directly below it.

```mermaid
graph TD
    subgraph PRESENTATION["Presentation Layer — React 18 + TypeScript + TailwindCSS + Vite"]
        subgraph NH_UI["New Hire"]
            ChatInterface
            ProgressDash[ProgressDashboard]
            AccessReqDash[AccessRequestDashboard]
            ResourceHub
            FAQSection
            EmailPrefs[EmailPreferences]
            AccessGuide
        end
        subgraph MG_UI["Manager"]
            ApprovalQ[ApprovalQueue]
            TeamStatus[TeamOnboardingStatus]
            Analytics[AnalyticsDashboard]
            PolicyMatrix[PolicyMatrixManager]
        end
        subgraph IT_UI["IT Admin"]
            SystemHealth[SystemHealthPanel]
            AuditLog[AuditLogViewer]
            Entitlements[EntitlementMatrixAdmin]
            EmergencyRB[EmergencyRollback]
            FAQManager
            EmailMetrics[EmailMetricsPanel]
        end
        subgraph SHARED_UI["Shared"]
            Layout
            StatusBadge
            ConnectionStat[ConnectionStatus]
            ReconnToast[ReconnectionToast]
            PushPrompt
        end
        WS_Client[RealtimeWebSocket<br/>src/ui/lib/ws.ts]
        ZStore[Zustand Store<br/>stores/]
        RQuery[React Query<br/>hooks/queries]
    end

    PRESENTATION -->|HTTP REST / WebSocket / SSE| API_LAYER

    subgraph API_LAYER["API Layer — FastAPI + Uvicorn ASGI + CORS + Correlation-ID Middleware"]
        sessions["/api/sessions"]
        approvals["/api/approvals"]
        checklist["/api/checklist"]
        entitlements_api["/api/entitlements"]
        audit_api["/api/audit"]
        email_api["/api/email"]
        ws_api["/ws WebSocket"]
        sn_api["/api/service-catalog"]
        events_api["/api/events/stream SSE"]
        health_api["/health /ready /metrics"]
        realtime_api["/api/realtime/metrics<br/>/api/push/*<br/>/api/notifications/prefs"]
    end

    API_LAYER --> AGENT_LAYER

    subgraph AGENT_LAYER["Agent Layer — CrewAI 4-Agent Pipeline (OnboardingCrew)"]
        ORC[Orchestrator Agent<br/>LLM Profiling, Conversation<br/>Error Recovery, Plan Proposal]
        PROV[Provisioning Agent<br/>Grant IAM/GH/Nexus/Teams<br/>VM Setup via SSH<br/>Circuit Breaker, Retry w/ Backoff]
        COMP[Compliance Agent<br/>Policy Validation<br/>Guardrails Enforcement<br/>Least-Privilege Check]
        NOTIF[Notification Agent<br/>Email approval requests<br/>Teams DMs/Adaptive Cards<br/>Manager notifications]
    end

    AGENT_LAYER --> DOMAIN_LAYER

    subgraph DOMAIN_LAYER["Domain Layer — Core Business Logic"]
        SM_D[SessionManager<br/>create/resume/transition<br/>state machine]
        PE[PolicyEngine<br/>build_access_plan<br/>validate_grant]
        AM[ApprovalManager<br/>create/approve/reject<br/>escalate, SLA check]
        CG[ChecklistGenerator<br/>generate items<br/>auto-verify per role/BU]
        SC_D[SagaCompensator<br/>execute rollback<br/>reverse ordering, audit]
        DRS[DryRunSimulator<br/>simulate access plan<br/>no side effects]
        AL[AuditLogger<br/>append-only<br/>correlation ID]
        EB[EventBus<br/>in-process async<br/>topic pub/sub, 500ms batch]
    end

    DOMAIN_LAYER --> INTEGRATION_LAYER

    subgraph INTEGRATION_LAYER["Integration Layer — External System Adapters (all with CircuitBreaker + Retry)"]
        IAMTool[IAMTool<br/>add/remove user from group]
        GHTool[GitHubTool<br/>grant/revoke repo/team access, SSH keys]
        NXTool[NexusTool<br/>provision/destroy VM, status, catalog<br/>wait_for_vm_ready (API + SSH)]
        VMSetup[VMSetup<br/>SSH-based dev environment install<br/>Steps 1-7 sequential, steps 8-11<br/>parallel binary downloads via asyncio.gather<br/>— Go, Node.js/nvm, kubectl, Kafka —<br/>checkpoint/resume, SetupStep.parallel_group]
        TMTool[TeamsTool<br/>add/remove channel, send DM/card]
        SNCl[ServiceNow Client<br/>order_now, add_cart, submit, status]
        SMTPSend[AsyncSMTPSender<br/>aiosmtplib, multipart MIME<br/>retry w/ backoff, OpenTelemetry]
        CB[CircuitBreaker<br/>5-failure thresh, 60s recovery<br/>half-open probe, per-system]
        CA[CompensationActions<br/>remove_iam_group, revoke_github<br/>destroy_nexus_vm, remove_teams]
    end

    INTEGRATION_LAYER --> DATA_LAYER

    subgraph DATA_LAYER["Data Layer — PostgreSQL 16 + asyncpg Pool + Repository Pattern"]
        SessionRepo[SessionRepository<br/>TaskRepository<br/>EmailRepository<br/>SNAccessReqRepo]
        AuditRepo[AuditRepository<br/>ApprovalRepository<br/>PushSubRepository<br/>SNServiceCatalog]
        EntitleRepo[EntitlementRepository<br/>ChecklistRepository<br/>NotifPrefRepository<br/>Database pool]
    end
```

---

## 3. Data Flow Diagram

The onboarding pipeline follows a linear progression through well-defined
states, with branching for dry-run simulations and privileged access approvals.

```mermaid
flowchart TD
    A[Manager / IT Admin<br/>creates session] -->|POST /api/sessions| B[API Layer]
    B --> C[SessionManager<br/>create_or_resume]

    C --> D[1. INITIATED<br/>Session created<br/>correlation_id assigned]
    D --> E[2. PROFILING<br/>OrchestratorAgent<br/>LLM conversation]

    NewHire((New Hire)) <-->|Chat messages /<br/>AI responses| E

    E --> F[3. POLICY_LOOKUP<br/>PolicyEngine queries<br/>entitlement_matrix<br/>for role/BU/team]

    F -->|dry_run = true| G[4. DRY_RUN_REVIEW<br/>DryRunSimulator<br/>simulate_plan<br/>No side effects]
    G --> DONE_DRY[COMPLETED<br/>Simulated results returned]

    F -->|live mode| H[ComplianceAgent<br/>review_access_plan<br/>GuardrailsValidation]

    H -->|standard grants| PROV_STEP
    H -->|privileged grants| I[5. APPROVAL_PENDING<br/>ApprovalManager<br/>create_request<br/>NotificationAgent<br/>emails manager]

    I -->|approved| PROV_STEP
    I -->|SLA breach| J[6. ESCALATED<br/>escalation_level++<br/>re-notify]
    J --> PROV_STEP

    PROV_STEP[7. PROVISIONING<br/>ProvisioningAgent<br/>IAMTool / GitHubTool<br/>NexusTool / TeamsTool<br/>+ compensation action<br/>+ idempotency key]

    PROV_STEP -->|nexus_vm grants| VM_SETUP
    VM_SETUP[7b. VM SETUP<br/>wait_for_vm_ready<br/>API poll + SSH probe<br/>VMSetup.run_full_setup<br/>Steps 1-7 sequential,<br/>steps 8-11 parallel via asyncio.gather<br/>4 binary downloads concurrently,<br/>steps 12+ sequential verification]

    PROV_STEP -->|success| K[8. VERIFICATION<br/>ChecklistVerifier<br/>verify_all_auto]
    VM_SETUP -->|success / skipped| K
    PROV_STEP -->|failure| L[FAILED<br/>SagaCompensator<br/>execute_compensation<br/>Reverse-order rollback]

    K --> M[9. COMPLETED<br/>or PARTIALLY_COMPLETED<br/>NotificationAgent sends<br/>summary email + Teams DM]
```

### Flow Summary Table

| Step | State              | Component              | Key Action                                       |
|------|--------------------|------------------------|--------------------------------------------------|
| 1    | INITIATED          | SessionManager         | Create session, assign correlation_id             |
| 2    | PROFILING          | OrchestratorAgent      | LLM-driven intake conversation                   |
| 3    | POLICY_LOOKUP      | PolicyEngine           | Query entitlement_matrix for role/BU/team         |
| 4a   | DRY_RUN_REVIEW     | DryRunSimulator        | Simulate plan (no side effects)                   |
| 4b   | (compliance)       | ComplianceAgent        | Validate grants against policy + guardrails       |
| 5    | APPROVAL_PENDING   | ApprovalManager        | Create approval requests for privileged grants    |
| 6    | ESCALATED          | EscalationService      | Auto-escalate after 4-hour SLA breach             |
| 7    | PROVISIONING       | ProvisioningAgent      | Execute grants via tool adapters                  |
| 7b   | (vm_setup)         | ProvisioningAgent      | Wait for VM readiness, run VMSetup via SSH (steps 1-7 sequential, steps 8-11 **parallel**, steps 12+ sequential) |
| 8    | VERIFICATION       | ChecklistVerifier      | Auto-verify provisioned resources                 |
| 9    | COMPLETED          | NotificationAgent      | Notify all parties, generate checklist summary    |

---

## 4. State Machine Diagram

The session lifecycle is governed by a formal state machine with 13 states
and strictly validated transitions. Terminal states prevent further mutations.

**Source:** `src/session/state_machine.py`

```mermaid
stateDiagram-v2
    [*] --> INITIATED

    INITIATED --> PROFILING
    INITIATED --> FAILED

    PROFILING --> POLICY_LOOKUP
    PROFILING --> FAILED

    POLICY_LOOKUP --> DRY_RUN_REVIEW
    POLICY_LOOKUP --> APPROVAL_PENDING
    POLICY_LOOKUP --> PROVISIONING
    POLICY_LOOKUP --> FAILED

    DRY_RUN_REVIEW --> APPROVAL_PENDING
    DRY_RUN_REVIEW --> PROVISIONING
    DRY_RUN_REVIEW --> COMPLETED
    DRY_RUN_REVIEW --> FAILED

    APPROVAL_PENDING --> PROVISIONING
    APPROVAL_PENDING --> PARTIALLY_COMPLETED
    APPROVAL_PENDING --> ESCALATED
    APPROVAL_PENDING --> FAILED

    ESCALATED --> PROVISIONING
    ESCALATED --> PARTIALLY_COMPLETED
    ESCALATED --> FAILED

    PROVISIONING --> VERIFICATION
    PROVISIONING --> PARTIALLY_COMPLETED
    PROVISIONING --> FAILED

    VERIFICATION --> COMPLETED
    VERIFICATION --> PARTIALLY_COMPLETED
    VERIFICATION --> FAILED

    FAILED --> RETRY
    FAILED --> ARCHIVED

    RETRY --> PROFILING
    RETRY --> POLICY_LOOKUP
    RETRY --> APPROVAL_PENDING
    RETRY --> PROVISIONING
    RETRY --> FAILED

    COMPLETED --> ARCHIVED
    PARTIALLY_COMPLETED --> ARCHIVED
    ARCHIVED --> [*]

    state COMPLETED {
        [*] --> terminal_complete: All resources provisioned
    }
    state PARTIALLY_COMPLETED {
        [*] --> terminal_partial: Some resources failed/pending
    }
    state ARCHIVED {
        [*] --> terminal_archived: Session finalized, read-only
    }
```

### State Transition Table

| From State           | Valid Transitions                                              |
|----------------------|----------------------------------------------------------------|
| INITIATED            | PROFILING, FAILED                                              |
| PROFILING            | POLICY_LOOKUP, FAILED                                          |
| POLICY_LOOKUP        | DRY_RUN_REVIEW, APPROVAL_PENDING, PROVISIONING, FAILED        |
| DRY_RUN_REVIEW       | APPROVAL_PENDING, PROVISIONING, COMPLETED, FAILED             |
| APPROVAL_PENDING     | PROVISIONING, PARTIALLY_COMPLETED, ESCALATED, FAILED          |
| ESCALATED            | PROVISIONING, PARTIALLY_COMPLETED, FAILED                     |
| PROVISIONING         | VERIFICATION, PARTIALLY_COMPLETED, FAILED                     |
| VERIFICATION         | COMPLETED, PARTIALLY_COMPLETED, FAILED                        |
| FAILED               | RETRY, ARCHIVED                                                |
| RETRY                | PROFILING, POLICY_LOOKUP, APPROVAL_PENDING, PROVISIONING, FAILED |
| COMPLETED            | ARCHIVED                                                       |
| PARTIALLY_COMPLETED  | ARCHIVED                                                       |
| ARCHIVED             | *(terminal — no transitions)*                                  |

### Terminal States
- **COMPLETED** — All resources provisioned and verified
- **PARTIALLY_COMPLETED** — Some resources provisioned, others failed/pending
- **ARCHIVED** — Session finalized and read-only

---

## 5. Database ER Diagram

The system uses 12 tables across 6 SQL migrations. All tables use PostgreSQL
with `uuid-ossp` extension for UUID primary keys.

**Source:** `src/db/migrations/001-006_*.sql`, `src/db/models.py`

```mermaid
erDiagram
    entitlement_matrix {
        SERIAL id PK
        VARCHAR role
        VARCHAR business_unit
        VARCHAR team
        VARCHAR resource_type
        VARCHAR resource_id
        VARCHAR access_level
        BOOL approval_required
        INT duration_days
        BOOL is_active
        TIMESTAMP created_at
        TIMESTAMP updated_at
    }

    onboarding_sessions {
        UUID id PK
        VARCHAR employee_id
        VARCHAR email
        VARCHAR role
        VARCHAR business_unit
        VARCHAR team
        VARCHAR status
        BOOL dry_run
        UUID correlation_id
        TIMESTAMP started_at
        TIMESTAMP completed_at
        VARCHAR created_by
        BOOL archived
    }

    audit_log {
        SERIAL id PK
        UUID session_id FK
        VARCHAR action
        VARCHAR actor
        VARCHAR actor_type
        VARCHAR target_resource
        VARCHAR target_system
        VARCHAR status
        JSONB details
        INT rollback_ref FK
        UUID correlation_id
        TIMESTAMP created_at
    }

    approval_requests {
        UUID id PK
        UUID session_id FK
        VARCHAR resource_type
        VARCHAR resource_id
        VARCHAR access_level
        TEXT justification
        VARCHAR approver_email
        INT escalation_level
        VARCHAR status
        TIMESTAMP decided_at
        TEXT decision_note
        TIMESTAMP expires_at
        TIMESTAMP created_at
    }

    provisioning_tasks {
        UUID id PK
        UUID session_id FK
        VARCHAR task_type
        VARCHAR target_system
        VARCHAR target_resource
        VARCHAR status
        BOOL is_critical
        VARCHAR idempotency_key UK
        INT retry_count
        INT max_retries
        TEXT error_message
        JSONB result
        JSONB compensation_action
        TIMESTAMP started_at
        TIMESTAMP completed_at
        TIMESTAMP created_at
    }

    onboarding_checklist {
        SERIAL id PK
        UUID session_id FK
        VARCHAR item_name
        VARCHAR category
        BOOL is_required
        BOOL is_auto_verifiable
        VARCHAR status
        VARCHAR verified_by
        TIMESTAMP verified_at
        TEXT notes
        TIMESTAMP created_at
    }

    email_notifications {
        UUID id PK
        VARCHAR idempotency_key UK
        VARCHAR recipient_email
        TEXT subject
        TEXT body_html
        TEXT body_text
        VARCHAR template_id
        VARCHAR event_type
        UUID approval_request_id FK
        UUID session_id FK
        VARCHAR status
        INT retry_count
        INT max_retries
        TIMESTAMP scheduled_at
        TIMESTAMP sent_at
        TIMESTAMP created_at
        UUID correlation_id
    }

    email_delivery_log {
        SERIAL id PK
        UUID notification_id FK
        INT attempt_number
        VARCHAR status
        INT smtp_response_code
        TEXT error_message
        TIMESTAMP created_at
    }

    push_subscriptions {
        UUID id PK
        VARCHAR user_id
        TEXT endpoint UK
        TEXT p256dh_key
        TEXT auth_key
        TEXT user_agent
        TIMESTAMPTZ created_at
        TIMESTAMPTZ expires_at
        BOOL is_active
    }

    notification_preferences {
        UUID id PK
        VARCHAR user_id UK
        BOOL push_enabled
        TIMESTAMPTZ push_prompted_at
        BOOL push_declined
        BOOL email_enabled
        BOOL email_declined
        JSONB email_event_types
        BOOL email_digest_enabled
        INT email_digest_interval
        TIMESTAMPTZ updated_at
    }

    sn_service_catalog {
        SERIAL id PK
        VARCHAR name
        TEXT description
        VARCHAR icon
        VARCHAR category
        VARCHAR servicenow_catalog_item
        VARCHAR servicenow_item_sys_id
        VARCHAR environment_url
        JSONB request_template
        JSONB display_config
        TEXT user_editable_fields
        BOOL active
        TIMESTAMP created_at
    }

    sn_access_requests {
        SERIAL id PK
        VARCHAR requester_id
        INT service_id FK
        VARCHAR ticket_id
        VARCHAR ritm_id
        VARCHAR status
        VARCHAR servicenow_state
        JSONB request_payload
        JSONB response_payload
        TIMESTAMP created_at
        TIMESTAMP updated_at
    }

    onboarding_sessions ||--o{ audit_log : "has many"
    onboarding_sessions ||--o{ approval_requests : "has many"
    onboarding_sessions ||--o{ provisioning_tasks : "has many"
    onboarding_sessions ||--o{ onboarding_checklist : "has many"
    onboarding_sessions ||--o{ email_notifications : "has many"
    approval_requests ||--o{ email_notifications : "triggers"
    email_notifications ||--o{ email_delivery_log : "has delivery attempts"
    audit_log ||--o| audit_log : "rollback_ref self-reference"
    sn_service_catalog ||--o{ sn_access_requests : "catalog item"
```

### Migration History

| Migration | Tables Created                                        | Feature   |
|-----------|-------------------------------------------------------|-----------|
| 001       | entitlement_matrix, onboarding_sessions, audit_log,   | Core      |
|           | approval_requests, provisioning_tasks,                |           |
|           | onboarding_checklist                                  |           |
| 002       | *(indexes only)*                                      | Core      |
| 003       | *(seed data)*                                         | Core      |
| 004       | push_subscriptions, notification_preferences          | Feature 3 |
| 005       | email_notifications, email_delivery_log,              | Feature 4 |
|           | ALTER notification_preferences                        |           |
| 006       | sn_service_catalog, sn_access_requests + seed data    | Feature 5 |

> **Note:** Migration 005 was made idempotent — all `CREATE TABLE` statements use `IF NOT EXISTS` and all `ALTER TABLE ... ADD COLUMN` statements use `ADD COLUMN IF NOT EXISTS`. This allows the migration to be safely re-applied (e.g., by the auto-migration system described below).

### Database Auto-Initialization

**Source:** `src/db/repository.py`, `src/api/deps.py`

The application now auto-creates the database and applies all pending migrations
on first connection, removing the hard dependency on Docker's `initdb.d/` mechanism.
This means the app works **both with and without Docker** — if Docker already
created the database, the auto-create is a no-op; if running locally without
Docker, the database and tables are created automatically.

**Startup flow:**

```mermaid
sequenceDiagram
    participant App as FastAPI Startup<br/>(get_db in src/api/deps.py)
    participant EDB as ensure_database_exists()<br/>(src/db/repository.py)
    participant PG as PostgreSQL<br/>(postgres maintenance DB)
    participant DB as Target Database<br/>(launchpad_db)
    participant ES as Database.ensure_schema()

    App->>EDB: 1. ensure_database_exists(dsn)
    EDB->>EDB: Parse DSN → extract database name
    EDB->>PG: Connect to 'postgres' maintenance database
    EDB->>PG: SELECT 1 FROM pg_database WHERE datname = 'launchpad_db'
    alt Database does not exist
        EDB->>PG: CREATE DATABASE launchpad_db
    end
    EDB-->>App: Database exists (created or pre-existing)

    App->>DB: 2. Connect to target database
    App->>ES: 3. Database.ensure_schema()
    ES->>DB: CREATE TABLE IF NOT EXISTS _applied_migrations<br/>(name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ)
    ES->>ES: Read all *.sql files from src/db/migrations/<br/>in alphabetical order
    loop For each migration file
        ES->>DB: SELECT 1 FROM _applied_migrations WHERE name = ?
        alt Not yet applied
            ES->>DB: Execute migration SQL
            ES->>DB: INSERT INTO _applied_migrations (name, applied_at)
        end
    end
    ES-->>App: Schema up to date
```

**Key components:**

| Component | Location | Description |
|-----------|----------|-------------|
| `ensure_database_exists(dsn)` | `src/db/repository.py` | Parses DSN to extract database name, connects to `postgres` maintenance database, runs `CREATE DATABASE` if target doesn't exist |
| `Database.ensure_schema()` | `src/db/repository.py` | Creates `_applied_migrations` tracking table, reads all `*.sql` files from `src/db/migrations/` in alphabetical order, skips already-applied migrations, executes pending ones and records them |
| `get_db()` | `src/api/deps.py` | Calls both `ensure_database_exists()` and `Database.ensure_schema()` on first connection; wrapped in try/except so the app still starts if the DB was pre-created by Docker |

**The `_applied_migrations` table:**

```sql
CREATE TABLE IF NOT EXISTS _applied_migrations (
    name       TEXT PRIMARY KEY,      -- e.g., '001_core_tables.sql'
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

This table tracks which migration files have been applied. On each startup,
`ensure_schema()` compares the `*.sql` files in `src/db/migrations/` against
this table and executes only the missing ones. This makes the system:
- **Idempotent** — safe to restart without re-applying migrations
- **Docker-optional** — the app auto-creates DB + schema without `initdb.d/`
- **Forward-compatible** — new migrations are picked up automatically on next startup

---

## 6. Event-Driven Architecture

The system uses an in-process async event bus with topic-based pub/sub for
real-time delivery over WebSocket and SSE transports.

**Source:** `src/events/bus.py`, `src/events/models.py`, `src/events/connection.py`

```mermaid
graph LR
    subgraph Producers["Producers (Fire-and-Forget)"]
        SM_P[SessionManager<br/>transition]
        AM_P[ApprovalManager<br/>create/approve/reject]
        OC_P[OnboardingCrew<br/>_emit_task_event]
        VM_P[ProvisioningAgent<br/>_emit_vm_setup_event]
        AL_P[AuditLogger<br/>log]
        CV_P[ChecklistVerifier]
    end

    SM_P -->|emit state_change| BUS
    AM_P -->|emit approval_*| BUS
    OC_P -->|emit task_*| BUS
    VM_P -->|emit vm_setup_*| BUS
    AL_P -->|emit audit_entry| BUS
    CV_P -->|emit checklist_*| BUS

    subgraph BUS["EventBus"]
        TR[Topic Registry<br/>session:uuid<br/>approvals:email<br/>system:audit<br/>system:health]
        SEQ[Sequence Counter<br/>per session_id<br/>monotonic ++]
        SQ[Subscriber Queues<br/>asyncio.Queue<br/>max_size bounded<br/>overflow: drop oldest]
        DCB[Delivery Callbacks<br/>EmailService.handle_event]
    end

    BUS --> BATCH[BatchedEventDelivery<br/>500ms batching window<br/>max_batch_size = 20<br/>Single event → direct<br/>Multiple → batch]

    BATCH --> WS[WebSocket /ws<br/>Bi-directional<br/>heartbeat]
    BATCH --> SSE[SSE /api/events/stream<br/>Read-only<br/>keepalive]
    BATCH --> PUSH[Push Notifications<br/>VAPID<br/>Background worker]

    WS --> BROWSER[Browser<br/>React SPA]
    SSE --> BROWSER
    PUSH --> SW[Service Worker]
```

### Event Types

| Event Type         | Description                                              |
|--------------------|----------------------------------------------------------|
| state_change       | Session state transition (e.g., PROFILING → POLICY_LOOKUP) |
| task_completed     | Provisioning task succeeded                               |
| task_failed        | Provisioning task failed                                  |
| vm_setup           | VM environment setup progress (completed/failed/skipped)  |
| checklist_update   | Checklist item status changed                             |
| approval_request   | New approval request created                              |
| approval_decision  | Approval approved or rejected                             |
| health_change      | System health status change                               |
| audit_entry        | New audit log entry created                               |

### WebSocket Protocol

| Message Type  | Direction        | Description                                 |
|---------------|------------------|---------------------------------------------|
| `subscribe`   | Client → Server  | Subscribe to a topic (e.g., `session:{id}`) |
| `unsubscribe` | Client → Server  | Unsubscribe from a topic                    |
| `heartbeat`   | Client → Server  | Keepalive with `tab_focused` state          |
| `connected`   | Server → Client  | Connection established with `connection_id` |
| `event`       | Server → Client  | Single event delivery                       |
| `event_batch` | Server → Client  | Batched event delivery (500ms window)       |
| `subscribed`  | Server → Client  | Subscription acknowledgment                 |
| `error`       | Server → Client  | Error with code (e.g., `FORBIDDEN`)         |

### Reconnection Strategy (Client-Side)

```
Backoff Schedule: [1s, 2s, 4s, 8s, 16s, 30s] + random jitter (±500ms)
Max consecutive failures before polling fallback: 5
Heartbeat interval: 30 seconds
```

---

## 7. Saga Compensation Pattern

The system implements a saga pattern for distributed provisioning transactions.
Each provisioning step stores its inverse (compensation) action. On failure,
compensations execute in reverse order to ensure consistency.

**Source:** `src/saga/compensation.py`, `src/saga/compensation_actions.py`

```mermaid
graph TD
    subgraph FORWARD["Forward Execution (Happy Path)"]
        START[OnboardingCrew.run_onboarding] --> S1
        S1["Step 1: IAM Group Membership<br/>IAMTool.add_user_to_group<br/><br/>compensation: remove_iam_group<br/>idempotency: session:sid:iam_group:dcm-dev"]
        S1 --> S2
        S2["Step 2: GitHub Repository Access<br/>GitHubTool.grant_repo_access<br/><br/>compensation: revoke_github_access<br/>idempotency: session:sid:github:dcm-core"]
        S2 --> S3
        S3["Step 3: Nexus VM Provisioning<br/>NexusTool.provision_vm<br/><br/>compensation: destroy_nexus_vm<br/>idempotency: session:sid:nexus:res-12345"]
        S3 --> S3B
        S3B["Step 3b: VM Environment Setup<br/>wait_for_vm_ready (API + SSH)<br/>VMSetup.run_full_setup:<br/>Steps 1-7 sequential (system update,<br/>certs, Git, Docker, Python, Java, Maven),<br/>steps 8-11 parallel via asyncio.gather<br/>(Go, Node.js, kubectl, Kafka — 4 binary<br/>downloads concurrently),<br/>steps 12+ sequential (repo clone, make)<br/>checkpoint/resume<br/><br/>skipped if NEXUS_VM_DEFAULT_PASSWORD blank"]
        S3B --> S4
        S4["Step 4: Teams Channel Membership<br/>TeamsTool.add_to_channel<br/><br/>compensation: remove_teams_channel<br/>idempotency: session:sid:teams:channel-id"]
    end

    S3 -. "failure at Step 3" .-> COMP_START

    subgraph REVERSE["Compensation Execution (On Failure — Reverse Order)"]
        COMP_START[SagaCompensator.execute_compensation<br/>Query completed tasks DESC] --> C2
        C2["Compensate Step 2<br/>CompensationActions.execute<br/>→ GitHubTool.revoke_repo_access<br/>→ task status = rolled_back<br/>→ audit log + rollback_ref"]
        C2 --> C1
        C1["Compensate Step 1<br/>CompensationActions.execute<br/>→ IAMTool.remove_user_from_group<br/>→ task status = rolled_back<br/>→ audit log + rollback_ref"]
    end

    subgraph AUDIT["Audit Trail (Every compensation is logged)"]
        A1["id=101 action=iam_group_grant status=success"]
        A2["id=102 action=github_repo_grant status=success"]
        A3["id=103 action=nexus_vm_provision status=failed"]
        A4["id=104 action=github_repo_compensation status=rolled_back<br/>rollback_ref=102 ← links to original"]
        A5["id=105 action=iam_group_compensation status=rolled_back<br/>rollback_ref=101 ← links to original"]
    end
```

### Compensation Action Registry

| Action Type             | Tool Method                              | Rollback Effect                 |
|------------------------|------------------------------------------|---------------------------------|
| `remove_iam_group`     | `IAMTool.remove_user_from_group()`       | Revoke IAM group membership     |
| `revoke_github_access` | `GitHubTool.revoke_repo_access()`        | Remove repo collaborator        |
| `revoke_ssh_key`       | `GitHubTool.revoke_ssh_key()`            | Delete SSH key from GitHub      |
| `remove_teams_channel` | `TeamsTool.remove_from_channel()`        | Remove from Teams channel       |
| `destroy_nexus_vm`     | `NexusTool.destroy_vm()`                 | Destroy provisioned VM          |

### Idempotency

Every provisioning task has a unique `idempotency_key` (format: `session:{sid}:{type}:{resource}`)
stored with a `UNIQUE` constraint. This prevents duplicate provisioning on retries.

---

## 8. Security Architecture

The system implements defense-in-depth with multiple security layers covering
authentication, authorization, transport security, and audit compliance.

**Source:** `src/api/routes/realtime.py`, `src/email/tokens.py`, `src/api/main.py`

```mermaid
sequenceDiagram
    participant U as User
    participant SPA as React SPA
    participant API as FastAPI

    rect rgb(240, 248, 255)
    Note over U,API: Authentication Flow
    U->>SPA: 1. Login
    SPA->>API: 2. JWT Token Request
    API-->>SPA: 3. JWT {sub, role, session_id, team_sessions}
    SPA->>SPA: 4. Store token (memory / httpOnly)
    end

    rect rgb(245, 255, 245)
    Note over U,API: REST API Call
    U->>SPA: REST API call
    SPA->>API: 5. Authorization: Bearer {JWT}
    API->>API: 6. Decode JWT, Validate claims, Check role
    API-->>SPA: 7. Response + X-Correlation-ID
    end

    rect rgb(255, 245, 238)
    Note over U,API: WebSocket Connection
    U->>SPA: WebSocket request
    SPA->>API: 8. /ws?token={JWT}&last_seq=N
    API->>API: 9. _decode_token() BEFORE accept()
    API-->>SPA: 10. ws connected / ws close(4001)
    end
```

### Role-Based Access Control (RBAC)

```mermaid
graph LR
    subgraph new_hire["new_hire role"]
        NH_R1["/onboarding"]
        NH_R2["/progress"]
        NH_R3["/access"]
        NH_R4["/resources"]
        NH_R5["/faq"]
        NH_R6["/settings/*"]
    end

    subgraph manager["manager role"]
        MG_R1["/manager/*"]
        MG_R2["/manager/approvals"]
        MG_R3["/manager/analytics"]
        MG_R4["/manager/policy"]
    end

    subgraph it_admin["it_admin role"]
        IT_R1["/admin/*"]
        IT_R2["/admin/entitlements"]
        IT_R3["/admin/audit"]
        IT_R4["/admin/rollback"]
        IT_R5["/admin/faq"]
        IT_R6["/admin/email"]
        IT_R7["/api/realtime/metrics"]
    end
```

### WebSocket Topic Authorization

| Topic Pattern             | Allowed Roles            | Validation               |
|--------------------------|--------------------------|--------------------------|
| `session:{uuid}`          | Owner, manager of team   | Session ownership check  |
| `approvals:{email}`       | Matching approver only   | Email claim match        |
| `system:audit`            | it_admin only            | Role check               |
| `system:health`           | it_admin only            | Role check               |

### Signed Email Action Tokens

```mermaid
graph LR
    ES[Email Service<br/>sends approval email] --> STM[SignedTokenManager<br/>itsdangerous<br/><br/>create_action_token<br/>Payload: approval_id,<br/>action, approver_email,<br/>escalation_level<br/><br/>Signed with<br/>EMAIL_ACTION_TOKEN_SECRET<br/>HMAC, Max age: 86400s]

    STM --> EM["Email with action links<br/>/approve?token={signed}<br/>/reject?token={signed}<br/>/unsubscribe?token={signed}"]

    EM -->|Manager clicks link| FE[FastAPI endpoint<br/>verifies token<br/>executes action]

    FE --> STM_V[SignedTokenManager<br/>verify_token<br/>Raises: TokenExpiredError<br/>TokenInvalidError]
```

### Middleware Security Chain

```mermaid
graph LR
    REQ[Request] --> CORS[CORS Middleware<br/>Allow origins: localhost:3000, :5173<br/>Credentials: true<br/>Methods: * / Headers: *]
    CORS --> CID[Correlation-ID Middleware<br/>X-Correlation-ID header<br/>auto-generated if missing<br/>X-Response-Time header<br/>propagated to all logs]
    CID --> ROUTE[Route Handler]
```

### Security Controls Summary

| Layer             | Control                          | Implementation                     |
|-------------------|----------------------------------|------------------------------------|
| Transport         | HTTPS / WSS                      | Reverse proxy (production)         |
| Authentication    | JWT tokens (HS256)               | `jose.jwt.decode()`               |
| Authorization     | Role-based topic filtering       | `SubscriptionManager`              |
| API Security      | CORS whitelist                   | FastAPI CORSMiddleware             |
| Traceability      | Correlation IDs                  | HTTP middleware + all audit logs   |
| Email Security    | HMAC-signed action tokens        | `itsdangerous` URLSafeTimedSerializer |
| Secret Mgmt       | Environment variables            | `pydantic SecretStr` for passwords |
| Circuit Protection | Per-system circuit breakers     | 5-failure threshold, 60s recovery  |
| Idempotency       | Unique constraint on task keys   | PostgreSQL `UNIQUE` index          |

---

## 9. Key Architecture Decisions (ADRs)

### ADR-001: CrewAI for Multi-Agent Orchestration

**Status:** Accepted

**Context:**
The onboarding process requires coordinated actions across multiple domains
(identity, source code, infrastructure, communications) with different
concerns (orchestration, compliance, provisioning, notification). A single
monolithic service would conflate these responsibilities. We need an
architecture that supports:
- Separation of concerns per domain
- LLM-powered conversation and decision-making
- Extensibility for new agent types
- Parallel execution where possible

**Decision:**
Use CrewAI's agent framework to implement a 4-agent pipeline:
- **OrchestratorAgent** (`src/agents/orchestrator.py`) — Session lifecycle, LLM conversations
- **ComplianceAgent** (`src/agents/compliance.py`) — Policy validation, guardrails
- **ProvisioningAgent** (`src/agents/provisioning.py`) — Tool execution, resource creation
- **NotificationAgent** (`src/agents/notification.py`) — Email, Teams, push notifications

All agents are coordinated by `OnboardingCrew` (`src/agents/crew.py`), which
constructs a CrewAI `Crew` with 5 sequential `Task` objects. Each agent
receives CrewAI `BaseTool` instances (defined in `src/agents/crewai_tools.py`)
that wrap the project's async business-logic services. Tools share a mutable
`pipeline_state` dict for cross-tool data handoff (e.g., `vm_provision_results`
populated by `provision_standard_grants` and consumed by `setup_provisioned_vms`).

**Consequences:**
- (+) Clean separation of concerns per agent
- (+) Each agent has a focused CrewAI persona with specific goals
- (+) Easy to add new agents (e.g., TrainingAgent, BuddyAgent)
- (+) LLM delegation supported via `allow_delegation=True`
- (+) Agent coordination uses CrewAI's native `Crew` + `Task` sequential pipeline — not procedural Python
- (+) `pipeline_state` dict enables cross-tool data flow (e.g., provisioning → VM setup handoff)
- (+) New tools (e.g., `setup_provisioned_vms`) can be added by implementing a factory function and wiring into `_build_crew()`

**CrewAI Task Flow (5 sequential tasks):**

| Task # | Agent              | Tool(s)                          | Description |
|--------|--------------------|----------------------------------|-------------|
| 1      | OrchestratorAgent  | `build_access_plan`              | LLM-driven profiling conversation → produces access plan |
| 2      | ComplianceAgent    | `review_access_plan`             | Validates plan against policy engine + guardrails |
| 3      | ProvisioningAgent  | `provision_standard_grants`, `setup_provisioned_vms` | Provisions IAM/GitHub/Nexus/Teams grants, then calls `setup_provisioned_vms` which invokes `ProvisioningAgent.setup_provisioned_vm()` → `VMSetup.run_full_setup()` — steps 1-7 run sequentially (system packages, certs, Git, Docker, Python, Java, Maven), steps 8-11 run **in parallel** via `asyncio.gather()` (Go, Node.js, kubectl, Kafka binary downloads), steps 12+ run sequentially (repo clone, verification) |
| 4      | NotificationAgent  | `send_notifications`             | Sends summary email + Teams DM to all parties |
| 5      | OrchestratorAgent  | `verify_results`                 | Verifies all provisioning results and generates final checklist |

- (-) CrewAI dependency adds framework complexity
- (-) Testing requires mocking both agent behavior and LLM responses

---

### ADR-002: Saga Pattern for Distributed Transactions

**Status:** Accepted

**Context:**
Onboarding provisions resources across 4+ external systems (IAM, GitHub,
Nexus, Teams). If any step fails mid-execution, previously completed steps
must be rolled back to prevent orphaned access grants — a critical security
concern. Traditional distributed transactions (2PC) are impractical across
heterogeneous REST APIs.

**Decision:**
Implement a choreography-based saga pattern where:
1. Each provisioning step stores its inverse (compensation action) as JSONB in `provisioning_tasks.compensation_action`
2. On failure, `SagaCompensator` queries completed tasks in reverse chronological order
3. Each compensation invokes the corresponding undo operation via `CompensationActions`
4. Every compensation is audit-logged with `rollback_ref` linking to the original action

**Consequences:**
- (+) Reliable rollback across heterogeneous systems
- (+) Full audit trail with rollback references
- (+) Each tool's compensation is self-describing (JSONB payload)
- (+) Partial failures are visible via `PARTIALLY_COMPLETED` state
- (-) Compensation actions may also fail (logged as `compensation_failed`)
- (-) No guaranteed atomicity — "best effort" rollback
- (-) Compensation actions must be carefully maintained per tool

---

### ADR-003: PostgreSQL over NoSQL for ACID Compliance

**Status:** Accepted

**Context:**
The onboarding system handles sensitive access provisioning with strict
audit requirements. We need:
- ACID transactions for session state transitions
- Referential integrity between sessions, tasks, approvals, and audit logs
- Complex queries (JOIN, FILTER, aggregate) for analytics dashboards
- Append-only audit log with self-referencing rollback references
- JSONB for flexible schema (task results, compensation actions, email templates)

**Decision:**
Use PostgreSQL 16 with asyncpg for async connection pooling. Implement the
Repository pattern for all data access (`src/db/repository.py`). Use JSONB
columns where flexible schema is needed while maintaining relational integrity
for core entities.

**Consequences:**
- (+) Full ACID compliance for critical state transitions
- (+) Referential integrity via foreign keys (sessions → tasks → audit)
- (+) Self-referencing `rollback_ref` in audit_log for compensation tracking
- (+) JSONB provides NoSQL-like flexibility where needed
- (+) Excellent tooling (pgAdmin, pg_dump, migrations)
- (+) asyncpg provides high-performance async access (pool min=2, max=10)
- (-) Schema migrations required for structural changes
- (-) Vertical scaling limits vs. horizontal NoSQL solutions
- (-) 12 tables with complex relationships increase migration complexity

---

### ADR-004: WebSocket + SSE for Real-Time Updates

**Status:** Accepted

**Context:**
Users need real-time visibility into onboarding progress. The system emits
8 event types (state changes, task completions, approvals, etc.) that must
be delivered to connected clients with low latency. Requirements include:
- Sub-second event delivery (p95 < 500ms)
- Graceful degradation when WebSocket is unavailable
- Multiple concurrent connections per user (multi-tab)
- Connection limits to prevent resource exhaustion
- Reconnection with gap detection (sequence numbers)

**Decision:**
Implement dual-transport real-time delivery:
1. **WebSocket** (`/ws`) as primary transport with bi-directional communication
2. **SSE** (`/api/events/stream`) as read-only fallback
3. **Polling** as last-resort fallback after 5 consecutive WebSocket failures

Client-side: `RealtimeWebSocket` class with exponential backoff reconnection.
Server-side: `EventBus` with topic-based pub/sub, per-session monotonic
sequence numbers, and 500ms batched delivery via `BatchedEventDelivery`.

**Consequences:**
- (+) Real-time delivery with < 500ms latency target
- (+) Graceful degradation: WebSocket → SSE → Polling
- (+) Sequence numbers enable gap detection and replay
- (+) 500ms batching reduces network overhead during bursts
- (+) Connection limits prevent DoS (per-user and global)
- (-) WebSocket state management adds server complexity
- (-) SSE is read-only (no client→server messages)
- (-) Heartbeat timeout management required (30s interval)

---

### ADR-005: Mock-First Integration Pattern (ServiceNow, IAM)

**Status:** Accepted

**Context:**
External enterprise systems (ServiceNow, IAM, GitHub Enterprise) are not
available in development environments. Development and testing must proceed
without live connections. However, the integration layer must be production-
ready when live systems become available.

**Decision:**
Implement a Protocol-based adapter pattern for external integrations:
1. Define a `Protocol` interface (`src/servicenow/client_protocol.py`)
2. Implement `MockServiceNowClient` with realistic in-memory behavior
3. Implement `RealServiceNowClient` for production use
4. Select implementation based on environment configuration
5. Mock client simulates realistic delays, state transitions, and 10% rejection rate

All tools use `pydantic_settings.BaseSettings` for configuration, defaulting
to empty/mock values that gracefully degrade in development.

**Consequences:**
- (+) Development proceeds without live enterprise system access
- (+) Mock client provides realistic behavior (time-based state transitions)
- (+) Protocol pattern ensures mock/real implementations are interchangeable
- (+) 10% deterministic rejection in mock enables error path testing
- (+) Configuration-driven switching via environment variables
- (-) Mock behavior may drift from real system behavior
- (-) Integration tests against real systems still needed before production
- (-) Mock client maintains in-memory state (lost on restart)

---

### ADR-006: Event-Driven Architecture with In-Process Bus

**Status:** Accepted

**Context:**
Multiple components need to react to system events (state changes, task
completions, audit entries) without tight coupling. Options considered:
1. External message broker (Redis, RabbitMQ, Kafka)
2. In-process async event bus
3. Direct method calls between components

**Decision:**
Implement an in-process async event bus (`src/events/bus.py`) using asyncio
queues and topic-based routing. Events are fire-and-forget per FR-020 —
emitters are never blocked by slow consumers. The bus supports:
- Topic-based pub/sub with pattern matching
- Per-session monotonic sequence counters
- Bounded queues with overflow drop policy
- Delivery callbacks for cross-cutting concerns (email service)
- Metrics tracking (p95 latency, total emitted/delivered/dropped)

**Consequences:**
- (+) Zero external dependencies (no Redis/RabbitMQ required)
- (+) Ultra-low latency (in-process async queues)
- (+) Fire-and-forget semantics prevent producer blocking
- (+) Metrics built-in (p95 latency, delivery counts)
- (+) Simple deployment (single process)
- (-) Events are lost on process restart (no durability)
- (-) Single-process only — no horizontal scaling of event delivery
- (-) Queue overflow drops oldest events (acceptable per design)
- (-) Migration to external broker would require refactoring

---

### ADR-007: Append-Only Audit Trail with Correlation IDs

**Status:** Accepted

**Context:**
Enterprise onboarding involves sensitive access provisioning that must be
fully auditable. Compliance requirements demand:
- Immutable record of every action (provisioning, approval, compensation)
- End-to-end traceability across async operations
- Ability to link rollback actions to their original grants
- Support for compliance reporting and forensic analysis

**Decision:**
Implement an append-only audit log (`audit_log` table) with:
1. **Correlation IDs** (`UUID`) assigned at session creation, propagated through every action
2. **Self-referencing rollback_ref** linking compensation entries to their original grants
3. **Actor tracking** (agent name, manager email, or "system")
4. **Actor type classification** ("agent", "manager", "system")
5. **JSONB details** for flexible structured data per entry
6. **HTTP middleware** that generates/propagates `X-Correlation-ID` headers
7. **AuditLogger** service that emits `audit_entry` events via EventBus

Every audit entry includes: session_id, action, actor, actor_type,
target_resource, target_system, status, details, rollback_ref, correlation_id.

**Consequences:**
- (+) Complete audit trail for compliance and forensic analysis
- (+) Correlation IDs enable end-to-end request tracing
- (+) rollback_ref creates explicit links between grants and compensations
- (+) JSONB details provide flexible schema per action type
- (+) HTTP middleware ensures every API call has a correlation ID
- (+) Audit events published to EventBus for real-time admin visibility
- (-) Append-only model means table grows indefinitely (needs archival strategy)
- (-) No built-in retention policy (manual `ARCHIVED` state management)
- (-) High write volume in active onboarding sessions

---

### ADR-008: Automated VM Environment Setup in CrewAI Pipeline

**Status:** Accepted

**Context:**
When the CrewAI Provisioning Agent provisions a Nexus VM via REST API, the
result is a bare VM reservation — it has an OS image but no development
tools installed. Previously, setting up the VM environment (Python, Java,
Docker, Go, Node.js, kubectl, Kafka, etc.) required manually running
`run.sh` or `test_nexus_integration.py`, which SSH into the VM and execute
the full `VMSetup.run_full_setup()` flow. This manual step broke the
end-to-end automation promise of the onboarding pipeline.

**Decision:**
Integrate `VMSetup` into the CrewAI pipeline as a new tool
(`setup_provisioned_vms`) that runs automatically after `provision_standard_grants`:

1. **Data handoff via `pipeline_state`** — `provision_standard_grants` tracks
   `nexus_vm` results in `pipeline_state["vm_provision_results"]` (reservation ID,
   IP address, SSH user, image name)
2. **Two-phase VM readiness check** (`NexusTool.wait_for_vm_ready()`) — Phase 1
   polls the Nexus API until status is `running`/`active`; Phase 2 probes SSH
   connectivity via `asyncio.create_subprocess_exec` (10-min timeout)
3. **OS auto-detection** — parses image name (e.g., "Ubuntu 24.04" vs "OpenSUSE
   Leap 15.6") to select the correct package manager (`apt-get` vs `zypper`)
4. **Checkpoint/resume** — VMSetup writes `setup_checkpoint.json` after each
   step; interrupted setups skip already-completed steps on retry
5. **Backward compatible** — if `NEXUS_VM_DEFAULT_PASSWORD` is blank, setup
   is skipped gracefully (no error, logged as `skipped`)
6. **Full audit trail** — every phase (started/completed/failed/skipped) is
   logged to `audit_log` with the session's correlation ID
7. **Parallel binary downloads for steps 8-11** — setup steps are organized
   so that the 4 binary-download steps (Go, Node.js/nvm, kubectl, Kafka) run
   concurrently via `asyncio.gather()` while all other steps remain sequential:

   | Steps | Mode | Description | Rationale |
   |-------|------|-------------|-----------|
   | 1-7 | Sequential | System update, CA certs, Git + credentials, Docker + Compose + Buildx + cleanup + registry login, Python 3 + pip, Java 21 (OpenJDK), Maven | Foundation and package installs — must run in order |
   | 8-11 | **Parallel** | Go (curl download), Node.js via nvm (curl download), kubectl (curl download), Kafka CLI tools (wget download, optional) — 4 steps via `asyncio.gather()` | Independent binary downloads with no shared state |
   | 12+ | Sequential | Clone repo, `make` targets | Verification — depends on all tools being configured |

8. **`SetupStep.parallel_group` field** — the `SetupStep` dataclass now includes
   a `parallel_group: str` field. Steps with the same non-empty `parallel_group`
   value are collected and executed concurrently via `_execute_parallel_group()`
9. **`_execute_parallel_group()` method** — a new method on `VMSetup` that
   executes a batch of steps concurrently using `asyncio.gather()`, with proper
   checkpoint/resume support (each step writes its own checkpoint on completion)
10. **Parallel progress display** — parallel groups are displayed as
    `"Steps N-M/total: Parallel (K tools)"` with elapsed time shown after completion

**Consequences:**
- (+) Newly provisioned VMs are automatically configured — no manual SSH required
- (+) Reuses the same `VMSetup` class as `run.sh` / `test_nexus_integration.py`
- (+) Checkpoint/resume makes the setup idempotent and interruption-safe
- (+) Backward compatible — existing deployments without SSH password are unaffected
- (+) Real-time UI updates via `_emit_vm_setup_event` on the EventBus
- (+) Audit trail captures every setup phase with correlation ID linkage
- (+) Parallel execution of steps 8-11 reduces VM setup wall-clock time for binary downloads (4 concurrent downloads vs sequential)
- (+) `parallel_group` field makes it declarative — adding a new tool to the parallel group requires only setting the group name
- (+) `asyncio.gather()` with `return_exceptions=True` ensures one failing tool doesn't abort the other parallel steps
- (-) SSH-based setup requires `NEXUS_VM_DEFAULT_PASSWORD` in environment
- (-) VM setup adds 3-10 minutes to the provisioning pipeline (reduced from 5-15 via parallelism)
- (-) Network-dependent (SSH must be reachable from the API server)
- (-) No compensation action for setup (cannot "un-install" tools) — only the VM itself can be destroyed
- (-) Parallel SSH commands share the same connection pool — excessive concurrency could saturate the SSH channel
- (-) Debugging parallel failures requires correlating interleaved log output from concurrent steps

---

## 10. LabVM Setup — Nexus UI Integration

The LaunchPad UI now integrates directly with the Nexus Infrastructure Management portal's backoffice REST API, allowing new hires to provision development VMs without manually navigating the Nexus web portal.

### Data Flow

```mermaid
sequenceDiagram
    participant User as New Hire (UI)
    participant API as FastAPI Backend
    participant Nexus as Nexus Backoffice API
    participant VM as Provisioned VM

    User->>API: POST /api/service-catalog/labvm/provision
    API->>Nexus: POST /reservations (Bearer token)
    Nexus-->>API: reservation_id, vm_id, ip_address
    API-->>User: LabVMProvisionResponse

    User->>API: GET /api/service-catalog/labvm/{id}/status
    API->>Nexus: GET /reservations/{id}
    Nexus-->>API: status, ip_address, details
    API-->>User: LabVMStatusResponse

    User->>VM: ssh ubuntu@{ip_address}
    Note over User,VM: Follow dev environment setup
```

### API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/service-catalog/labvm/provision` | Create a new VM reservation via Nexus |
| `GET` | `/api/service-catalog/labvm/{id}/status` | Check VM reservation status |
| `DELETE` | `/api/service-catalog/labvm/{id}` | Destroy/release a VM reservation |
| `GET` | `/api/service-catalog/labvm/catalog` | List available VM images |
| `GET` | `/api/service-catalog/labvm/reservations` | List existing reservations |

### Architecture Decision: Nexus REST API vs Browser Automation

The LabVM Setup UI uses the **Nexus backoffice REST API** (via `NexusTool`) rather than browser automation (`NexusBrowserTool`) because:

1. **Reliability** — REST API calls are deterministic and do not depend on DOM structure
2. **Speed** — API calls complete in seconds vs minutes for browser automation
3. **No browser dependencies** — No need for Playwright, Xvfb, or headless Chromium
4. **Fallback** — The `NexusBrowserTool` remains available for cases where the API is unavailable (e.g., SSO-only flows)

### Automated VM Setup via CrewAI Pipeline

In addition to the manual LabVM Setup UI, the CrewAI pipeline now automatically
sets up the development environment on newly provisioned VMs. This integration
bridges the gap between VM provisioning (REST API) and VM configuration (SSH).

The setup uses a mostly sequential execution model where steps 1-7 and 12+
run sequentially, while steps 8-11 (4 binary-download steps) run **in parallel** via
`asyncio.gather()` for reduced wall-clock time.

```mermaid
sequenceDiagram
    participant Crew as OnboardingCrew<br/>(CrewAI Pipeline)
    participant Prov as ProvisioningAgent
    participant Nexus as Nexus Backoffice API
    participant VM as Provisioned VM

    Crew->>Prov: provision_standard_grants<br/>(nexus_vm grant)
    Prov->>Nexus: POST /reservations
    Nexus-->>Prov: reservation_id, ip_address
    Note over Prov: Stores result in<br/>pipeline_state["vm_provision_results"]

    Crew->>Prov: setup_provisioned_vms
    Prov->>Nexus: GET /reservations/{id} (poll)
    Note over Prov,Nexus: Readiness Phase 1: Poll until status = running/active

    Prov->>VM: SSH probe (echo SSH_OK)
    Note over Prov,VM: Readiness Phase 2: Probe SSH connectivity

    rect rgb(240, 248, 255)
    Note over Prov,VM: Steps 1-7 (sequential): Foundation + package installs
    Prov->>VM: 1. System update & base packages
    Prov->>VM: 2. Dell CA certificates
    Prov->>VM: 3. Git installation + credentials
    Prov->>VM: 4. Docker + Compose + Buildx + cleanup + registry login
    Prov->>VM: 5. Python 3 + pip
    Prov->>VM: 6. Java 21 (OpenJDK)
    Prov->>VM: 7. Maven installation & configuration
    end

    rect rgb(255, 250, 230)
    Note over Prov,VM: Steps 8-11 (PARALLEL): Binary downloads via asyncio.gather()
    par Go binary
        Prov->>VM: 8. Download + install Go (curl)
    and Node.js/nvm
        Prov->>VM: 9. nvm install + Node.js LTS (curl)
    and kubectl
        Prov->>VM: 10. Download + install kubectl (curl)
    and Kafka
        Prov->>VM: 11. Download + install Kafka CLI (wget, optional)
    end
    end

    rect rgb(240, 248, 255)
    Note over Prov,VM: Steps 12+ (sequential): Verification
    Prov->>VM: Clone repo, make targets
    end

    VM-->>Prov: Setup result (steps completed/failed/skipped)
    Prov-->>Crew: vm_setup_results
    Note over Crew: Emits vm_setup event<br/>for real-time UI updates
```

**Key design decisions:**

| Decision | Rationale |
|----------|-----------|
| **Parallel binary downloads (steps 8-11)** | 4 independent binary-download steps (Go, Node.js, kubectl, Kafka) run concurrently via `asyncio.gather()` — conservative parallelization only where safe |
| **`SetupStep.parallel_group` field** | Declarative grouping — steps with the same non-empty `parallel_group` value (e.g., `"tool_downloads"`) are collected and run concurrently via `_execute_parallel_group()` |
| **`_execute_parallel_group()` method** | Handles concurrent execution with `asyncio.gather(return_exceptions=True)`, per-step checkpoint writes, and aggregated error reporting |
| **Parallel progress display** | Shows `"Steps N-M/total: Parallel (K tools)"` with elapsed time after completion |
| **Checkpoint/resume** | VMSetup saves `setup_checkpoint.json` after each step — interrupted setups resume where they left off (works for both sequential and parallel steps) |
| **OS auto-detection** | Parses image name to select `apt-get` (Ubuntu) or `zypper` (OpenSUSE) |
| **Backward compatible** | If `NEXUS_VM_DEFAULT_PASSWORD` is blank, setup is skipped gracefully |
| **Two-phase readiness** | Phase 1 (API poll) ensures VM is allocated; Phase 2 (SSH probe) ensures sshd is running |
| **Audit at every phase** | `vm_setup_started`, `vm_setup_completed`, `vm_setup_failed`, `vm_setup_skipped` logged with correlation ID |

---

## 11. Deployment Architecture

The system is containerized using Docker with a multi-stage build for
the Python backend and a three-service Docker Compose configuration.
**Docker is optional for the database** — the FastAPI app auto-creates the
database and applies migrations on first connection via `ensure_database_exists()`
and `Database.ensure_schema()` (see [Database Auto-Initialization](#database-auto-initialization)).
Docker Compose's `initdb.d/` volume mount is retained as a fallback but is no
longer required.

**Source:** `Dockerfile`, `docker-compose.yml`

```mermaid
graph TD
    subgraph HOST["Host Machine"]
        P_3000["Port :3000/:5173<br/>React Dev Server Vite"]
        P_8089["Port :8089<br/>FastAPI (mapped from container :8000)"]
        P_5432["Port :5432<br/>PostgreSQL"]
        P_5050["Port :5050<br/>pgAdmin"]
    end

    subgraph COMPOSE["Docker Compose Network (default bridge)"]
        APP["launchpad_app<br/><br/>Image: Custom Dockerfile<br/>Port: 8000 (container) → 8089 (host)<br/>Depends on: postgres healthy<br/>Healthcheck: curl /health<br/>interval 30s, timeout 10s, retries 3<br/><br/>Env: DATABASE_URL, .env secrets<br/>Volumes: ./src, ./prompts"]

        PG["launchpad_postgres<br/><br/>Image: postgres:16-alpine<br/>Port: 5432<br/>Healthcheck: pg_isready<br/>interval 10s, timeout 5s, retries 5<br/><br/>Env: POSTGRES_USER=launchpad<br/>POSTGRES_PASSWORD=launchpad<br/>POSTGRES_DB=launchpad_db<br/><br/>Volumes: postgres_data named,<br/>migrations/ → initdb.d/ (optional —<br/>app auto-creates DB + schema)"]

        PGA["launchpad_pgadmin<br/><br/>Image: dpage/pgadmin4:latest<br/>Port: 80→5050<br/>Depends on: postgres healthy<br/><br/>Env: admin@launchpad.local / admin"]
    end

    REACT["React SPA Vite<br/>:3000/5173<br/>external — npm dev server<br/>Vite proxy forwards /api, /ws, /health → :8089"]

    PG -->|service_healthy| APP
    PG -->|service_healthy| PGA
    REACT -.->|proxy → :8089| APP
```

> **Port convention:** The FastAPI backend always listens on **port 8000 inside the container** (Dockerfile CMD). Docker Compose maps **host 8089 → container 8000** so the Vite dev server proxy (also targeting port 8089) works seamlessly in both local-dev and Docker-backend modes. For local development without Docker, run `uvicorn ... --port 8089`. The port is configurable via the `VITE_API_PORT` environment variable (see `src/ui/vite.config.ts`).

### Service Dependency Graph

```mermaid
graph TD
    PG[postgres<br/>primary] -->|"condition: service_healthy"| APP[app<br/>FastAPI]
    PG -->|"condition: service_healthy"| PGA[pgadmin<br/>Admin UI]
    REACT[React SPA<br/>Vite :3000/5173] -.->|proxy → :8089| APP
```

### Dockerfile (Multi-Stage Build)

```mermaid
graph TD
    subgraph Stage1["Stage 1: builder (python:3.11-slim)"]
        B1["1. Install build deps<br/>(build-essential, libpq-dev)"]
        B2["2. COPY requirements.txt"]
        B3["3. pip install --user<br/>(to /root/.local)"]
        B1 --> B2 --> B3
    end

    Stage1 --> Stage2

    subgraph Stage2["Stage 2: runtime (python:3.11-slim)"]
        R1["1. Install runtime deps<br/>(libpq5, curl)"]
        R2["2. Create non-root user<br/>appuser uid 1000"]
        R3["3. COPY --from=builder<br/>/root/.local → /home/appuser/.local"]
        R4["4. COPY src/ and prompts/"]
        R5["5. USER appuser (non-root)"]
        R6["6. EXPOSE 8000"]
        R7["7. CMD: uvicorn src.api.main:app"]
        R1 --> R2 --> R3 --> R4 --> R5 --> R6 --> R7
    end
```

### Production Considerations

| Concern              | Current (Dev)               | Production Recommendation           |
|----------------------|-----------------------------|------------------------------------|
| Reverse Proxy        | Direct port mapping         | Nginx/Traefik with TLS termination |
| Database             | Single PostgreSQL           | RDS/Aurora with read replicas      |
| Secret Management    | `.env` file                 | AWS Secrets Manager / Vault        |
| Horizontal Scaling   | Single app container        | K8s Deployment with HPA            |
| Event Bus            | In-process asyncio          | Redis Pub/Sub or NATS              |
| Monitoring           | `/health`, `/metrics`       | Prometheus + Grafana + OTel        |
| Log Aggregation      | stdout (container logs)     | ELK/CloudWatch/Datadog            |
| CI/CD                | Manual builds               | GitHub Actions → ECR → ECS/EKS    |
| Email                | Direct SMTP                 | SES with bounce handling           |
| Rate Limiting        | Per-service circuit breaker | API Gateway rate limiting           |
| DB Initialization    | Auto-create via `ensure_database_exists()` + `ensure_schema()` | Managed migrations (Flyway/Alembic) with CI gate |

---

## Appendix A: Source File Index

| Component                | Source Path                              |
|-------------------------|------------------------------------------|
| State Machine           | `src/session/state_machine.py`           |
| Session Manager         | `src/session/manager.py`                 |
| OnboardingCrew          | `src/agents/crew.py`                     |
| Orchestrator Agent      | `src/agents/orchestrator.py`             |
| Compliance Agent        | `src/agents/compliance.py`               |
| Provisioning Agent      | `src/agents/provisioning.py`             |
| Notification Agent      | `src/agents/notification.py`             |
| CrewAI Tool Wrappers    | `src/agents/crewai_tools.py`             |
| Policy Engine           | `src/policy/engine.py`                   |
| Approval Manager        | `src/approval/manager.py`               |
| Saga Compensator        | `src/saga/compensation.py`               |
| Compensation Actions    | `src/saga/compensation_actions.py`       |
| Idempotency             | `src/saga/idempotency.py`                |
| Event Bus               | `src/events/bus.py`                      |
| Event Models            | `src/events/models.py`                   |
| Connection Manager      | `src/events/connection.py`               |
| Subscription Manager    | `src/events/subscriptions.py`            |
| IAM Tool                | `src/tools/iam_tool.py`                  |
| GitHub Tool             | `src/tools/github_tool.py`               |
| Nexus Tool              | `src/tools/nexus_tool.py`                |
| VM Setup                | `src/tools/vm_setup.py`                  |
| Teams Tool              | `src/tools/teams_tool.py`                |
| Circuit Breaker         | `src/tools/circuit_breaker.py`           |
| Retry Logic             | `src/tools/retry.py`                     |
| ServiceNow Protocol     | `src/servicenow/client_protocol.py`      |
| ServiceNow Mock Client  | `src/servicenow/mock_client.py`          |
| ServiceNow Real Client  | `src/servicenow/real_client.py`          |
| Email Sender (SMTP)     | `src/email/sender.py`                    |
| Email Templates         | `src/email/templates.py`                 |
| Signed Token Manager    | `src/email/tokens.py`                    |
| Email Queue             | `src/email/queue.py`                     |
| Email Service           | `src/email/service.py`                   |
| LLM Config              | `src/llm/config.py`                      |
| Guardrails Validator    | `src/llm/guardrails.py`                  |
| Database Models         | `src/db/models.py`                       |
| Repository Layer        | `src/db/repository.py`                   |
| DB Auto-Init            | `src/db/repository.py` (`ensure_database_exists()`, `Database.ensure_schema()`) |
| API Dependencies        | `src/api/deps.py` (`get_db()` — auto-create DB + schema on first connection) |
| API Main                | `src/api/main.py`                        |
| API Routes (Sessions)   | `src/api/routes/sessions.py`             |
| API Routes (Approvals)  | `src/api/routes/approvals.py`            |
| API Routes (Realtime)   | `src/api/routes/realtime.py`             |
| API Routes (Email)      | `src/api/routes/email.py`                |
| API Routes (ServiceNow) | `src/api/routes/service_catalog.py`      |
| Dry Run Simulator       | `src/dryrun/simulator.py`                |
| Checklist Generator     | `src/checklist/generator.py`             |
| Checklist Verifier      | `src/checklist/verifier.py`              |
| Docker Compose          | `docker-compose.yml`                     |
| Dockerfile              | `Dockerfile`                             |
| SQL Migrations          | `src/db/migrations/001-006_*.sql`        |
| React App               | `src/ui/src/App.tsx`                     |
| WebSocket Client        | `src/ui/src/lib/websocket.ts`            |

---

## Appendix B: Technology Stack Summary

| Layer          | Technology                    | Version    |
|----------------|-------------------------------|------------|
| Language       | Python                        | 3.11       |
| Web Framework  | FastAPI                       | Latest     |
| ASGI Server    | Uvicorn                       | Latest     |
| Agent Framework| CrewAI                        | Latest     |
| LLM Provider   | OpenAI (GPT-4o, GPT-3.5)     | Latest API |
| Database       | PostgreSQL                    | 16-alpine  |
| DB Driver      | asyncpg                       | Latest     |
| HTTP Client    | httpx                         | Latest     |
| Email          | aiosmtplib                    | Latest     |
| Token Signing  | itsdangerous                  | Latest     |
| Observability  | OpenTelemetry                 | Latest     |
| Frontend       | React + TypeScript            | 18+        |
| Build Tool     | Vite                          | Latest     |
| CSS Framework  | TailwindCSS                   | Latest     |
| State Mgmt     | Zustand                       | Latest     |
| Data Fetching  | React Query (TanStack)        | Latest     |
| Container      | Docker                        | Latest     |
| Orchestration  | Docker Compose                | 3.9        |
| DB Admin       | pgAdmin 4                     | Latest     |
