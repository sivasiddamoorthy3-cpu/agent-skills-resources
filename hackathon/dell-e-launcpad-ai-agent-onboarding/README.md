# LaunchPad AI Agent for Onboarding

AI-powered employee onboarding automation that reduces new hire setup time from days to hours through intelligent access provisioning, policy enforcement, and workflow orchestration.

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Project Structure](#project-structure)
4. [Prerequisites](#prerequisites)
5. [Quick Start (TL;DR)](#quick-start-tldr)
6. [Getting Started (Step-by-Step)](#getting-started-step-by-step)
   - [Step 1: Clone the Repository](#step-1-clone-the-repository)
   - [Step 2: Set Up Environment Variables](#step-2-set-up-environment-variables)
   - [Step 3: Install Python Dependencies](#step-3-install-python-dependencies)
   - [Step 4: Start the Database](#step-4-start-the-database)
   - [Step 5: Run the API Server](#step-5-run-the-api-server)
   - [Step 6: Install and Launch the Frontend](#step-6-install-and-launch-the-frontend)
   - [Step 7: Verify Everything Works](#step-7-verify-everything-works)
7. [How to Onboard a New Employee](#how-to-onboard-a-new-employee)
8. [Running with Docker Compose (Full Stack)](#running-with-docker-compose-full-stack)
9. [Database Setup and Migrations](#database-setup-and-migrations)
10. [Frontend (React UI)](#frontend-react-ui)
11. [Running Tests](#running-tests)
12. [API Reference](#api-reference)
13. [Environment Variable Reference](#environment-variable-reference)
14. [VM Provisioning and Setup](#vm-provisioning-and-setup)
    - [LabVM Setup (UI-Integrated Nexus Provisioning)](#labvm-setup-ui-integrated-nexus-provisioning)
    - [WSL Setup (Windows Subsystem for Linux)](#wsl-setup-windows-subsystem-for-linux)
    - [One-Command Setup](#one-command-setup)
15. [Integrations](#integrations)
16. [Key Design Decisions](#key-design-decisions)
17. [Architecture Review & Improvements](#architecture-review--improvements-april-2026)
18. [Troubleshooting](#troubleshooting)
19. [Implementation Phases](#implementation-phases)
20. [Spec-Driven Development](#spec-driven-development)
    - [Speckit](#speckit)
    - [OpenSpec](#openspec)
    - [How They Work Together](#how-they-work-together)

---

## Overview

LaunchPad AI Agent automates the entire employee onboarding process using a 4-agent CrewAI pipeline. When a new hire joins, the system:

1. Collects new hire profile information (role, team, business unit)
2. Looks up the entitlement matrix to determine what access/resources they need
3. Optionally runs a dry-run simulation for review before real provisioning
4. Requests manager approval for sensitive resources
5. Provisions access across IAM, GitHub, Nexus VMs, and Microsoft Teams
6. Automatically sets up development environments on newly provisioned VMs (with parallel `asyncio.gather` for 4 binary-download steps: Go, Node.js, kubectl, Kafka) covering Python, Java, Docker, Go, Node.js, kubectl, Kafka, and more
7. Sends notifications and tracks progress via a checklist
8. Provides a real-time dashboard with WebSocket updates
9. Logs every action to an immutable audit trail with rollback capability

---

## Architecture

> **Full architecture documentation**: [`specs/architecture/ARCHITECTURE.md`](specs/architecture/ARCHITECTURE.md) — includes system context diagrams, component architecture, data flow, database ER diagram, event-driven architecture, saga compensation, security architecture, ADRs, and deployment topology.

### 4-Agent CrewAI Pipeline (Sequential with Handoffs)

| Agent | Role | Responsibility |
|-------|------|---------------|
| Onboarding Orchestrator | Coordinator | Session lifecycle, state machine, LLM dialog |
| Access Provisioning Agent | Worker | IAM, GitHub, Nexus VM, Teams provisioning + automated VM environment setup via SSH |
| Compliance Agent | Reviewer | Policy validation before every grant |
| Notification Agent | Communicator | Teams DMs, email notifications, approval requests, escalations |

**End-to-end CrewAI provisioning flow:**

```
1. ComplianceAgent        → Reviews access plan against entitlement matrix
2. ProvisioningAgent      → Provisions standard grants (IAM, GitHub, Nexus VMs, Teams)
3. setup_provisioned_vms  → Sets up dev environment on provisioned VMs via SSH
   └─ Steps 1-7:  sequential (system packages, certs, Git, Docker, Python, Java, Maven)
   └─ Steps 8-11: parallel via asyncio.gather (Go, Node.js, kubectl, Kafka downloads)
   └─ Steps 12+:  sequential (repo clone, verification)
4. OrchestratorAgent      → Verifies onboarding results and marks session complete
```

### State Machine

```mermaid
stateDiagram-v2
    [*] --> INITIATED
    INITIATED --> PROFILING
    PROFILING --> POLICY_LOOKUP
    POLICY_LOOKUP --> DRY_RUN_REVIEW
    POLICY_LOOKUP --> APPROVAL_PENDING
    POLICY_LOOKUP --> PROVISIONING
    DRY_RUN_REVIEW --> PROVISIONING
    APPROVAL_PENDING --> ESCALATED
    APPROVAL_PENDING --> PROVISIONING
    ESCALATED --> PROVISIONING
    PROVISIONING --> VERIFICATION
    VERIFICATION --> COMPLETED
    VERIFICATION --> PARTIALLY_COMPLETED
    PROVISIONING --> FAILED
    FAILED --> RETRY
    RETRY --> PROFILING
    COMPLETED --> ARCHIVED
    PARTIALLY_COMPLETED --> ARCHIVED
    ARCHIVED --> [*]
```

### Key Patterns

- **Saga compensation** — every provisioning step is rollback-safe
- **Idempotency keys** — prevent duplicate provisioning on retry
- **Circuit breakers** — per external system (IAM, GitHub, Nexus, Teams)
- **3-level approval escalation** — manager → director → VP with configurable timeouts

### Tech Stack

| Layer | Technology |
|-------|-----------|
| Agent Framework | CrewAI 1.8+ |
| LLM | OpenAI GPT-4o (primary), GPT-3.5-turbo (fallback) |
| API | FastAPI + Uvicorn |
| Database | PostgreSQL 16 |
| ORM | SQLAlchemy + asyncpg |
| Real-Time | WebSocket + Web Push (pywebpush) |
| Email | aiosmtplib (async SMTP) |
| ServiceNow | Mock client (dev), protocol-based real client (prod) |
| Observability | OpenTelemetry + structlog |
| Auth | python-jose (JWT), passlib (bcrypt) |
| Frontend | React + TypeScript + Vite |
| Container | Docker (multi-stage build, non-root) |
| Orchestration | Docker Compose |

---

## Project Structure

```
launchpad_aiagent_onboarding/
├── .specify/                # Speckit configuration, templates, scripts, constitution
│   ├── init-options.json    # Speckit v0.3.2 config (AI: windsurf, sequential branches)
│   ├── templates/           # Spec, plan, tasks, checklist, constitution templates
│   ├── scripts/bash/        # create-new-feature.sh, setup-plan.sh, etc.
│   └── memory/
│       └── constitution.md  # 10-principle project constitution (v1.1.0)
├── specs/                   # Speckit feature specifications (per-feature branches)
│   ├── 002-ai-onboarding-automation/   # spec, plan, tasks, contracts, research
│   ├── 003-realtime-status-updates/    # spec, plan, tasks, contracts, checklists
│   ├── 004-email-approval-escalation/  # spec, plan, tasks, contracts, checklists
│   ├── 005-servicenow-integration/     # spec, contracts (ServiceNow catalog API)
│   └── architecture/                   # ARCHITECTURE.md — system diagrams, ER, ADRs
├── openspec/                # OpenSpec change artifacts and configuration
│   ├── config.yaml          # Project context, tech stack, artifact rules
│   └── changes/
│       └── launchpad-ai-agent-onboarding/
│           ├── proposal.md  # Why & what changes (12 new, 3 modified capabilities)
│           ├── design.md    # 7 architecture decisions with trade-offs
│           ├── tasks.md     # 100+ trackable implementation tasks
│           └── specs/       # 12 capability specs (WHEN/THEN scenarios)
├── src/
│   ├── agents/              # 4 CrewAI agents + OnboardingCrew wiring
│   │   ├── orchestrator.py  # Orchestrator Agent — session lifecycle
│   │   ├── provisioning.py  # Access Provisioning Agent — IAM/GitHub/Nexus/Teams
│   │   ├── compliance.py    # Compliance Agent — policy validation
│   │   ├── notification.py  # Notification Agent — Teams/email comms
│   │   ├── crew.py          # CrewAI Crew + Task wiring (sequential pipeline)
│   │   └── crewai_tools.py  # CrewAI BaseTool wrappers for async business logic
│   ├── api/                 # FastAPI app, routes, schemas, deps
│   │   ├── main.py          # App entry point (lifespan, middleware, routes)
│   │   ├── deps.py          # Dependency injection
│   │   ├── schemas.py       # Pydantic request/response models
│   │   └── routes/          # Endpoint modules (sessions, approvals, audit, etc.)
│   ├── approval/            # ApprovalManager + EscalationService
│   ├── audit/               # AuditLogger (append-only)
│   ├── checklist/           # ChecklistGenerator + ChecklistVerifier
│   ├── db/                  # Models, Repository, SQL migrations
│   │   ├── models.py        # SQLAlchemy ORM models
│   │   ├── repository.py    # Data access layer
│   │   └── migrations/      # SQL migration files (001–006)
│   ├── dryrun/              # DryRunSimulator
│   ├── email/               # Async SMTP sender, templates, queue, digest
│   ├── events/              # EventBus, WebSocket ConnectionManager, Web Push
│   ├── llm/                 # LLM config, guardrails (parameter validation)
│   ├── policy/              # PolicyEngine (entitlement matrix)
│   ├── saga/                # IdempotencyManager + SagaCompensator
│   ├── servicenow/          # ServiceNow client protocol, mock, template engine, access service
│   ├── session/             # SessionStateMachine + SessionManager
│   ├── tools/               # IAM, GitHub, Nexus, Teams, VM Setup tools + circuit breaker
│   └── ui/                  # React + TypeScript frontend (Vite)
├── prompts/                 # Version-controlled LLM prompt templates
├── tests/
│   ├── unit/                # 28 pytest unit test files
│   └── integration/         # 2 integration test files
├── docker-compose.yml       # Local dev: postgres + pgadmin + app
├── Dockerfile               # Multi-stage build (builder + runtime, non-root)
├── requirements.txt         # Pinned Python dependencies
├── run.sh                   # One-command runner for VM provisioning
├── pytest.ini               # Pytest configuration
├── .env.example             # Environment variable template
├── nexus_login.py           # Extract Okta Bearer token from browser session
├── debug_okta_flow.py       # Step-by-step Okta SSO login debugger
└── test_nexus_integration.py  # Interactive VM provisioning + setup test
```

---

## Prerequisites

Before you begin, make sure you have the following installed on your machine:

| Requirement | Minimum Version | Check Command | Install Guide |
|-------------|----------------|---------------|---------------|
| **Python** | 3.11+ | `python3 --version` | [python.org](https://www.python.org/downloads/) |
| **pip** | Latest | `pip --version` | Comes with Python |
| **Docker** | 20.10+ | `docker --version` | [docs.docker.com](https://docs.docker.com/get-docker/) |
| **Docker Compose** | 2.0+ | `docker compose version` | Included with Docker Desktop |
| **Git** | 2.30+ | `git --version` | [git-scm.com](https://git-scm.com/downloads) |
| **Node.js** (for UI) | 18+ | `node --version` | [nodejs.org](https://nodejs.org/) |
| **npm** (for UI) | 9+ | `npm --version` | Comes with Node.js |

**Optional (for VM provisioning):**

| Requirement | Purpose | Check Command |
|-------------|---------|---------------|
| `sshpass` | SSH password-based auth for VM setup | `sshpass -V` |
| Playwright + Chromium | Browser automation for Nexus portal | Installed automatically by `run.sh` |
| Xvfb | Virtual display for headless browser | `Xvfb -help` |

---

## Quick Start (TL;DR)

Already have Python 3.11+, Node 18+, and Docker installed? Run these commands in **three separate terminals** from the project root:

```bash
# ── Terminal 1: Database ────────────────────────────────────────
cp .env.example .env                           # create env file (edit OPENAI_API_KEY if needed)
docker compose up -d postgres pgadmin          # start PostgreSQL + pgAdmin
docker compose ps                              # wait until postgres shows "healthy"
```

```bash
# ── Terminal 2: Backend API ─────────────────────────────────────
python3 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip && pip install -r requirements.txt
playwright install chromium          # download Chromium for browser automation
uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8089
```

```bash
# ── Terminal 3: Frontend UI ─────────────────────────────────────
cd src/ui
npm install
npm run dev
```

| Service           | URL                           | Notes                                |
|-------------------|-------------------------------|--------------------------------------|
| **Frontend UI**   | http://localhost:3000          | React dashboard (Vite dev server)    |
| **Backend API**   | http://localhost:8089          | FastAPI (Swagger at `/docs`)         |
| **API Docs**      | http://localhost:8089/docs     | Interactive Swagger UI               |
| **pgAdmin**       | http://localhost:5050          | DB admin (email: `admin@launchpad.local`, pw: `admin`) |

> **Note:** The frontend dev server (port 3000) automatically proxies `/api`, `/ws`, and `/health` requests to the backend on port 8089, so you only need to open http://localhost:3000 in your browser.

> **No Docker?** The application auto-creates the PostgreSQL database and applies all migrations on first connection. If you have a local PostgreSQL server running, skip Terminal 1 and just start the backend — it will create `launchpad_db` and all tables automatically. See [Step 4: Start the Database](#step-4-start-the-database) for details.

---

## Getting Started (Step-by-Step)

### Step 1: Clone the Repository

```bash
git clone <your-repo-url>
cd dell-e-launcpad-ai-agent-onboarding
```

### Step 2: Set Up Environment Variables

Copy the example environment file and fill in your credentials:

```bash
cp .env.example .env
```

Open `.env` in your editor and configure at minimum these values:

```bash
# ── Required for core functionality ─────────────────────────────

# Database (defaults work with Docker Compose — no change needed)
DATABASE_URL=postgresql://launchpad:launchpad@localhost:5432/launchpad_db

# OpenAI API key (required for LLM-powered agents)
OPENAI_API_KEY=sk-your-openai-api-key-here

# Application secret (generate a random 32+ character string)
APP_SECRET_KEY=your-secret-key-min-32-characters

# ── Required for email notifications ────────────────────────────
SMTP_HOST=smtp.your-company.com
SMTP_PORT=587
SMTP_USER=your-email@company.com
SMTP_PASSWORD=your-smtp-password
SMTP_FROM=noreply@company.com
EMAIL_FROM_NAME=LaunchPad AI
EMAIL_ACTION_TOKEN_SECRET=your-token-secret-min-32-characters

# ── Required for GitHub provisioning ────────────────────────────
GITHUB_TOKEN=ghp_your-github-personal-access-token
GITHUB_ORG=your-github-org-name

# ── Required for Teams notifications ────────────────────────────
TEAMS_TENANT_ID=your-azure-tenant-id
TEAMS_CLIENT_ID=your-teams-client-id
TEAMS_CLIENT_SECRET=your-teams-client-secret

# ── Required for IAM integration ────────────────────────────────
IAM_API_URL=https://iam.internal.example.com/api/v1
IAM_CLIENT_ID=your-iam-client-id
IAM_CLIENT_SECRET=your-iam-client-secret
```

> **Tip:** For local development and testing, only `DATABASE_URL` and `OPENAI_API_KEY` are strictly needed. The other integrations (GitHub, Teams, IAM, Nexus) can be left as placeholders — the system handles missing credentials gracefully.

### Step 3: Install Python Dependencies

**Option A: Using a virtual environment (recommended)**

```bash
# Create a virtual environment
python3 -m venv .venv

# Activate it
source .venv/bin/activate    # Linux/macOS
# .venv\Scripts\activate     # Windows

# Upgrade pip and install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# Install Playwright Chromium browser for Nexus login/provisioning automation
playwright install chromium
```

**Option B: Using the run.sh script (auto-creates venv)**

```bash
# This creates .venv, installs all deps + Playwright automatically
./run.sh
# (You can Ctrl+C after the "Installing dependencies" step if you
#  only want the deps and don't need VM provisioning)
```

### Step 4: Start the Database

The project uses PostgreSQL 16. You have two options:

**Option A: Docker (recommended for fresh setup)**

```bash
docker compose up -d postgres pgadmin
```

This starts:
- **PostgreSQL** on `localhost:5432` (user: `launchpad`, password: `launchpad`, database: `launchpad_db`)
- **pgAdmin** on `http://localhost:5050` (email: `admin@launchpad.local`, password: `admin`)

**Wait for PostgreSQL to be healthy:**

```bash
docker compose ps
```

You should see `launchpad_postgres` with status `healthy`.

**What happens with migrations (Docker):**
The SQL migration files in `src/db/migrations/` are automatically executed by PostgreSQL on first container startup (via Docker's `/docker-entrypoint-initdb.d` mechanism). This creates all tables, indexes, and seed data automatically.

> **Note:** Migrations only run on the first startup (when the volume is empty). If you need to re-run migrations, remove the volume first:
> ```bash
> docker compose down -v   # WARNING: This deletes all data
> docker compose up -d postgres pgadmin
> ```

**Option B: Without Docker (auto-create)**

If you have a local PostgreSQL instance running (or any reachable PostgreSQL server), the application will **automatically create the database and apply all migrations** on first connection. Just ensure `DATABASE_URL` in `.env` points to your PostgreSQL server:

```bash
DATABASE_URL=postgresql://launchpad:launchpad@localhost:5432/launchpad_db
```

On startup, the app:
1. Connects to the `postgres` maintenance database and creates `launchpad_db` if it doesn't exist (`ensure_database_exists()` in `src/db/repository.py`)
2. Creates an `_applied_migrations` tracking table and runs all pending `*.sql` files from `src/db/migrations/` in order (`Database.ensure_schema()`)
3. Gracefully falls back if the database already exists (idempotent)

This means **Docker is optional** — the app works identically whether the database was pre-created by Docker Compose or auto-created by the application.

### Step 5: Run the API Server

Start the FastAPI backend in a **separate terminal** (keep the database running):

```bash
# Make sure your venv is activated
source .venv/bin/activate

# Start the FastAPI server with hot-reload on port 8089
uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8089
```

> **Why port 8089?** The React frontend dev server (Vite) is configured to proxy `/api`, `/ws`, and `/health` requests to `localhost:8089`. Running the backend on this port ensures the frontend can communicate with the API without CORS issues. If you want to use a different port, update `src/ui/vite.config.ts` to match.

You should see output like:

```
INFO:     Uvicorn running on http://0.0.0.0:8089 (Press CTRL+C to quit)
INFO:     Started reloader process [12345] using StatReload
INFO:     Started server process [12346]
INFO:     Application startup complete.
```

### Step 6: Install and Launch the Frontend

Open a **third terminal** and start the React UI:

```bash
# Navigate to the UI directory
cd src/ui

# Install Node.js dependencies (first time only)
npm install

# Start the development server
npm run dev
```

The Vite dev server starts on http://localhost:3000. It proxies API requests to the backend automatically, so open http://localhost:3000 in your browser to use the full application.

You should see:

```
  VITE v8.x.x  ready in 500ms

  ➜  Local:   http://localhost:3000/
  ➜  Network: http://192.168.x.x:3000/
  ➜  press h + enter to show help
```

### Step 7: Verify Everything Works

Open these URLs in your browser:

| URL | What It Shows |
|-----|--------------|
| http://localhost:3000 | **Frontend UI** — the main dashboard (start here) |
| http://localhost:8089/docs | Interactive API documentation (Swagger UI) |
| http://localhost:8089/health | Health check — should return `{"status": "ok"}` |
| http://localhost:8089/ready | Readiness check — verifies DB connectivity |
| http://localhost:8089/metrics | Application metrics (uptime, version) |
| http://localhost:5050 | pgAdmin — database management UI |

**Quick API test with curl:**

```bash
# Health check
curl http://localhost:8089/health
# Expected: {"status":"ok","components":{"api":"ok","database":"ok"}}

# List entitlement matrix (seeded data)
curl http://localhost:8089/api/entitlements
```

**Summary of running services:**

```
┌─────────────────┬──────────────────────────────────┬────────┐
│ Service         │ How to Start                     │ Port   │
├─────────────────┼──────────────────────────────────┼────────┤
│ PostgreSQL      │ docker compose up -d postgres     │ 5432   │
│ pgAdmin         │ docker compose up -d pgadmin      │ 5050   │
│ Backend (API)   │ uvicorn ... --port 8089           │ 8089   │
│ Frontend (UI)   │ cd src/ui && npm run dev          │ 3000   │
└─────────────────┴──────────────────────────────────┴────────┘
```

---

## How to Onboard a New Employee

Once the API server and database are running, follow these steps to onboard a new hire end-to-end.

### Pre-Seeded Roles

The seed data (`src/db/migrations/003_seed_data.sql`) includes entitlement rules for three roles:

| Role | Business Unit | Team | Entitlements |
|------|--------------|------|-------------|
| `backend-engineer` | `cloud` | `platform` | 8 access grants (IAM groups, GitHub repos, Teams channels, SSH keys) |
| `data-engineer` | `analytics` | `data` | 7 access grants |
| `devops-engineer` | `cloud` | `infrastructure` | 8 access grants |

### Step 1: Create an Onboarding Session

```bash
curl -X POST http://localhost:8089/api/sessions \
  -H "Content-Type: application/json" \
  -d '{
    "employee_id": "EMP001",
    "email": "jane.doe@company.com",
    "role": "backend-engineer",
    "business_unit": "cloud",
    "team": "platform",
    "created_by": "manager@company.com",
    "dry_run": false
  }'
```

**Response (201 Created):**
```json
{
  "id": "a1b2c3d4-...",
  "employee_id": "EMP001",
  "email": "jane.doe@company.com",
  "role": "backend-engineer",
  "business_unit": "cloud",
  "team": "platform",
  "status": "INITIATED",
  "dry_run": false,
  "correlation_id": "e5f6g7h8-...",
  "started_at": "2026-04-08T12:00:00Z",
  "completed_at": null
}
```

Save the `id` value -- you'll need it for subsequent steps.

### Step 2 (Optional): Chat with the AI Orchestrator

Use the chat endpoint to have the LLM-powered Orchestrator Agent profile the new hire:

```bash
curl -X POST http://localhost:8089/api/sessions/{session_id}/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "I am a backend engineer joining the platform team. I need access to our microservices repos and the staging environment.",
    "conversation_history": []
  }'
```

The Orchestrator uses GPT-4o to understand the request and can refine the access plan.

### Step 3: Run the Onboarding Pipeline

This triggers the full automated workflow:

```bash
curl -X POST http://localhost:8089/api/sessions/{session_id}/run \
  -H "Content-Type: application/json" \
  -d '{"manager_email": "manager@company.com"}'
```

**What happens behind the scenes:**

1. **Policy Lookup** -- queries the entitlement matrix for matching role/BU/team rules
2. **Compliance Review** -- the Compliance Agent validates grants and separates them into:
   - **Standard grants** (no approval needed) -- provisioned immediately
   - **Privileged grants** (approval required) -- sent to manager for approval
3. **Checklist Generation** -- creates an onboarding checklist (access, environment, collaboration items)
4. **Approval Requests** -- for privileged resources, creates approval requests and emails the manager
5. **Provisioning** -- provisions standard grants across IAM, GitHub, Nexus VMs, and Teams
6. **VM Environment Setup** -- for any provisioned Nexus VMs: waits for VM readiness (API poll + SSH probe), then runs `VMSetup.run_full_setup()` via SSH:
   - *Steps 1-7 (sequential):* System update & base packages, Dell CA certificates, Git + credentials, Docker + Compose + Buildx + cleanup + registry login, Python 3 + pip, Java 21, Maven
   - *Steps 8-11 (**parallel** via `asyncio.gather`):* Binary downloads — Go (curl), Node.js via nvm (curl), kubectl (curl), Kafka CLI tools (wget, optional) — 4 steps run concurrently
   - *Steps 12+ (sequential):* Verification — clone repo, make targets

   Skipped if `NEXUS_VM_DEFAULT_PASSWORD` is not set.
7. **Verification** -- auto-verifies provisioned resources against the checklist
8. **Completion** -- marks the session as `COMPLETED` or `PARTIALLY_COMPLETED`

**Response:**
```json
{
  "status": "COMPLETED",
  "provisioned": ["platform-api", "cloud-engineers", "cloud-platform-team"],
  "pending_approvals": 1,
  "failed": [],
  "violations": []
}
```

### Step 4: Check Session Status

```bash
curl http://localhost:8089/api/sessions/{session_id}
```

### Step 5: View the Onboarding Checklist

```bash
curl http://localhost:8089/api/sessions/{session_id}/checklist
```

### Step 6: Handle Approvals (for Privileged Access)

**View pending approvals for a manager:**
```bash
curl "http://localhost:8089/api/approvals?approver_email=manager@company.com"
```

**Approve a request:**
```bash
curl -X POST http://localhost:8089/api/approvals/{approval_id}/decide \
  -H "Content-Type: application/json" \
  -d '{"decision": "approved", "note": "Approved for Q2 onboarding"}'
```

**Reject a request:**
```bash
curl -X POST http://localhost:8089/api/approvals/{approval_id}/decide \
  -H "Content-Type: application/json" \
  -d '{"decision": "rejected", "note": "Needs director-level approval first"}'
```

### Step 7: View the Audit Trail

Every action is logged to an immutable audit trail:

```bash
curl "http://localhost:8089/api/audit?session_id={session_id}"
```

### Try Dry-Run Mode First

To preview what would be provisioned without executing any real API calls:

```bash
# Create session with dry_run: true
curl -X POST http://localhost:8089/api/sessions \
  -H "Content-Type: application/json" \
  -d '{
    "employee_id": "EMP002",
    "email": "test.user@company.com",
    "role": "devops-engineer",
    "business_unit": "cloud",
    "team": "infrastructure",
    "created_by": "manager@company.com",
    "dry_run": true
  }'

# Run the pipeline -- returns simulated results
curl -X POST http://localhost:8089/api/sessions/{session_id}/run \
  -H "Content-Type: application/json" \
  -d '{"manager_email": "manager@company.com"}'
```

The response includes `simulated_grants` (what would be provisioned) and a `diff_report` (changes grouped by system).

### Using the React UI

If you started the frontend (`npm run dev` in `src/ui/`), open http://localhost:3000 in your browser. The UI provides:

- **Chat Interface** -- conversational onboarding with the Orchestrator Agent
- **Dashboard** -- session status, approval queue, analytics
- **Admin Panel** -- entitlement matrix management, audit viewer, system health

---

## Running with Docker Compose (Full Stack)

> **Docker Compose is optional.** The application auto-creates the PostgreSQL database and applies all migration files on first connection. If you prefer to run PostgreSQL locally without Docker, see [Step 4: Start the Database](#step-4-start-the-database) (Option B).

To run the entire backend stack (PostgreSQL + pgAdmin + API server) in Docker:

```bash
# Build and start all services
docker compose up --build

# Or run in the background
docker compose up --build -d
```

This starts three services:

| Service | Container | Host Port | Container Port | Description |
|---------|-----------|-----------|----------------|-------------|
| `postgres` | `launchpad_postgres` | 5432 | 5432 | PostgreSQL 16 database |
| `pgadmin` | `launchpad_pgadmin` | 5050 | 80 | Database management UI |
| `app` | `launchpad_app` | 8089 | 8000 | FastAPI application |

**Access points:**
- API: http://localhost:8089
- Swagger docs: http://localhost:8089/docs
- pgAdmin: http://localhost:5050

> The Docker Compose `app` service maps **host port 8089 → container port 8000**, matching the Vite frontend proxy target. This means `docker compose up --build` + `cd src/ui && npm run dev` works out of the box with no extra configuration.

**Stop all services:**

```bash
docker compose down          # Stop containers (keep data)
docker compose down -v       # Stop containers AND delete database data
```

**View logs:**

```bash
docker compose logs -f       # All services
docker compose logs -f app   # Just the API server
```

---

## Database Setup and Migrations

### Schema Overview

The project uses 12 database tables across 6 migration files:

| Migration | Tables | Purpose |
|-----------|--------|---------|
| `001_initial_schema.sql` | `entitlement_matrix`, `onboarding_sessions`, `audit_log`, `approval_requests`, `provisioning_tasks`, `onboarding_checklist` | Core schema — all 6 primary tables |
| `002_indexes.sql` | — | Performance indexes on all tables |
| `003_seed_data.sql` | — | Sample entitlement data (3 roles, 23 entries) |
| `004_push_subscriptions...sql` | `push_subscriptions`, `notification_preferences` | Real-time notification support |
| `005_email_notifications.sql` | `email_notifications`, `email_delivery_log` | Email queue and delivery tracking |
| `006_servicenow_catalog.sql` | `sn_service_catalog`, `sn_access_requests` | ServiceNow service catalog and access request tracking |

### How Migrations Run

Migrations are plain SQL files located in `src/db/migrations/`. They can run in two ways:

**1. Docker (automatic via init scripts):**
When the PostgreSQL Docker container starts for the first time, `docker-compose.yml` maps this directory to `/docker-entrypoint-initdb.d`:

```yaml
volumes:
  - ./src/db/migrations:/docker-entrypoint-initdb.d
```

**2. Application auto-create (no Docker required):**
On first connection, the application automatically creates the database and applies all migrations:

| Step | Function | Location | What It Does |
|------|----------|----------|-------------|
| 1 | `ensure_database_exists(dsn)` | `src/db/repository.py` | Connects to `postgres` maintenance DB, creates target database if missing |
| 2 | `Database.ensure_schema()` | `src/db/repository.py` | Creates `_applied_migrations` tracking table, runs pending `*.sql` files from `src/db/migrations/` in sorted order |
| 3 | `get_db()` | `src/api/deps.py` | Calls both functions on first connection, wrapped in try/except for graceful fallback |

- Migration 005 is idempotent (`IF NOT EXISTS` on `CREATE TABLE`, `ADD COLUMN IF NOT EXISTS`)
- All 6 migration files (001–006) are applied automatically in order
- Already-applied migrations are tracked in `_applied_migrations` and skipped on subsequent startups

### Running Migrations Manually

If you're using an external PostgreSQL instance (not Docker), run the migrations manually in order:

```bash
psql -h localhost -U launchpad -d launchpad_db -f src/db/migrations/001_initial_schema.sql
psql -h localhost -U launchpad -d launchpad_db -f src/db/migrations/002_indexes.sql
psql -h localhost -U launchpad -d launchpad_db -f src/db/migrations/003_seed_data.sql
psql -h localhost -U launchpad -d launchpad_db -f src/db/migrations/004_push_subscriptions_and_notification_preferences.sql
psql -h localhost -U launchpad -d launchpad_db -f src/db/migrations/005_email_notifications.sql
psql -h localhost -U launchpad -d launchpad_db -f src/db/migrations/006_servicenow_catalog.sql
```

### Connecting to the Database with pgAdmin

1. Open http://localhost:5050
2. Login with email `admin@launchpad.local`, password `admin`
3. Add a new server:
   - **Name:** LaunchPad (any name)
   - **Host:** `postgres` (if pgAdmin runs in Docker) or `localhost` (if pgAdmin runs locally)
   - **Port:** `5432`
   - **Username:** `launchpad`
   - **Password:** `launchpad`
   - **Database:** `launchpad_db`

---

## Frontend (React UI)

The project includes a React + TypeScript frontend built with Vite, located in `src/ui/`.

### Setting Up the Frontend

```bash
# Navigate to the UI directory
cd src/ui

# Install Node.js dependencies
npm install

# Start the development server
npm run dev
```

The UI dev server runs on **http://localhost:3000** (configured in `src/ui/vite.config.ts`).

**API proxy configuration** (in `vite.config.ts`):

| Path prefix | Proxied to | Protocol |
|-------------|------------|----------|
| `/api/*` | `http://localhost:8089` | HTTP |
| `/ws/*` | `ws://localhost:8089` | WebSocket |
| `/health` | `http://localhost:8089` | HTTP |

This means the frontend makes API calls to its own origin (port 3000), and Vite transparently forwards them to the backend on port 8089. Make sure the backend is running on port 8089 before starting the frontend (see [Step 5](#step-5-run-the-api-server)).

### Frontend Components

| Section | Components | Description |
|---------|-----------|-------------|
| **Access** | AccessRequestDashboard, ServiceTile, ConfirmationDialog, RequestAllDialog, RequestStatusCard | ServiceNow access request automation (one-click, zero-typing) |
| **Admin Panel** | AuditLogViewer, EmailMetricsPanel, EmergencyRollback, EntitlementMatrixAdmin, FAQManager, SystemHealthPanel | IT admin tools |
| **Chat** | ChatInterface | Conversational onboarding with the Orchestrator Agent |
| **Dashboard** | AccessGuide, LabVMSetup, AnalyticsDashboard, ApprovalQueue, EmailPreferences, FAQSection, PolicyMatrixManager, ResourceHub | Manager and new hire dashboards |

### Building for Production

```bash
cd src/ui
npm run build
```

Build output goes to `src/ui/dist/`.

---

## Running Tests

### Unit Tests

```bash
# Run all unit tests with verbose output
pytest tests/unit/ -v

# Run with coverage report
pytest tests/unit/ --cov=src --cov-report=term-missing -v

# Run a specific test file
pytest tests/unit/test_state_machine.py -v

# Run a specific test function
pytest tests/unit/test_state_machine.py::test_valid_transitions -v
```

### Integration Tests

```bash
# Run integration tests (requires running database)
pytest tests/integration/ -v
```

### All Tests

```bash
# Run everything
pytest -v

# With coverage
pytest --cov=src --cov-report=term-missing --cov-report=html -v
```

The HTML coverage report is generated in `htmlcov/` — open `htmlcov/index.html` in a browser.

### Test Configuration

Test settings are in `pytest.ini`:

```ini
[pytest]
asyncio_mode = auto          # Async tests run automatically
testpaths = tests            # Test discovery directory
python_files = test_*.py     # Test file pattern
python_classes = Test*        # Test class pattern
python_functions = test_*     # Test function pattern
addopts = -v --tb=short      # Verbose output, short tracebacks
```

### Test File Overview

| Test File | What It Tests |
|-----------|--------------|
| `test_state_machine.py` | Session state transitions (10 states) |
| `test_session_manager.py` | Session lifecycle management |
| `test_policy_engine.py` | Entitlement matrix lookups |
| `test_approval_manager.py` | Approval workflow logic |
| `test_escalation.py` | 3-level approval escalation |
| `test_audit_logger.py` | Append-only audit logging |
| `test_circuit_breaker.py` | Circuit breaker (open/closed/half-open) |
| `test_guardrails.py` | LLM parameter validation |
| `test_compensation.py` | Saga rollback orchestration |
| `test_idempotency.py` | Duplicate provisioning prevention |
| `test_dryrun_simulator.py` | Dry-run simulation mode |
| `test_checklist_generator.py` | Auto-generated onboarding checklists |
| `test_event_bus.py` | Pub/sub event system |
| `test_connection_manager.py` | WebSocket connection management |
| `test_push_notifications.py` | Web Push notification delivery |
| `test_email_*.py` (6 files) | Email queue, sender, templates, tokens, digest, service |
| `test_api_sessions.py` | FastAPI session endpoint tests |
| `test_retry.py` | Retry logic with exponential backoff |

---

## API Reference

### Session Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/sessions` | Create or resume an onboarding session |
| `GET` | `/api/sessions/{id}` | Get session status and details |
| `POST` | `/api/sessions/{id}/chat` | Chat with the Orchestrator Agent |
| `POST` | `/api/sessions/{id}/run` | Run the full onboarding pipeline |

### Checklist Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/sessions/{id}/checklist` | Get checklist with progress |
| `POST` | `/api/sessions/{id}/checklist/{item_id}/complete` | Manual sign-off on a checklist item |

### Approval Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/approvals?approver_email=` | List pending approvals for an approver |
| `POST` | `/api/approvals/{id}/decide` | Approve or reject a request |

### ServiceNow Service Catalog Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/services-catalog` | List all active services from the SN catalog |
| `GET` | `/api/services-catalog/{id}` | Get a single service by ID |
| `POST` | `/api/access-requests` | Submit a single ServiceNow access request |
| `POST` | `/api/access-requests/bulk` | Submit multiple access requests at once |
| `GET` | `/api/access-requests?requester_id=` | List access requests for a requester (auto-refreshed status) |
| `GET` | `/api/access-guide` | Structured access guide (SN flows, docs, setup, essential sites) |

### LabVM Setup (Nexus VM Provisioning) Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/service-catalog/labvm/provision` | Provision a new VM via the Nexus backoffice API |
| `GET` | `/api/service-catalog/labvm/{reservation_id}/status` | Check VM reservation status |
| `DELETE` | `/api/service-catalog/labvm/{reservation_id}` | Destroy/release a VM reservation |
| `GET` | `/api/service-catalog/labvm/catalog` | List available VM images from Nexus catalog |
| `GET` | `/api/service-catalog/labvm/reservations` | List existing VM reservations |

### Entitlement Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/entitlements` | List the entitlement matrix |
| `POST` | `/api/entitlements` | Create a new entitlement row |

### Audit Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/audit?session_id=` | Query audit log (filterable) |
| `GET` | `/api/audit/export?fmt=csv` | Export audit log as CSV |
| `GET` | `/api/audit/sessions/{id}/rollback/preview` | Preview rollback actions |
| `POST` | `/api/audit/sessions/{id}/rollback` | Execute emergency rollback |

### Health & Monitoring

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Health check |
| `GET` | `/ready` | Readiness check (verifies DB connectivity) |
| `GET` | `/metrics` | Application metrics (uptime, version) |

---

## Environment Variable Reference

Below is the complete list of environment variables grouped by category. Copy `.env.example` to `.env` and fill in the values.

### Database

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql://launchpad:launchpad@localhost:5432/launchpad_db` | PostgreSQL connection string |
| `DATABASE_POOL_SIZE` | `10` | Connection pool size |

### OpenAI / LLM

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | — | **Required.** Your OpenAI API key |
| `OPENAI_MODEL_PRIMARY` | `gpt-4o` | Primary LLM model |
| `OPENAI_MODEL_FALLBACK` | `gpt-3.5-turbo` | Fallback model if primary fails |
| `OPENAI_TEMPERATURE_DECISION` | `0.2` | Temperature for decision-making tasks |
| `OPENAI_TEMPERATURE_CONVERSATION` | `0.7` | Temperature for conversational tasks |

### IAM System

| Variable | Default | Description |
|----------|---------|-------------|
| `IAM_API_URL` | — | IAM API base URL |
| `IAM_CLIENT_ID` | — | OAuth 2.0 client ID |
| `IAM_CLIENT_SECRET` | — | OAuth 2.0 client secret |
| `IAM_TOKEN_URL` | — | OAuth 2.0 token endpoint |

### GitHub

| Variable | Default | Description |
|----------|---------|-------------|
| `GITHUB_TOKEN` | — | Personal Access Token |
| `GITHUB_ORG` | — | GitHub organization name |
| `GITHUB_API_URL` | `https://api.github.com` | GitHub API base URL |

### Nexus Infrastructure

| Variable | Default | Description |
|----------|---------|-------------|
| `NEXUS_API_URL` | — | Nexus portal URL |
| `NEXUS_BACKOFFICE_URL` | — | Nexus backoffice API URL |
| `NEXUS_BEARER_TOKEN` | — | Bearer token for REST API |
| `NEXUS_USERNAME` | — | Dell NTID (for browser automation) |
| `NEXUS_PASSWORD` | — | Okta password (for browser automation) |
| `NEXUS_DEFAULT_VM_IMAGE` | `Q1 26 MAR PUB Ubuntu 24.04` | Default VM image to provision |
| `NEXUS_DEFAULT_VM_SIZE` | `medium` | Default VM size |
| `NEXUS_DEFAULT_LOCATION` | — | Default datacenter location |
| `NEXUS_DEFAULT_GROUP` | — | Default Nexus group |
| `NEXUS_VM_DEFAULT_PASSWORD` | — | Default SSH password for newly provisioned VMs. Used by the CrewAI Provisioning Agent to SSH in and run automated dev environment setup. Leave blank to skip auto-setup. |

### Microsoft Teams

| Variable | Default | Description |
|----------|---------|-------------|
| `TEAMS_TENANT_ID` | — | Azure AD tenant ID |
| `TEAMS_CLIENT_ID` | — | OAuth 2.0 client ID |
| `TEAMS_CLIENT_SECRET` | — | OAuth 2.0 client secret |
| `TEAMS_WEBHOOK_URL` | — | Incoming webhook URL |

### Email (SMTP)

| Variable | Default | Description |
|----------|---------|-------------|
| `SMTP_HOST` | — | SMTP server hostname |
| `SMTP_PORT` | `587` | SMTP port (587 for TLS) |
| `SMTP_USER` | — | SMTP username |
| `SMTP_PASSWORD` | — | SMTP password |
| `SMTP_FROM` | — | From address for emails |
| `EMAIL_FROM_NAME` | `LaunchPad AI` | Display name in emails |
| `EMAIL_ACTION_TOKEN_SECRET` | — | Secret for email action token signing (min 32 chars) |
| `EMAIL_ACTION_TOKEN_MAX_AGE` | `86400` | Token expiry in seconds (24h) |
| `EMAIL_RATE_LIMIT_PER_SECOND` | `10` | Email send rate limit |

### Alerting

| Variable | Default | Description |
|----------|---------|-------------|
| `PAGERDUTY_ROUTING_KEY` | — | PagerDuty integration key |
| `OPSGENIE_API_KEY` | — | Opsgenie API key |

### Application

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_SECRET_KEY` | — | Application secret (min 32 chars) |
| `APP_ENV` | `development` | Environment (`development`, `staging`, `production`) |
| `APP_HOST` | `0.0.0.0` | Bind host |
| `APP_PORT` | `8000` | Bind port |
| `LOG_LEVEL` | `INFO` | Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Allowed CORS origins (comma-separated) |

### Feature Flags

| Variable | Default | Description |
|----------|---------|-------------|
| `FEATURE_DRY_RUN_ENABLED` | `true` | Enable dry-run simulation mode |
| `FEATURE_NEXUS_INTEGRATION_ENABLED` | `false` | Enable live Nexus VM provisioning |

### ServiceNow Integration

| Variable | Default | Description |
|----------|---------|-------------|
| `SERVICENOW_MODE` | `mock` | Client mode: `mock` (in-memory simulation) or `real` (Phase 2) |
| `SERVICENOW_INSTANCE` | — | ServiceNow instance name (e.g., `emcesm`) |
| `SERVICENOW_USER` | — | ServiceNow API username |
| `SERVICENOW_PASSWORD` | — | ServiceNow API password |
| `SERVICENOW_URL` | `https://emcesm.service-now.com` | ServiceNow portal URL for UI links |
| `STATUS_CACHE_TTL_SECONDS` | `30` | Cache TTL before re-polling SN for status |

### Real-Time / WebSocket

| Variable | Default | Description |
|----------|---------|-------------|
| `VAPID_PRIVATE_KEY` | — | VAPID private key (base64) for Web Push |
| `VAPID_PUBLIC_KEY` | — | VAPID public key (base64) for Web Push |
| `VAPID_CONTACT_EMAIL` | — | Contact email for VAPID |
| `WS_MAX_CONNECTIONS` | `200` | Max concurrent WebSocket connections |
| `WS_HEARTBEAT_INTERVAL_S` | `30` | WebSocket heartbeat interval (seconds) |
| `WS_HEARTBEAT_TIMEOUT_S` | `90` | WebSocket heartbeat timeout (seconds) |
| `WS_BATCH_WINDOW_MS` | `500` | Event batching window (milliseconds) |
| `WS_MAX_BATCH_SIZE` | `20` | Max events per batch |
| `WS_MAX_SUBSCRIPTIONS` | `10` | Max subscriptions per connection |
| `WS_QUEUE_MAX_SIZE` | `100` | Max event queue size |

### VM Setup

| Variable | Default | Description |
|----------|---------|-------------|
| `VM_SETUP_CMD_TIMEOUT_SECS` | `600` | Default SSH command timeout (seconds) |
| `VM_SETUP_DOCKER_BUILD_TIMEOUT_SECS` | `900` | Docker build timeout (seconds) |
| `VM_SETUP_LONG_TIMEOUT_SECS` | `3600` | Component test timeout (seconds) |
| `INPUT_TIMEOUT_SECS` | `180` | Interactive prompt timeout (seconds) |
| `VM_GO_VERSION` | `1.25.5` | Go version to install |
| `VM_JAVA_VERSION` | `21` | Java (OpenJDK) major version |
| `VM_NVM_VERSION` | `0.40.1` | NVM installer version |
| `VM_KUBECTL_VERSION` | `1.30.0` | kubectl version |
| `VM_KAFKA_VERSION` | `2.8.2` | Apache Kafka version |
| `VM_KAFKA_SCALA_VERSION` | `2.13` | Kafka Scala version |

### Docker Registry (for VM Setup)

| Variable | Default | Description |
|----------|---------|-------------|
| `DOCKER_REGISTRY_URL` | — | Private Docker registry URL |
| `DOCKER_REGISTRY_USERNAME` | — | Registry username |
| `DOCKER_REGISTRY_PASSWORD` | — | Registry password |

---

## VM Provisioning and Setup

The project includes tools for provisioning VMs via the Dell Nexus portal and setting up a full development environment on them.

### Automated VM Setup (CrewAI Pipeline)

When the onboarding pipeline provisions a `nexus_vm` grant, the CrewAI Provisioning Agent automatically sets up the development environment on the new VM. This eliminates the need for manual `run.sh` / `test_nexus_integration.py` execution.

**Pipeline flow:**

```
provision_standard_grants          setup_provisioned_vms
       │                                  │
       ├─ POST /reservations ──►          ├─ Poll Nexus API (status = running)
       │  (Nexus Backoffice)              ├─ Probe SSH connectivity
       │                                  ├─ Auto-detect OS (Ubuntu / OpenSUSE)
       └─ Stores vm_provision_results     └─ VMSetup.run_full_setup() via SSH
          in pipeline_state                  (parallel binary downloads via asyncio.gather)
```

**VMSetup execution model:**

| Steps | Mode | Description | Why |
|-------|------|-------------|-----|
| **1-7 — Sequential setup** | Sequential | System update, CA certs, Git + credentials, Docker + Compose + Buildx + cleanup + registry login, Python 3 + pip, Java 21, Maven | Foundation and package installs — must run in order |
| **8-11 — Binary downloads** | **Parallel** (`asyncio.gather`) | Go (curl), Node.js via nvm (curl), kubectl (curl), Kafka CLI (wget, optional) | 4 independent binary downloads run concurrently |
| **12+ — Verification** | Sequential | Clone repo, `make` targets | Validates entire toolchain end-to-end |

**Requirements:**
- Set `NEXUS_VM_DEFAULT_PASSWORD` in `.env` (SSH password for the VM)
- If blank, VM setup is skipped gracefully (the VM is still provisioned, just not configured)

**Design decisions:**
- **Checkpoint/resume** — VMSetup saves progress; interrupted setups resume on retry
- **Two-phase readiness** — API status poll + SSH probe before attempting setup
- **OS auto-detection** — image name is parsed to select `apt-get` or `zypper`
- **Full audit trail** — `vm_setup_started/completed/failed/skipped` logged with correlation ID

### LabVM Setup (UI-Integrated Nexus Provisioning)

The LaunchPad UI includes a **LabVM Setup** page (`/labvm-setup`) that integrates directly with the Nexus backoffice REST API. This allows new hires to provision development VMs without navigating the Nexus web portal manually.

```mermaid
sequenceDiagram
    participant User as New Hire (UI)
    participant API as FastAPI Backend
    participant Nexus as Nexus Backoffice API
    participant VM as Provisioned VM

    User->>API: POST /api/service-catalog/labvm/provision
    API->>Nexus: POST /reservations (Bearer token)
    Nexus-->>API: reservation_id, vm_id, ip_address
    API-->>User: VM details + SSH command

    User->>API: GET /api/service-catalog/labvm/{id}/status
    API->>Nexus: GET /reservations/{id}
    Nexus-->>API: status, ip_address
    API-->>User: VM status

    User->>VM: ssh ubuntu@{ip_address}
    Note over User,VM: Follow dev environment setup
```

**Features:**
- Fill-in form for VM provisioning (owner email, image, size, group, location)
- Catalog image dropdown populated from Nexus
- Real-time provisioning status with reservation ID and IP address
- Copy-to-clipboard SSH command after provisioning
- List and manage existing VM reservations
- Post-setup guide with development environment instructions

**Prerequisites:**
- A valid Nexus Bearer token must be set in `NEXUS_BEARER_TOKEN` (see [nexus_login.py](#utility-scripts) to extract one)
- Or use `NEXUS_USERNAME` and `NEXUS_PASSWORD` for browser automation fallback

### WSL Setup (Windows Subsystem for Linux)

For developers using Dell laptops (Windows), the **Access Guide** and **Resources** pages include a comprehensive WSL setup guide:

```mermaid
flowchart TD
    A[Install BeyondTrust PMW from Company Portal] --> B[Request 24-Hour Power User Workstyle via My IT]
    B --> C[Wait for approval + reboot]
    C --> D[Open elevated PowerShell]
    D --> E["Run: wsl --install"]
    E --> F[Reboot & set UNIX credentials]
    F --> G[Update packages & install dev tools]
    G --> H[Install Docker inside WSL]
    H --> I[Configure Git & generate SSH key]
    I --> J[Add SSH key to GitHub]
    J --> K[Follow Developer Machine Setup guide]
```

**Reference:** [WSL / Linux Setup Guide on Confluence](https://confluence.cec.lab.emc.com/spaces/SAASPS/pages/1592488632/WSL+Linux+Setup)

### One-Command Setup

```bash
./run.sh
```

This script handles everything end-to-end:

1. **Environment bootstrap** — creates a Python venv, installs all dependencies, installs Playwright + Chromium
2. **Interactive menu** — choose between:
   - **Option 1**: Connect to an existing VM (provide IP + SSH credentials)
   - **Option 2**: Create a new VM via Nexus portal (browser automation)
3. **VM creation** (Option 2) — automates the full Nexus workflow:
   - Opens Nexus portal via headless Chromium + Xvfb
   - Logs in via Okta SSO (credentials from `.env`)
   - Navigates to Catalog, selects the image
   - Fills reservation form and submits
   - Waits for provisioning (~10 min)
   - Auto-detects the VM IP address
4. **Environment setup** — connects via SSH and runs the setup:
   - *Steps 1-7:* System packages, Dell CA certs, Git + credentials, Docker + Compose + Buildx + cleanup + registry login, Python 3 + pip, Java 21, Maven
   - *Steps 8-11 (parallel):* Go, Node.js (nvm), kubectl, Kafka CLI — 4 binary downloads concurrently via `asyncio.gather`
   - *Steps 12+:* Optional repo clone, make target verification

### Supported Operating Systems

| OS | Package Manager | Default SSH User |
|----|----------------|-----------------|
| Ubuntu 24.04 / 22.04 | `apt-get` | `ubuntu` |
| OpenSUSE Leap 15.x | `zypper` | `root` |

Switch OS by changing one line in `.env`:

```bash
NEXUS_DEFAULT_VM_IMAGE=Q1 26 MAR PUB OpenSUSE Leap 15.6
```

### Resume After Interruption

If the SSH connection drops or the script is interrupted, re-run the same command. The setup uses a two-layer resume system:

1. **Checkpoint file** (`setup_checkpoint.json`) — saved after every step, skips completed steps on re-run
2. **Probe-based detection** — SSHes into the VM and checks if software is already installed

### Repo Verification Steps

When Git credentials are configured, the setup can clone a repo and run verification:

| Step | Default Timeout | Retries |
|------|----------------|---------|
| `make compile-local` | 600s (10 min) | 1 |
| `make unit-test-local` | 600s (10 min) | 1 |
| `make docker-build` | 900s (15 min) | 2 |
| `make component-test` | 3600s (60 min) | 2 |

### Utility Scripts

| Script | Purpose |
|--------|---------|
| `nexus_login.py` | Opens a browser to extract Okta Bearer token |
| `debug_okta_flow.py` | Step-by-step Okta login debugger with screenshots |
| `test_nexus_integration.py` | Interactive test: create VM + run full environment setup |
| `run.sh` | One-command runner for venv + deps + VM creation + setup |

---

## Integrations

| System | Purpose | Auth Method |
|--------|---------|------------|
| IAM | SSO group membership provisioning | OAuth 2.0 client credentials |
| GitHub | Repo access, SSH key management | Personal Access Token |
| Nexus | Ubuntu / OpenSUSE VM provisioning + automated dev environment setup | Bearer token (REST API) or Okta SSO (browser) |
| Microsoft Teams | Channel membership, DMs, approvals | OAuth 2.0 (Graph API) |
| ServiceNow | Service catalog access requests (Confluence, GitHub, Jira) | Mock mode (dev) / REST API (prod) |
| SMTP | Email notifications, approval emails | Username/password |
| PagerDuty / Opsgenie | Alerting for escalations | API key |

### Nexus Authentication Methods

| Method | Module | Use Case |
|--------|--------|----------|
| **Bearer token** | `NexusTool` (`src/tools/nexus_tool.py`) | REST API calls. Token extracted via `nexus_login.py` |
| **Browser automation** | `NexusBrowserTool` (`src/tools/nexus_browser.py`) | Headless Okta SSO login via Playwright |
| **Cookie-based auth** | `nexus_cookie_auth.py` | Manual SSO login, saves cookies for reuse |

---

## Key Design Decisions

| Pattern | Description |
|---------|-------------|
| **Saga compensation** | Every provisioning step stores a `compensation_action` before execution. On failure, steps are rolled back in reverse order. |
| **Idempotency** | Keys formatted as `{session_id}:{task_type}:{target_resource}` prevent duplicate provisioning on retry. |
| **Circuit breaker** | Per external system (IAM, GitHub, Nexus, Teams) — opens after 5 failures, half-open after 60s. |
| **LLM Guardrails** | All LLM tool-call parameters validated against entitlement matrix before execution — prevents hallucinated resource names. |
| **Dry-run mode** | Full workflow simulation without real API calls. Generates grant preview + compliance diff report. |
| **Event-driven architecture** | Internal EventBus with pub/sub for decoupled real-time updates via WebSocket and email. |
| **Append-only audit** | Every action is logged to an immutable audit trail with correlation IDs for traceability. |
| **Automated VM setup** | Newly provisioned Nexus VMs are automatically configured via SSH. Steps 1-7 run sequentially (system update, certs, Git, Docker, Python, Java, Maven), steps 8-11 run **in parallel** via `asyncio.gather` (4 binary downloads: Go, Node.js/nvm, kubectl, Kafka), steps 12+ run sequentially (repo clone, make targets). Two-phase readiness check (API + SSH probe), OS auto-detection, checkpoint/resume for interrupted setups. Backward compatible — skipped if `NEXUS_VM_DEFAULT_PASSWORD` is blank. |

---

## Architecture Review & Improvements (April 2026)

A comprehensive architectural review identified and fixed issues across backend, frontend, and documentation. All changes passed TypeScript build verification (`tsc -b && vite build`).

### Backend Fixes

| File | Issue | Fix |
|------|-------|-----|
| `src/api/deps.py` | Race condition in `get_db()` — concurrent requests could initialize the database engine multiple times | Added `asyncio.Lock()` with double-checked locking pattern |
| `src/saga/idempotency.py` | Fixed 2-second polling interval caused CPU waste under contention | Replaced with exponential backoff (1.0s base, 1.5x multiplier, 10s cap) using `time.monotonic()` |
| `src/email/service.py` | Null pointer if `handle_event()` called before queue initialized | Added null guard (`if not self._queue: return`) at method entry |
| `src/api/main.py` | `/metrics` endpoint returned Unix timestamp instead of uptime seconds | Fixed to compute `time.monotonic() - _start_time` |

### Frontend Fixes

| File | Issue | Fix |
|------|-------|-----|
| `src/ui/src/App.tsx` | No error boundary — unhandled React errors crash the entire app | Wrapped `<Routes>` with new `<ErrorBoundary>` component |
| `src/ui/src/components/shared/ErrorBoundary.tsx` | (new file) | React error boundary with retry capability and user-friendly error display |
| `src/ui/src/components/shared/ReconnectionToast.tsx` | Missing accessibility attributes on reconnection toast | Added `role="alert"` and `aria-live="polite"` |
| `src/ui/src/components/dashboard/AnalyticsDashboard.tsx` | Dashboard showed hardcoded mock data instead of real session analytics | Complete rewrite using `useSessions()` hook — computes real totals, completion rate, average duration, weekly buckets, and status breakdown |
| `src/ui/src/components/chat/ChatInterface.tsx` | `canRunOnboarding` guard excluded valid states | Added "INITIATED" and "RETRY" to the allowed states list |
| `src/ui/src/hooks/queries.ts` | `useEntitlements` refetched on every render (no stale time) | Added `staleTime: 5 * 60 * 1000` to prevent unnecessary network requests |

### Documentation Added

| File | Description |
|------|-------------|
| `specs/005-servicenow-integration/spec.md` | Full feature spec for the ServiceNow integration (5 user stories, 12 functional requirements, data model, state diagram) |
| `specs/005-servicenow-integration/contracts/service-catalog-api.md` | REST API contract for all 6 service catalog endpoints |
| `specs/architecture/ARCHITECTURE.md` | Comprehensive architecture document with system context, component architecture, data flow, database ER diagram, event bus, saga compensation, security, 7 ADRs, and deployment topology |

---

## Troubleshooting

### Common Issues

**Database connection refused:**
```
sqlalchemy.exc.OperationalError: could not connect to server
```
- Make sure PostgreSQL is running: `docker compose ps`
- Check the `DATABASE_URL` in `.env` matches your setup
- If using Docker Compose, ensure the container is healthy: `docker compose logs postgres`

**Port 8000 already in use:**
```
ERROR: [Errno 98] Address already in use
```
- Find and kill the process: `lsof -ti:8000 | xargs kill -9`
- Or use a different port: `uvicorn src.api.main:app --port 8001`

**Module not found errors:**
```
ModuleNotFoundError: No module named 'src'
```
- Make sure you're running from the project root directory
- Set `PYTHONPATH`: `export PYTHONPATH=$(pwd)`
- Or ensure your venv is activated: `source .venv/bin/activate`

**Docker Compose build fails:**
```
ERROR: Service 'app' failed to build
```
- Ensure Docker daemon is running: `docker info`
- Try building with no cache: `docker compose build --no-cache`

**Migrations not running (empty database):**
- **With Docker:** Migrations only run on first PostgreSQL container start with an empty volume. Reset: `docker compose down -v && docker compose up -d postgres`
- **Without Docker:** The application auto-creates the database and applies all migrations on startup. If tables are missing, restart the API server — it will detect and apply pending migrations automatically via `ensure_schema()`.

**pgAdmin can't connect to PostgreSQL:**
- Use hostname `postgres` (not `localhost`) when both run in Docker
- Use hostname `localhost` if pgAdmin runs outside Docker

**Tests fail with async errors:**
- Ensure `pytest-asyncio` is installed: `pip install pytest-asyncio`
- Check `pytest.ini` has `asyncio_mode = auto`

**OpenAI API errors:**
- Verify your API key: `echo $OPENAI_API_KEY`
- Check your OpenAI account has sufficient credits
- Ensure the model name is correct in `.env`

---

## Implementation Phases

| Phase | Duration | Deliverable |
|-------|----------|-------------|
| Phase 0 — PoC | 1 week | Single agent calling one real API |
| Phase 1 — MVP | 9 weeks | Full 4-agent pipeline, all integrations, UI |
| Phase 2 — Enhancement | 6 weeks | Multi-language, analytics, contract tests |
| Phase 3 — Scale | 4 weeks | Production rollout, HR integration, DR |

---

## Spec-Driven Development

This project uses two complementary spec-driven frameworks — **Speckit** for feature-level specification and planning, and **OpenSpec** for change management with artifact-based workflows. Both enforce a shared [10-principle constitution](#constitution) that governs all development.

### Speckit

[Speckit](https://speckit.dev) (v0.3.2) provides structured feature specification, implementation planning, and task breakdown with sequential branch numbering.

**Configuration:** `.specify/init-options.json`

```json
{
  "ai": "windsurf",
  "branch_numbering": "sequential",
  "speckit_version": "0.3.2"
}
```

**Workflow commands:**

| Command | Action | Output |
|---------|--------|--------|
| `/speckit.new` | Create a new feature branch with auto-numbering | `specs/###-feature-name/spec.md` |
| `/speckit.plan` | Generate implementation plan with constitution check | `plan.md` |
| `/speckit.tasks` | Break down into trackable tasks by user story | `tasks.md` |
| `/speckit.apply` | Implement tasks with progress tracking | Code changes |

**Feature specs directory:** `specs/`

Each feature gets a sequentially numbered directory with a full artifact set:

```
specs/
├── 002-ai-onboarding-automation/
│   ├── spec.md          # 8 user stories (P1-P3), 22 functional requirements
│   ├── plan.md          # Implementation plan with constitution compliance check
│   ├── tasks.md         # Phase-based implementation tasks
│   ├── research.md      # Phase 0 research output
│   ├── data-model.md    # Database schema design
│   ├── quickstart.md    # Quick-start guide
│   └── contracts/       # REST API and agent tool interface contracts
├── 003-realtime-status-updates/
│   ├── spec.md          # WebSocket updates, push notifications
│   ├── plan.md          # Implementation plan
│   ├── tasks.md         # Implementation tasks
│   ├── contracts/       # REST Events API and WebSocket API contracts
│   └── checklists/      # Requirements checklist
└── 004-email-approval-escalation/
    ├── spec.md          # Email-based approval workflow
    ├── plan.md          # Implementation plan
    ├── tasks.md         # Implementation tasks
    ├── contracts/       # Email API and email templates contracts
    └── checklists/      # Requirements checklist
├── 005-servicenow-integration/
│   ├── spec.md          # ServiceNow service catalog integration
│   └── contracts/       # Service catalog REST API contract
└── architecture/
    └── ARCHITECTURE.md  # System diagrams, ER, ADRs, deployment topology
```

**Templates:** `.specify/templates/`

| Template | Purpose |
|----------|---------|
| `spec-template.md` | Feature specification with user stories and acceptance scenarios |
| `plan-template.md` | Implementation plan with technical context and constitution check |
| `tasks-template.md` | Phase-based task list organized by user story |
| `checklist-template.md` | Requirements verification checklist |
| `constitution-template.md` | Project principles template |

### OpenSpec

[OpenSpec](https://github.com/Fission-AI/OpenSpec) provides artifact-based change management with structured proposal, design, capability specs, and task tracking.

**Configuration:** `openspec/config.yaml`

Defines project context (tech stack, integrations, architecture patterns, conventions, success metrics) and per-artifact rules for proposals, design, tasks, and tests.

**Workflow commands:**

| Command | Action | Output |
|---------|--------|--------|
| `/opsx-new` | Create a new change with metadata | `.openspec.yaml` + `proposal.md` |
| `/opsx-continue` | Create the next artifact in sequence | `design.md`, `specs/`, or `tasks.md` |
| `/opsx-ff` | Fast-forward through all artifacts | All artifacts at once |
| `/opsx-apply` | Implement tasks from the change | Code changes |
| `/opsx-verify` | Validate implementation matches artifacts | Verification report |
| `/opsx-archive` | Archive a completed change | Moved to archive |

**Change artifacts:** `openspec/changes/launchpad-ai-agent-onboarding/`

```
openspec/changes/launchpad-ai-agent-onboarding/
├── .openspec.yaml       # Change metadata (schema: spec-driven)
├── proposal.md          # Why & what — 12 new capabilities, 3 modified
├── design.md            # 7 architecture decisions with rationale and trade-offs
├── tasks.md             # 100+ trackable implementation tasks tagged by component
└── specs/               # 12 capability specs with WHEN/THEN scenarios
    ├── access-provisioning/spec.md
    ├── approval-workflow/spec.md
    ├── audit-trail/spec.md
    ├── dry-run-mode/spec.md
    ├── it-admin-console/spec.md
    ├── manager-dashboard/spec.md
    ├── new-hire-portal/spec.md
    ├── notification-service/spec.md
    ├── onboarding-checklist/spec.md
    ├── onboarding-session/spec.md
    ├── policy-engine/spec.md
    └── saga-compensation/spec.md
```

**Per-artifact rules** (from `openspec/config.yaml`):

| Artifact | Key Rules |
|----------|-----------|
| **Proposal** | Single well-defined change; include integration impact (IAM, GitHub, Nexus, Teams); consider saga compensation; reference `launchpad-ai-agent-spec.md` |
| **Design** | Include state machine transitions; define idempotency strategy; specify rollback/compensation; include SQL DDL; define OTel tracing spans |
| **Tasks** | Max 4-hour chunks; tag by component `[agent]`, `[api]`, `[ui]`, `[db]`, `[integration]`, `[test]`, `[docs]`; include test requirements; specify affected agents |
| **Tests** | pytest >80% coverage; WireMock/Mockoon for API mocks; Playwright for UI; Pact for contracts; chaos scenarios for saga validation; k6/Locust for load |

### Constitution

Both Speckit and OpenSpec enforce a shared **10-principle constitution** defined in `.specify/memory/constitution.md` (v1.1.0). Every implementation plan includes a constitution compliance check.

| # | Principle | Summary |
|---|-----------|---------|
| I | **Saga-First Resilience** | Every provisioning action has compensation; circuit breakers per system; max 3 retries with exponential backoff |
| II | **Idempotency by Design** | Keys: `{session_id}:{task_type}:{target_resource}`; session-level deduplication; check before mutate |
| III | **Test-First Quality** | >80% overall coverage, >90% new modules; unit/integration/e2e/contract/load tests |
| IV | **100% Audit Trail** | Immutable log with correlation IDs; SOX/GDPR compliance |
| V | **Observability-Driven** | Structured JSON logging; OpenTelemetry tracing; Grafana dashboards; PagerDuty/Opsgenie alerting |
| VI | **State Machine Integrity** | 10 explicit states; validated transitions; audit on every transition |
| VII | **Least-Privilege Security** | OAuth 2.0; mTLS; RBAC everywhere; multi-level approval; no secrets in logs |
| VIII | **Code Quality Standards** | ruff zero warnings; mypy --strict zero errors; cyclomatic complexity <15; functions <50 lines |
| IX | **UX Consistency** | Uniform REST envelope; actionable errors; WCAG 2.1 AA; localization-ready |
| X | **Performance Requirements** | p50 <200ms, p95 <500ms, p99 <1s; 50 concurrent sessions; <512MB memory |

### How They Work Together

The two frameworks serve complementary roles in the development lifecycle:

```mermaid
graph TD
    IDEA((Feature Idea))

    IDEA --> SPECKIT
    IDEA --> OPENSPEC
    SPECKIT --> SHARED
    OPENSPEC --> SHARED

    subgraph SPECKIT["Speckit — Feature-level specification & planning"]
        SK1["/speckit.new → Feature branch + spec.md"]
        SK2["/speckit.plan → plan.md (constitution check)"]
        SK3["/speckit.tasks → tasks.md (by user story)"]
        SK4["/speckit.apply → Implementation"]
        SK1 --> SK2 --> SK3 --> SK4
    end

    subgraph OPENSPEC["OpenSpec — Change-level management & artifacts"]
        OS1["/opsx-new → Change proposal"]
        OS2["/opsx-continue → Design decisions"]
        OS3["/opsx-continue → Capability specs WHEN/THEN"]
        OS4["/opsx-continue → Implementation tasks"]
        OS5["/opsx-apply → Implementation"]
        OS6["/opsx-verify → Validation"]
        OS7["/opsx-archive → Archive completed change"]
        OS1 --> OS2 --> OS3 --> OS4 --> OS5 --> OS6 --> OS7
    end

    subgraph SHARED["Shared"]
        CONST["Constitution (10 principles)<br/>enforced by both"]
        FLOW["Code → Tests → Review → Merge"]
        CONST --> FLOW
    end
```

| Concern | Speckit | OpenSpec |
|---------|---------|---------|
| **Scope** | Feature-level (user stories, acceptance criteria) | Change-level (capabilities, architecture decisions) |
| **Artifacts** | `spec.md` → `plan.md` → `tasks.md` | `proposal.md` → `design.md` → `specs/` → `tasks.md` |
| **Branch strategy** | Sequential numbering (`002-*`, `003-*`, `004-*`) | Named changes (`launchpad-ai-agent-onboarding`) |
| **Task organization** | By user story and phase | By component tag (`[agent]`, `[api]`, `[ui]`, etc.) |
| **Spec format** | User stories with acceptance scenarios | Capability specs with WHEN/THEN scenarios |
| **Constitution** | Checked in `plan.md` | Enforced via `config.yaml` rules |
