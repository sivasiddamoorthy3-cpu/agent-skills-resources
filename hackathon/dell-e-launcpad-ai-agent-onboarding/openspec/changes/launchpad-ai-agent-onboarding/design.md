## Context

New hires at Dell currently wait 2-5 days for manual provisioning of IAM accounts, GitHub access, and development VMs across disconnected systems. IT handles this via tickets, leading to inconsistent access, compliance gaps, and delayed productivity. LaunchPad AI Agent for Onboarding replaces this with a multi-agent AI system that automates provisioning end-to-end with policy enforcement, approval gates, and full audit trails.

This is a greenfield implementation. No existing system is being replaced — it augments the current manual process and will eventually replace it. The system must integrate with Dell's internal Nexus Infrastructure Management for VM provisioning, existing IAM, GitHub, and Microsoft Teams.

**Stakeholders**: New hires, hiring managers, IT Ops, Security/Compliance, HR.

## Goals / Non-Goals

**Goals:**
- Automate 90% of onboarding provisioning steps (IAM, GitHub, Nexus VM, Teams)
- Enforce least-privilege access via policy matrix with approval gates for privileged grants
- Provide full audit trail for SOX/GDPR compliance with rollback capability
- Reduce time-to-first-commit from days to < 4 hours
- Support dry-run mode for policy testing and manager preview
- Handle partial failures gracefully via saga compensation pattern

**Non-Goals:**
- Replacing the IAM, GitHub, or Nexus systems themselves
- HR system integration in Phase 1 (planned Phase 3)
- Mobile app in Phase 1 (planned Phase 2)
- Multi-language UI in Phase 1 (planned Phase 2)
- Automated offboarding / access revocation on departure (separate initiative)

## Decisions

### Decision 1: CrewAI with 4 specialized agents over a single monolithic agent

**Chosen**: 4-agent architecture — Orchestrator, Access Provisioning, Compliance, Notification.

**Rationale**: Separation of concerns makes each agent independently testable and replaceable. The Compliance Agent acts as a mandatory reviewer before every provisioning action, enforcing least-privilege without coupling it to the provisioning logic. Sequential pipeline with handoffs gives clear audit points.

**Alternative considered**: Single LangChain agent with tool calls — rejected because it conflates compliance checking with provisioning, making it harder to enforce policy gates and audit individual decisions.

### Decision 2: Saga pattern for distributed provisioning over two-phase commit

**Chosen**: Choreography-based saga with compensation actions stored per task in `provisioning_tasks.compensation_action` (JSONB).

**Rationale**: Two-phase commit requires all external systems (IAM, GitHub, Nexus, Teams) to support distributed transactions — they don't. Saga allows each step to commit independently with a defined rollback. Reverse-order compensation on failure ensures clean state.

**Alternative considered**: Optimistic locking with manual cleanup — rejected due to complexity and risk of orphaned resources.

### Decision 3: PostgreSQL for entitlement matrix over CSV/YAML files

**Chosen**: PostgreSQL with 6 normalized tables.

**Rationale**: Managers need to update entitlement rules without code deployments. PostgreSQL enables live updates, audit of policy changes, and complex queries (e.g., "all resources requiring approval for role=engineer, BU=cloud"). CSV/YAML requires redeploy on every policy change.

**Alternative considered**: CSV files in blob storage — rejected because no live update, no query capability, no change history.

### Decision 4: Idempotency keys at task level over session-level deduplication only

**Chosen**: `{session_id}:{task_type}:{target_resource}` idempotency key per provisioning task, stored in `provisioning_tasks.idempotency_key` with UNIQUE constraint.

**Rationale**: Network failures or agent restarts can re-trigger individual tasks. Without task-level idempotency, a retry could add a user to the same GitHub team twice or provision a second VM. The UNIQUE constraint in PostgreSQL provides the atomic check-and-insert guarantee.

**Alternative considered**: Session-level deduplication only — rejected because it prevents partial retries (would require re-running the entire session from scratch).

### Decision 5: GPT-4o as primary LLM with temperature 0.2 for provisioning decisions

