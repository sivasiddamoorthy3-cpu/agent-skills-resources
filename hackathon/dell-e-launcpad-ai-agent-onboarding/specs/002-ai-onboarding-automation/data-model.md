# Data Model: AI-Powered Employee Onboarding Automation

**Feature Branch**: `002-ai-onboarding-automation`
**Date**: 2026-03-26
**Status**: Complete

## Overview

The data model consists of 6 core tables in PostgreSQL 16. All tables already exist in the codebase via `src/db/migrations/001_initial_schema.sql`. This document formalizes the entity definitions, relationships, validation rules, and state transitions as defined by the feature spec and constitution.

---

## Entity Relationship Diagram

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
        BOOLEAN approval_required
        INTEGER duration_days
        BOOLEAN is_active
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
        BOOLEAN dry_run
        UUID correlation_id
        TIMESTAMP started_at
        TIMESTAMP completed_at
        VARCHAR created_by
        BOOLEAN archived
    }
    provisioning_tasks {
        UUID id PK
        UUID session_id FK
        VARCHAR task_type
        VARCHAR target_system
        VARCHAR target_resource
        VARCHAR status
        BOOLEAN is_critical
        VARCHAR idempotency_key UK
        INTEGER retry_count
        INTEGER max_retries
        TEXT error_message
        JSONB result
        JSONB compensation_action
        TIMESTAMP started_at
        TIMESTAMP completed_at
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
        INTEGER escalation_level
        VARCHAR status
        TIMESTAMP decided_at
        TEXT decision_note
        TIMESTAMP expires_at
        TIMESTAMP created_at
    }
    onboarding_checklist {
        SERIAL id PK
        UUID session_id FK
        VARCHAR item_name
        VARCHAR category
        BOOLEAN is_required
        BOOLEAN is_auto_verifiable
        VARCHAR status
        VARCHAR verified_by
        TIMESTAMP verified_at
        TEXT notes
        TIMESTAMP created_at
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
        INTEGER rollback_ref FK "self-referencing"
        UUID correlation_id
        TIMESTAMP created_at
    }
    entitlement_matrix }o--o{ onboarding_sessions : "policy lookup by role/BU/team"
    onboarding_sessions ||--o{ provisioning_tasks : "has many"
    onboarding_sessions ||--o{ approval_requests : "has many"
    onboarding_sessions ||--o{ onboarding_checklist : "has many"
    onboarding_sessions ||--o{ audit_log : "has many"
```

---

## Entity Definitions

### 1. Entitlement Matrix

**Table**: `entitlement_matrix`
**Purpose**: The organization's access policy. Maps role/BU/team to specific resource grants. Single source of truth for what access a new hire should receive (FR-003, FR-019).

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `id` | SERIAL | PRIMARY KEY | Auto-incrementing identifier |
| `role` | VARCHAR(50) | NOT NULL | Job role (e.g., "backend-engineer", "data-engineer") |
| `business_unit` | VARCHAR(50) | NOT NULL | Business unit (e.g., "Cloud", "Analytics") |
| `team` | VARCHAR(50) | NULLABLE | Team within BU (e.g., "Platform", "DataOps") |
| `resource_type` | VARCHAR(30) | NOT NULL | One of: `iam_group`, `github_repo`, `nexus_vm`, `teams_channel` |
| `resource_id` | VARCHAR(100) | NOT NULL | System-specific identifier (group name, repo slug, VM image, channel ID) |
| `access_level` | VARCHAR(20) | NOT NULL | One of: `read`, `write`, `admin`, `member` |
| `approval_required` | BOOLEAN | DEFAULT FALSE | Whether this grant needs human approval (FR-005) |
| `duration_days` | INTEGER | NULLABLE | NULL = permanent; otherwise auto-expires after N days (FR-020) |
| `is_active` | BOOLEAN | DEFAULT TRUE | Soft-delete flag; inactive rows are excluded from lookups |
| `created_at` | TIMESTAMP | DEFAULT NOW() | Row creation time |
| `updated_at` | TIMESTAMP | DEFAULT NOW() | Last modification time |

**Validation Rules**:
- `resource_type` MUST be one of the 4 allowed values
- `access_level` MUST be one of the 4 allowed values
- `role` + `business_unit` + `team` + `resource_type` + `resource_id` should be functionally unique (no conflicting entries per edge case spec)
- If conflicting entries exist, the system applies the most restrictive match (least privilege) and notifies IT operations

**Pydantic Model**: `src/db/models.py::EntitlementMatrix`

---

### 2. Onboarding Session

**Table**: `onboarding_sessions`
**Purpose**: Represents a single onboarding process for one employee (FR-001, FR-002). One active session per employee; managers can force-create (archiving previous).

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `id` | UUID | PRIMARY KEY, DEFAULT uuid_generate_v4() | Session identifier |
| `employee_id` | VARCHAR(50) | NOT NULL | New hire's employee identifier |
| `email` | VARCHAR(255) | NOT NULL | New hire's email address |
| `role` | VARCHAR(50) | NOT NULL | New hire's job role |
| `business_unit` | VARCHAR(50) | NOT NULL | New hire's business unit |
| `team` | VARCHAR(50) | NULLABLE | New hire's team |
| `status` | VARCHAR(30) | DEFAULT 'INITIATED' | Current state machine state (see State Transitions below) |
| `dry_run` | BOOLEAN | DEFAULT FALSE | Whether this is a simulation (FR-016) |
| `correlation_id` | UUID | NOT NULL, DEFAULT uuid_generate_v4() | Distributed tracing correlation ID |
| `started_at` | TIMESTAMP | DEFAULT NOW() | Session start time |
| `completed_at` | TIMESTAMP | NULLABLE | When session reached a terminal state |
| `created_by` | VARCHAR(100) | NULLABLE | Manager who triggered the session |
| `archived` | BOOLEAN | DEFAULT FALSE | Whether session has been archived |

**Validation Rules**:
- `employee_id` + `archived = FALSE` MUST be unique (FR-021: no duplicate active sessions)
- `status` MUST be one of the 13 valid states
- `completed_at` MUST be NULL when `status` is not in terminal states
- Session resume: if active session exists for `employee_id`, resume it (FR-021)

**Pydantic Model**: `src/db/models.py::OnboardingSession`

---

### 3. Provisioning Task

**Table**: `provisioning_tasks`
**Purpose**: Individual access grants to be executed as part of a session (FR-004, FR-010, FR-011, FR-012).

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `id` | UUID | PRIMARY KEY, DEFAULT uuid_generate_v4() | Task identifier |
| `session_id` | UUID | FOREIGN KEY → onboarding_sessions(id) | Parent session |
| `task_type` | VARCHAR(50) | NOT NULL | One of: `iam_group`, `github_repo`, `nexus_vm`, `teams_channel`, `ssh_key` |
| `target_system` | VARCHAR(50) | NOT NULL | One of: `iam`, `github`, `nexus`, `teams` |
| `target_resource` | VARCHAR(200) | NOT NULL | System-specific resource identifier |
| `status` | VARCHAR(20) | DEFAULT 'pending' | One of: `pending`, `in_progress`, `completed`, `failed`, `rolled_back`, `simulated` |
| `is_critical` | BOOLEAN | DEFAULT TRUE | If FALSE, failure doesn't trigger full rollback (US-4, scenario 4) |
| `idempotency_key` | VARCHAR(200) | NOT NULL, UNIQUE | Format: `{session_id}:{task_type}:{target_resource}` (FR-010) |
| `retry_count` | INTEGER | DEFAULT 0 | Current retry attempt number |
| `max_retries` | INTEGER | DEFAULT 3 | Maximum retries before failure (FR-012) |
| `error_message` | TEXT | NULLABLE | Last error message on failure |
| `result` | JSONB | NULLABLE | Provisioning result (e.g., `{"vm_id": "...", "ip": "..."}`) |
| `compensation_action` | JSONB | NULLABLE | Stored rollback instructions (FR-011) |
| `started_at` | TIMESTAMP | NULLABLE | When task execution began |
| `completed_at` | TIMESTAMP | NULLABLE | When task execution completed |
| `created_at` | TIMESTAMP | DEFAULT NOW() | Row creation time |

**Validation Rules**:
- `idempotency_key` MUST be unique (UNIQUE constraint enforced at DB level)
- `compensation_action` MUST be populated before `status` transitions to `in_progress`
- `retry_count` MUST NOT exceed `max_retries`
- `status` transitions: `pending` → `in_progress` → `completed`|`failed`; `failed` → `in_progress` (retry); `completed` → `rolled_back` (compensation)

**Pydantic Model**: `src/db/models.py::ProvisioningTask`

---

### 4. Approval Request

**Table**: `approval_requests`
**Purpose**: Human-in-the-loop approval for privileged access grants (FR-005, FR-006).

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `id` | UUID | PRIMARY KEY, DEFAULT uuid_generate_v4() | Request identifier |
| `session_id` | UUID | FOREIGN KEY → onboarding_sessions(id) | Parent session |
| `resource_type` | VARCHAR(30) | NOT NULL | Same values as entitlement_matrix |
| `resource_id` | VARCHAR(100) | NOT NULL | Resource being requested |
| `access_level` | VARCHAR(20) | NOT NULL | Requested access level |
| `justification` | TEXT | NULLABLE | Entitlement matrix justification |
| `approver_email` | VARCHAR(255) | NOT NULL | Current designated approver |
| `escalation_level` | INTEGER | DEFAULT 1 | 1=direct manager, 2=skip-level+IT, 3=auto-approve (FR-006) |
| `status` | VARCHAR(20) | DEFAULT 'pending' | One of: `pending`, `approved`, `rejected`, `escalated`, `expired` |
| `decided_at` | TIMESTAMP | NULLABLE | When decision was made |
| `decision_note` | TEXT | NULLABLE | Approver's comment (required on reject) |
| `expires_at` | TIMESTAMP | NOT NULL | SLA expiration (4 hours from creation/escalation) |
| `created_at` | TIMESTAMP | DEFAULT NOW() | Row creation time |

**Validation Rules**:
- `expires_at` MUST be 4 hours after `created_at` (or last escalation)
- `escalation_level` MUST be 1, 2, or 3
- `status` transitions: `pending` → `approved`|`rejected`|`escalated`|`expired`
- On escalation: `approver_email` updates to next-level approver, `expires_at` resets
- Level 3: auto-approve standard grants, alert security team

**Pydantic Model**: `src/db/models.py::ApprovalRequest`

---

### 5. Audit Log

**Table**: `audit_log`
**Purpose**: Immutable, append-only record of every state-changing action (FR-014, Constitution IV).

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `id` | SERIAL | PRIMARY KEY | Auto-incrementing identifier |
| `session_id` | UUID | FOREIGN KEY → onboarding_sessions(id) | Associated session |
| `action` | VARCHAR(100) | NOT NULL | Action performed (e.g., `provision_iam_group`, `approve_access`, `rollback_github`) |
| `actor` | VARCHAR(100) | NOT NULL | Who performed it (agent name, manager email, "system") |
| `actor_type` | VARCHAR(20) | NOT NULL | One of: `agent`, `manager`, `system` |
| `target_resource` | VARCHAR(200) | NOT NULL | Resource affected |
| `target_system` | VARCHAR(50) | NOT NULL | One of: `iam`, `github`, `nexus`, `teams`, `internal` |
| `status` | VARCHAR(20) | NOT NULL | One of: `success`, `failed`, `rolled_back`, `simulated` |
| `details` | JSONB | NULLABLE | Additional context (error messages, metadata) |
| `rollback_ref` | INTEGER | FOREIGN KEY → audit_log(id), NULLABLE | References the original action being rolled back |
| `correlation_id` | UUID | NOT NULL | Links related operations across systems |
| `created_at` | TIMESTAMP | DEFAULT NOW() | Immutable creation timestamp |

**Validation Rules**:
- Records are IMMUTABLE once written (no UPDATE, no DELETE — Constitution IV)
- `rollback_ref` MUST reference a valid `audit_log.id` when set
- Every state transition, provisioning action, approval decision, and rollback MUST have a corresponding entry
- `correlation_id` MUST match the parent session's `correlation_id`

**Pydantic Model**: `src/db/models.py::AuditLogEntry`

---

### 6. Onboarding Checklist

**Table**: `onboarding_checklist`
**Purpose**: Personalized onboarding tasks per new hire (FR-015).

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `id` | SERIAL | PRIMARY KEY | Auto-incrementing identifier |
| `session_id` | UUID | FOREIGN KEY → onboarding_sessions(id) | Parent session |
| `item_name` | VARCHAR(200) | NOT NULL | Checklist item description |
| `category` | VARCHAR(50) | NOT NULL | One of: `access`, `environment`, `collaboration`, `training`, `custom` |
| `is_required` | BOOLEAN | DEFAULT TRUE | Whether completion is mandatory for session completion |
| `is_auto_verifiable` | BOOLEAN | DEFAULT FALSE | Whether system can auto-verify (SSH test, first commit) |
| `status` | VARCHAR(20) | DEFAULT 'pending' | One of: `pending`, `in_progress`, `completed`, `skipped` |
| `verified_by` | VARCHAR(100) | NULLABLE | `agent` for auto-verified, email for manual sign-off |
| `verified_at` | TIMESTAMP | NULLABLE | When verification occurred |
| `notes` | TEXT | NULLABLE | Additional context or instructions |
| `created_at` | TIMESTAMP | DEFAULT NOW() | Row creation time |

**Validation Rules**:
- `category` MUST be one of the 5 allowed values
- `status` transitions: `pending` → `in_progress` → `completed`|`skipped`
- `verified_by` MUST be set when `status` = `completed`
- All required items (`is_required = TRUE`) must be `completed` before session can transition to `COMPLETED`

**Pydantic Model**: `src/db/models.py::ChecklistItem`

---

## State Transitions

### Session State Machine

```mermaid
stateDiagram-v2
    [*] --> INITIATED
    INITIATED --> PROFILING
    INITIATED --> FAILED

    PROFILING --> POLICY_LOOKUP
    PROFILING --> FAILED

    POLICY_LOOKUP --> DRY_RUN_REVIEW
    POLICY_LOOKUP --> APPROVAL_PENDING
    POLICY_LOOKUP --> PROVISIONING : no approvals needed
    POLICY_LOOKUP --> FAILED

    DRY_RUN_REVIEW --> COMPLETED : dry-run only
    DRY_RUN_REVIEW --> APPROVAL_PENDING
    DRY_RUN_REVIEW --> PROVISIONING
    DRY_RUN_REVIEW --> FAILED

    APPROVAL_PENDING --> PROVISIONING
    APPROVAL_PENDING --> ESCALATED
    APPROVAL_PENDING --> FAILED

    ESCALATED --> PROVISIONING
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
```

**13 States**: INITIATED, PROFILING, POLICY_LOOKUP, DRY_RUN_REVIEW, APPROVAL_PENDING, ESCALATED, PROVISIONING, VERIFICATION, COMPLETED, FAILED, PARTIALLY_COMPLETED, RETRY, ARCHIVED

**Terminal States**: COMPLETED, PARTIALLY_COMPLETED, ARCHIVED (FAILED allows RETRY or ARCHIVED)

### Provisioning Task States

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> in_progress
    in_progress --> completed
    in_progress --> failed
    failed --> in_progress : retry
    completed --> rolled_back : compensation on failure
    failed --> rolled_back : compensation on failure
```

### Approval Request States

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> approved
    pending --> rejected
    pending --> escalated : SLA timeout
    escalated --> pending : new level
    pending --> expired : final level auto-approve standard + alert
```

### Checklist Item States

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> in_progress
    in_progress --> completed
    in_progress --> skipped
```

---

## Indexes (from `002_indexes.sql`)

| Table | Index | Columns | Purpose |
|-------|-------|---------|---------|
| `entitlement_matrix` | `idx_entitlement_lookup` | `role, business_unit, team` | Policy lookup by hire profile |
| `entitlement_matrix` | `idx_entitlement_active` | `is_active` | Filter active-only entries |
| `onboarding_sessions` | `idx_session_employee` | `employee_id` | Duplicate detection (FR-021) |
| `onboarding_sessions` | `idx_session_status` | `status` | Status-based queries |
| `provisioning_tasks` | `idx_task_session` | `session_id` | Session task lookup |
| `provisioning_tasks` | `idx_task_idempotency` | `idempotency_key` (UNIQUE) | Idempotency enforcement |
| `approval_requests` | `idx_approval_session` | `session_id` | Session approval lookup |
| `approval_requests` | `idx_approval_approver` | `approver_email, status` | Approver pending list |
| `audit_log` | `idx_audit_session` | `session_id` | Session audit trail |
| `audit_log` | `idx_audit_correlation` | `correlation_id` | Distributed trace lookup |
| `onboarding_checklist` | `idx_checklist_session` | `session_id` | Session checklist lookup |

---

## Seed Data (from `003_seed_data.sql`)

Standard entitlement matrix entries for common role/BU/team combinations including:
- Backend Engineer / Cloud / Platform → iam_group, github_repo, nexus_vm, teams_channel
- Data Engineer / Analytics / DataOps → iam_group, github_repo, nexus_vm, teams_channel
- DevOps Engineer / Infrastructure / SRE → iam_group, github_repo, nexus_vm, teams_channel (with admin-level entries requiring approval)