**Chosen**: GPT-4o (Azure OpenAI) at temperature 0.2 for provisioning reasoning; 0.7 for conversational responses. GPT-3.5-turbo as fallback for non-critical interactions.

**Rationale**: Low temperature (0.2) ensures deterministic, consistent provisioning decisions — the agent must not hallucinate resource names or grant levels. Higher temperature (0.7) for conversation makes the onboarding dialog feel natural. Output validation layer (guardrails) catches any hallucinated resource names before tool execution.

**Alternative considered**: Open-source LLM (Llama 3) — rejected for Phase 1 due to higher infrastructure overhead and lower reliability for structured tool-call outputs.

### Decision 6: React + TypeScript for UI over server-rendered pages

**Chosen**: React with TypeScript for all three dashboards (New Hire Portal, Manager Dashboard, IT Admin Console).

**Rationale**: Real-time status updates (provisioning progress, approval queue) require WebSocket or SSE — React handles this cleanly with state management. TypeScript catches API contract mismatches at compile time.

**Alternative considered**: Django templates — rejected due to poor real-time update support.

## Risks / Trade-offs

- **[Risk] LLM hallucinating resource names** → Mitigation: Output validation layer checks all tool-call parameters against known resources from entitlement matrix before execution. Any unknown resource name is rejected and flagged.
- **[Risk] Nexus Infrastructure Management API undocumented** → Mitigation: Phase 0 spike (1 week) dedicated to API exploration and auth setup. If API is insufficient, fall back to manual VM provisioning with agent-generated instructions.
- **[Risk] Approval SLA breach causing blocked onboarding** → Mitigation: 3-level escalation path (0-4h: manager, 4-8h: skip-level + IT lead, 8h+: auto-approve standard + alert security). New hire notified of delay in real time.
- **[Risk] Saga compensation fails mid-rollback** → Mitigation: Compensation actions are idempotent and retriable. Failed compensations are logged and generate P1 alerts to IT ops for manual intervention. Partial rollback state is persisted in `audit_log`.
- **[Risk] PostgreSQL becomes bottleneck at scale** → Mitigation: Connection pooling (PgBouncer), read replicas for audit log queries, and archiving of completed sessions after 90 days.
- **[Trade-off] Sequential agent pipeline adds latency** → Compliance Agent review adds ~1-2s per provisioning step. Acceptable given the security benefit; can be parallelized in Phase 2 if needed.

## Migration Plan

1. **Phase 0 (Week 0)**: Deploy to dev environment. Run spike against Nexus, IAM, and GitHub sandbox APIs. Validate CrewAI + GPT-4o integration.
2. **Phase 1 MVP (Weeks 1-9)**: Deploy to staging. Run 2-3 pilot onboardings with real new hires (with manual fallback available). Collect metrics.
3. **Cutover**: Feature-flag controlled rollout. IT ops continues to handle tickets as fallback during transition. Disable fallback once 95% automation rate achieved.
4. **Rollback strategy**: Feature flag disables agent trigger. All provisioning reverts to manual ticket process. No data migration needed — PostgreSQL tables remain for audit history.

### Decision 7: Dependency version pinning aligned to environment-installed packages

**Chosen**: Pin all Python dependencies to versions already resolved in the deployment environment rather than specific older versions that conflict.

**Rationale**: `crewai==0.28.8` required `python-dotenv==1.0.0` which conflicted with other packages. The environment already has `crewai>=1.8.1` installed which has a stable, non-conflicting dependency tree. All pinned versions updated to match the resolved environment: `crewai>=1.8.1`, `openai>=1.30.0`, `fastapi>=0.111.0`, `pydantic>=2.7.0`, `asyncpg>=0.29.0`, `python-dotenv>=1.0.0`. The `uuid` package is removed (built-in since Python 3.3). The `crewai-tools` package is removed as it is bundled in `crewai>=1.0`.

**API changes in crewai>=1.0**: The `Agent` constructor `llm` parameter now accepts an LLM object or string like `"openai/gpt-4o"` directly. The `allow_delegation` parameter is still supported. `Crew` and `Task` classes have updated signatures — agents are wired via `Task(agent=...)` and `Crew(agents=[...], tasks=[...])`.

**Alternative considered**: Keeping old pinned versions and resolving conflicts manually — rejected because the environment already has newer compatible versions installed and downgrading would break other system packages.

### Decision 8: asyncpg JSONB serialization via json.dumps

**Chosen**: All JSONB columns (`audit_log.details`, `provisioning_tasks.result`, `provisioning_tasks.compensation_action`) MUST be serialized to JSON strings via `json.dumps()` before passing to asyncpg, and deserialized via `json.loads()` when reading back from the DB.

**Rationale**: asyncpg does not automatically serialize Python dicts to JSONB. Passing a raw dict raises `asyncpg.exceptions.DataError: invalid input for query argument $N: expected str, got dict`. The repository layer is the correct place to handle this serialization so callers can work with native Python dicts throughout the application.

**Alternative considered**: Using `psycopg2` which auto-serializes dicts — rejected because asyncpg is the chosen async driver for performance.

### Decision 9: Multi-OS VM support with OSConfig abstraction

**Chosen**: Support both Ubuntu 24.04/22.04 and OpenSUSE Leap 15.x via `OSConfig` dataclasses that encapsulate all OS-specific package names, paths, commands, and CA cert locations.

**Rationale**: Teams use different OS images depending on their stack. Rather than maintaining separate setup scripts with scattered `if/else` branches, a single `VMSetup` class delegates OS differences to an `OSConfig` instance selected at runtime. OS is auto-detected in two stages: (1) image name hint from `NEXUS_DEFAULT_VM_IMAGE`, (2) SSH probe reading `/etc/os-release`.

**Alternative considered**: Separate setup scripts per OS — rejected due to code duplication and maintenance burden.

### Decision 10: Checkpoint-based resume for VM setup

**Chosen**: Save `setup_checkpoint.json` locally after each setup step. On re-run, detect the checkpoint file and offer to resume. Complement with probe-based detection (e.g., `git --version`, `docker compose version`) for steps that have verification commands.

**Rationale**: VM setup involves 10+ sequential steps over SSH, each taking minutes. Network drops or script interruptions are common. Without resume capability, the user must restart from scratch, wasting 30+ minutes. Probe-based detection handles the case where the checkpoint file is lost.

### Decision 11: Three-strategy Nexus authentication

**Chosen**: Support Bearer token (REST API), Playwright browser automation (headless Okta SSO), and cookie-based auth (headed browser with cookie persistence) as three independent authentication strategies for Nexus.

**Rationale**: Nexus uses Dell Okta SSO with federated corporate identity, which cannot be automated with simple username/password. Bearer token works for programmatic API calls but expires. Browser automation handles the full SSO flow headlessly. Cookie-based auth provides a fallback for environments where headless browser fails (e.g., corporate MFA requiring hardware token).

## Open Questions

- ~~**Nexus API auth mechanism**: Does Nexus Infrastructure Management use OAuth 2.0, API keys, or mTLS?~~ **RESOLVED**: Nexus uses Dell Okta SSO. Three auth strategies implemented: (1) Bearer token extracted from browser session via `nexus_login.py` for REST API calls, (2) Playwright browser automation with Xvfb for full Okta SSO login flow, (3) Cookie-based authentication via `nexus_cookie_auth.py` for session reuse.
- ~~**IAM system identity**: Which IAM system is in use (Okta, Azure AD, internal)?~~ **RESOLVED**: OAuth 2.0 client credentials flow against internal IAM API. Configurable via `IAM_API_URL`, `IAM_CLIENT_ID`, `IAM_CLIENT_SECRET` env vars.
- **Teams approval message format**: Does the one-click approve/reject require an Adaptive Card or a webhook-based approach? To be confirmed with Teams admin.
- **Entitlement matrix ownership**: Who is responsible for maintaining the PostgreSQL entitlement matrix — IT ops, HR, or team managers? Governance model needs sign-off before go-live.
