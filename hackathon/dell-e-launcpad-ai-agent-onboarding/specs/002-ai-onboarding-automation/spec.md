# Feature Specification: AI-Powered Employee Onboarding Automation

**Feature Branch**: `002-ai-onboarding-automation`
**Created**: 2026-03-25
**Status**: Draft
**Input**: User description: "AI-powered employee onboarding automation that reduces new hire setup time from days to hours through intelligent access provisioning, policy enforcement, workflow orchestration, VM provisioning and environment setup"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - End-to-End New Hire Onboarding (Priority: P1)

A hiring manager triggers the onboarding process for a new employee.
The system automatically identifies the new hire's role, team, and
business unit, then provisions all standard access: identity group
memberships, code repository permissions, a development virtual
machine with a fully configured environment, and collaboration
channel memberships. The new hire receives real-time status updates
as each step completes, and the manager receives a summary once
the entire process finishes.

**Why this priority**: This is the core value proposition. Without
this, no other feature matters. It replaces the current 2-5 day
manual provisioning workflow with a sub-4-hour automated pipeline.

**Independent Test**: Can be fully tested by triggering an
onboarding session for a test employee profile and verifying that
all expected access grants are provisioned and confirmed.

**Acceptance Scenarios**:

1. **Given** a new hire with role "Backend Engineer" in team
   "Platform" and business unit "Engineering", **When** the manager
   triggers onboarding, **Then** the system creates a session,
   collects the hire's profile, looks up the entitlement matrix,
   provisions all standard access (identity groups, code repos,
   development VM, collaboration channels), verifies each grant,
   and marks the session complete within 4 hours.

2. **Given** a new hire with no privileged access requirements,
   **When** onboarding completes, **Then** the new hire receives
   credentials and resource links for every provisioned item, a
   personalized onboarding checklist, and a progress dashboard
   showing 100% completion.

3. **Given** a new hire whose role/team/BU combination has no
   matching entitlement matrix entries, **When** onboarding is
   triggered, **Then** the system returns an empty access plan,
   notifies the manager that manual entitlement configuration is
   required, and does not fail the session.

4. **Given** an onboarding session already exists for the same
   employee, **When** the manager triggers onboarding again,
   **Then** the system resumes the existing session instead of
   creating a duplicate.

---

### User Story 2 - Privileged Access Approval Workflow (Priority: P1)

When the entitlement matrix indicates that certain access grants
require approval (e.g., admin-level repository access, production
system credentials), the system pauses provisioning for those items
and routes approval requests to the designated approver. Approvers
receive a one-click approve/reject notification. If the approver
does not respond within the defined time window, the system
automatically escalates through a tiered chain: direct manager,
then skip-level manager plus IT lead, then auto-approval of
standard grants with a security team alert.

**Why this priority**: Privileged access without approval gates is
a compliance violation. This story is tied to P1 because most real
onboardings involve at least one approval-required grant.

**Independent Test**: Can be tested by triggering onboarding for a
profile that includes at least one privileged access entry and
verifying the approval request is created, delivered, and correctly
processed (approved, rejected, or escalated).

**Acceptance Scenarios**:

1. **Given** a new hire whose entitlement matrix includes grants
   marked as approval-required, **When** the system reaches the
   provisioning step, **Then** it pauses privileged grants, creates
   approval requests with a 4-hour expiration, sends one-click
   approve/reject notifications to the designated approver, and
   continues provisioning standard (non-privileged) grants.

2. **Given** a pending approval request, **When** the approver
   clicks "Approve", **Then** the system records the decision with
   the approver identity and timestamp, immediately provisions the
   approved access, and notifies the new hire.

3. **Given** a pending approval request, **When** the approver
   clicks "Reject", **Then** the system records the rejection with
   a reason, marks the session as partially completed for that
   grant, and notifies the new hire of the rejected item.

4. **Given** a pending approval request with no response after 4
   hours, **When** the SLA expires, **Then** the system escalates
   to the skip-level manager and IT lead (Level 2), notifies the
   new hire of the delay, and resets the SLA timer.

5. **Given** a Level 2 escalated approval with no response after an
   additional 4 hours, **When** the Level 2 SLA expires, **Then**
   the system auto-approves standard grants, alerts the security
   team for review, and notifies all parties (Level 3).

---

### User Story 3 - VM Provisioning and Environment Setup (Priority: P1)

The system provisions a development virtual machine for the new
hire through the organization's infrastructure management platform
and then automates the complete development environment setup over
a secure remote connection. The setup installs all required tools
(system packages, security certificates, version control, container
runtime, programming languages, build tools, orchestration CLI, and
messaging CLI tools). The setup supports multiple operating systems
(Ubuntu and OpenSUSE), auto-detects the OS, and resumes
automatically from the last successful step if interrupted.

**Why this priority**: The development VM is the single most
time-consuming onboarding step (often 1-2 days manually). This
capability is already working in the existing codebase and MUST NOT
be broken by any changes.

**Independent Test**: Can be tested by provisioning a VM for a test
profile, running the full environment setup, and verifying all
expected software is installed and accessible.

**Acceptance Scenarios**:

1. **Given** a new hire requiring a development VM, **When** the
   system provisions through the infrastructure platform, **Then**
   the VM is created with the correct OS image, the IP address and
   access credentials are captured, and the new hire receives the
   connection details via direct message within 30 seconds.

2. **Given** a newly provisioned VM, **When** the environment setup
   runs, **Then** all standard development tools are installed
   (version control, container runtime with compose, Python, Java
   with build tool, Go, Node.js, cluster CLI, messaging CLI, and
   organization security certificates), each step is verified, and
   a setup summary with installed versions is delivered.

3. **Given** a setup that is interrupted (network drop, timeout),
   **When** the setup is re-run, **Then** the system detects the
   interruption via checkpoint or probe-based detection, skips
   already-completed steps, and resumes from the first incomplete
   step without re-installing anything.

4. **Given** a VM with Ubuntu 24.04 or OpenSUSE Leap 15.x, **When**
   the setup connects, **Then** it auto-detects the operating
   system from the image name and confirms via a remote system
   probe, then uses the correct OS-specific package names, paths,
   and commands for all installations.

5. **Given** VM provisioning fails after retry exhaustion, **When**
   the failure is confirmed, **Then** the system triggers rollback
   compensation (destroys partially-created VM if applicable),
   notifies IT operations, and marks the task as failed.

---

### User Story 4 - Failure Recovery and Automatic Rollback (Priority: P2)

When any provisioning step fails after exhausting retries, the
system automatically rolls back all previously completed steps in
reverse order. Each rollback action undoes the corresponding
provisioning step (e.g., remove identity group membership, revoke
repository access, destroy the VM). Rollback actions are safe to
run multiple times without side effects. If a rollback action
itself fails, the system alerts IT operations for manual
intervention.

**Why this priority**: Without rollback, a partial failure leaves
the new hire in an inconsistent state with some access granted and
some missing, creating both a security risk and an operational
burden.

**Independent Test**: Can be tested by simulating a failure at each
provisioning step and verifying that all previous steps are
correctly reversed.

**Acceptance Scenarios**:

1. **Given** identity groups, repository access, and VM have been
   provisioned, **When** the collaboration channel step fails after
   3 retries, **Then** the system rolls back in reverse order
   (destroy VM, revoke repository access, remove identity groups),
   logs each rollback action, and marks the session as failed.

2. **Given** a provisioning step fails, **When** the retry policy
   triggers, **Then** the system retries up to 3 times with
   increasing wait intervals (1 second, 4 seconds, 16 seconds)
   before declaring failure.

3. **Given** a rollback action for repository access fails, **When**
   the compensation retry is exhausted, **Then** the system sends
   a priority alert to IT operations with the session details,
   error information, and audit log link.

4. **Given** a non-critical step fails (e.g., document link
   delivery) while critical steps succeed, **When** the system
   evaluates the failure, **Then** it marks the session as
   partially completed (not failed), notifies the new hire of
   what succeeded and what requires follow-up, and auto-generates
   a support ticket for the failed item.

---

### User Story 5 - Dry-Run Mode for Policy Testing (Priority: P2)

A manager or IT administrator runs a simulated onboarding session
to preview all proposed access grants without making any real
changes. The simulation generates a grant preview report showing
every proposed access with its justification, a compliance
pre-check flagging any policy violations, and a before/after diff
showing what would change in each integrated system.

**Why this priority**: Dry-run mode is essential for testing new
entitlement policies, previewing onboarding outcomes before
execution, and demonstrating the system for audit purposes.

**Independent Test**: Can be tested by creating a dry-run session,
verifying no real external changes occur, and validating the
generated reports are accurate.

**Acceptance Scenarios**:

1. **Given** a manager creates an onboarding session with dry-run
   enabled, **When** the workflow executes, **Then** no real
   provisioning calls are made to any external system, all tasks
   are marked as simulated, and a grant preview report is generated
   listing every proposed access with its entitlement matrix
   justification.

2. **Given** a dry-run session where the proposed grants violate
   policy (e.g., access level exceeds what the matrix allows),
   **When** the compliance pre-check runs, **Then** violations are
   clearly flagged with severity (blocking or warning) and the
   specific rule that was violated.

3. **Given** a completed dry-run, **When** the manager reviews the
   results, **Then** a structured diff report shows per-system
   changes (identity groups, repositories, VMs, channels) in a
   before/after format.

---

### User Story 6 - Onboarding Checklist and Progress Tracking (Priority: P2)

The system generates a personalized onboarding checklist for each
new hire based on their role, team, and business unit. Standard
items (identity access verified, repository clone tested, VM remote
access confirmed, collaboration channels joined, runbooks reviewed)
are auto-generated. Managers can add custom items. Items that the
system can verify automatically (e.g., successful remote
connection, first code commit detected) are checked off by the
system. Items requiring human confirmation are signed off by the
manager or assigned buddy.

**Why this priority**: The checklist provides visibility into
onboarding progress for all stakeholders and ensures nothing is
missed, but it depends on the core provisioning (P1) being in
place first.

**Independent Test**: Can be tested by completing an onboarding
session and verifying the checklist is generated with correct items,
auto-verified items are checked off, and progress percentage is
accurate.

**Acceptance Scenarios**:

1. **Given** a new hire with role "Backend Engineer" in team
   "Platform", **When** onboarding begins, **Then** the system
   generates a checklist with items appropriate for that role/team
   combination, including both standard items and role-specific
   items from the entitlement matrix.

2. **Given** a checklist with auto-verifiable items, **When** the
   system detects a successful remote connection to the VM, **Then**
   it automatically marks the "VM remote access confirmed" item as
   completed with the verification timestamp.

3. **Given** a checklist with manual items, **When** the manager
   signs off on "Attended team standup", **Then** the item is
   marked complete with the manager's identity and timestamp.

4. **Given** a checklist with incomplete required items, **When** 48
   hours pass without completion, **Then** the manager is notified
   of outstanding items.

5. **Given** a session with all required checklist items completed,
   **When** the system evaluates session status, **Then** the
   session transitions to completed.

---

### User Story 7 - Compliance Audit Trail (Priority: P2)

Every action the system takes is recorded in an immutable audit log
with a unique tracking identifier that links all related operations
together. The audit log captures who performed the action (system
agent or human), what was done, which resource was affected, whether
it succeeded or failed, and when it happened. IT administrators and
compliance officers can search, filter, and export the audit log
for regulatory review.

**Why this priority**: Regulatory compliance (SOX, GDPR) requires
a complete record of all access provisioning decisions. This is
mandatory for production deployment but can be incrementally built
alongside core provisioning.

**Independent Test**: Can be tested by running an onboarding
session and verifying every state change, provisioning action,
approval decision, and rollback is recorded in the audit log with
correct metadata.

**Acceptance Scenarios**:

1. **Given** any provisioning action (grant, revoke, rollback),
   **When** the action completes, **Then** the audit log contains
   an entry with the session identifier, actor identity, action
   type, target resource, target system, status, tracking
   identifier, and ISO 8601 timestamp.

2. **Given** an IT admin searching the audit log, **When** they
   filter by session identifier, **Then** all actions for that
   session are returned in chronological order with full tracking
   chain.

3. **Given** a compliance officer requesting an export, **When**
   they export audit logs for a date range, **Then** the export is
   delivered in structured format (JSON or CSV) suitable for
   regulatory review.

4. **Given** a rollback action, **When** it completes, **Then** the
   audit entry references the original provisioning action it
   reversed.

---

### User Story 8 - IT Admin Emergency Controls (Priority: P3)

IT administrators can monitor system health, manage the entitlement
matrix, and trigger emergency rollbacks for any completed or failed
onboarding session. The admin console provides a preview of all
actions a rollback would take before execution, requires explicit
confirmation, and shows real-time progress during the rollback.

**Why this priority**: Emergency controls are a safety net. They
are critical for production readiness but are used infrequently and
depend on core provisioning and audit trail being in place.

**Independent Test**: Can be tested by completing an onboarding
session, then triggering an emergency rollback from the admin
console and verifying all grants are revoked.

**Acceptance Scenarios**:

1. **Given** a completed onboarding session, **When** an IT admin
   selects "Emergency Rollback", **Then** the system displays a
   preview of every grant that will be revoked and requires
   explicit confirmation before proceeding.

2. **Given** an admin confirms the rollback, **When** the rollback
   executes, **Then** all provisioned access is revoked in reverse
   order, each action is logged in the audit trail, and the admin
   sees real-time progress.

3. **Given** an IT admin managing the entitlement matrix, **When**
   they add, edit, or deactivate a row, **Then** the change is
   recorded in the audit log and takes effect for all future
   onboarding sessions.

4. **Given** a failed onboarding session, **When** an IT admin
   triggers a retry, **Then** the session re-enters the workflow
   from the appropriate step, skipping already-completed tasks
   via deduplication, and completes normally if the retry succeeds.

---

### Edge Cases

- What happens when the same employee is onboarded twice
  simultaneously by different managers? The system MUST detect the
  duplicate and resume the existing session, or require an explicit
  force-create that archives the previous session.

- What happens when the external identity system is completely
  unavailable? The protective circuit breaker opens after 5
  consecutive failures, blocking further attempts. The system
  marks the session as failed and triggers rollback of any
  completed steps.

- What happens when the entitlement matrix has conflicting entries
  for the same role/team/BU? The system MUST log a warning,
  apply the most restrictive match (least privilege), and notify
  IT operations of the conflict.

- What happens when a privileged grant has no defined approver?
  The system MUST escalate directly to the IT lead and log a
  configuration warning.

- What happens when the VM image name does not match any known
  operating system? The system MUST fall back to generating manual
  setup instructions delivered to the new hire and IT operations.

- What happens when notifications fail to deliver? Notification
  failures MUST NOT abort the provisioning pipeline. The failure
  is logged and provisioning continues.

- What happens when a manager force-creates a new session for a
  role change? The previous session MUST be archived, and the new
  session starts fresh with the updated role/team/BU profile.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST create an onboarding session when
  triggered by a manager, capturing the new hire's employee
  identifier, email, role, team, and business unit.

- **FR-002**: System MUST follow a defined session lifecycle with
  explicit states (initiated, profiling, policy lookup, approval
  pending, provisioning, verification, completed, failed, partially
  completed) and only allow valid transitions between states.

- **FR-003**: System MUST look up the entitlement matrix by role,
  team, and business unit to generate an access plan listing all
  grants the new hire should receive.

- **FR-004**: System MUST provision identity group memberships,
  code repository access, development VMs, and collaboration
  channel memberships as defined in the access plan.

- **FR-005**: System MUST route any grant marked as
  approval-required to the designated approver and block
  provisioning of that grant until approval is received.

- **FR-006**: System MUST escalate unanswered approval requests
  through a 3-level chain: direct manager (0-4 hours), skip-level
  manager plus IT lead (4-8 hours), auto-approve standard grants
  plus security alert (8+ hours).

- **FR-007**: System MUST provision development VMs through the
  organization's infrastructure management platform, supporting
  both Ubuntu (24.04/22.04) and OpenSUSE (Leap 15.x) images, with
  automatic OS detection.

- **FR-008**: System MUST automate full development environment
  setup on provisioned VMs, installing: system packages, security
  certificates, version control, container runtime, Python, Java
  with build tools, Go, Node.js, cluster CLI tools, and messaging
  CLI tools. Independent binary-download steps (Go, Node.js/nvm,
  kubectl, Kafka CLI) SHOULD execute in parallel via
  `asyncio.gather()` for reduced setup wall-clock time.

- **FR-009**: System MUST support checkpoint-based resume for VM
  environment setup, allowing interrupted setups to continue from
  the last successful step without re-installing completed items.
  Checkpoint/resume MUST work correctly for both sequential phases
  and parallel execution groups.

- **FR-010**: System MUST assign a unique deduplication key to
  every provisioning task in the format
  `{session}:{task_type}:{resource}` and skip execution if the
  same key already completed successfully.

- **FR-011**: System MUST store a rollback instruction for every
  provisioning task before executing it, and execute rollbacks in
  reverse order when a failure triggers compensation.

- **FR-012**: System MUST retry failed provisioning tasks up to 3
  times with increasing wait intervals (1s, 4s, 16s) before
  declaring failure.

- **FR-013**: System MUST implement protective circuit breakers per
  external system, opening after 5 consecutive failures and
  allowing a test request after 60 seconds.

- **FR-014**: System MUST record every state-changing action in an
  immutable audit log with session identifier, actor, action,
  resource, system, status, tracking identifier, and timestamp.

- **FR-015**: System MUST generate a personalized onboarding
  checklist per new hire based on role/team/BU, with auto-verified
  items (remote connection test, first commit detection) and
  manual sign-off items.

- **FR-016**: System MUST support dry-run mode that simulates the
  entire workflow without making real external changes, generating
  a grant preview, compliance pre-check, and diff report.

- **FR-017**: System MUST send real-time status notifications to
  the new hire as each provisioning step completes, and deliver
  approval request notifications with one-click action buttons to
  approvers.

- **FR-018**: System MUST provide an IT admin console for system
  health monitoring, entitlement matrix management, audit log
  review and export, and emergency rollback with preview and
  confirmation.

- **FR-019**: System MUST enforce least-privilege access by
  rejecting any grant not explicitly defined in the entitlement
  matrix for the given role, team, and business unit.

- **FR-020**: System MUST support time-based access grants that
  auto-expire after a configured duration, with manager
  notification 24 hours before expiration.

- **FR-021**: System MUST detect and resume existing active
  sessions for the same employee instead of creating duplicates,
  unless explicitly overridden by the manager.

- **FR-022**: System MUST support emergency rollback of any
  completed session, with a preview of all actions before execution
  and explicit admin confirmation required.

- **FR-023**: The application MUST auto-create the database and
  apply pending migrations on first connection if the target
  database or tables do not exist. `ensure_database_exists(dsn)` in
  `src/db/repository.py` creates the database,
  `Database.ensure_schema()` applies migrations tracked in an
  `_applied_migrations` table, and `get_db()` in `src/api/deps.py`
  invokes both on the first connection. All migrations MUST be
  idempotent (use `IF NOT EXISTS`). This removes the requirement
  for Docker pre-setup of the database.

### Key Entities

- **Onboarding Session**: Represents a single onboarding process
  for one employee. Contains the hire's profile (role, team, BU),
  current lifecycle state, whether dry-run is enabled, and
  correlation tracking. One session per active employee; managers
  can force-create a new session (archiving the previous one).

- **Entitlement Matrix**: The organization's access policy
  definition. Each row maps a role/team/BU combination to a
  specific resource grant (identity group, repository, VM, channel)
  with an access level, whether approval is required, and an
  optional time-based expiration. This is the single source of
  truth for what access a new hire should receive.

- **Provisioning Task**: A single access grant to be executed
  (or already executed) as part of a session. Tracks the target
  system, target resource, execution status, retry count,
  deduplication key, result data, and stored rollback instruction.

- **Approval Request**: A request for human approval of a
  privileged access grant. Tracks the approver, escalation level,
  decision status, expiration time, and decision notes. Linked
  to the session and the specific resource being requested.

- **Audit Log Entry**: An immutable record of a single action.
  Captures the actor (agent or human), action type, target
  resource, target system, outcome, tracking identifier, and
  timestamp. Rollback entries reference the original action they
  reversed. Append-only; no updates or deletes.

- **Onboarding Checklist Item**: A task the new hire must complete
  (or have verified) as part of onboarding. Can be auto-verified
  by the system or require manual sign-off. Categorized as
  standard, role-specific, or custom (manager-added). Linked to
  the session.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: New hires reach "first productive action" status
  (all standard access provisioned, VM ready, checklist delivered)
  within 4 hours of onboarding initiation, down from the current
  2-5 business day average.

- **SC-002**: 90% or more of onboarding provisioning steps
  complete without any manual intervention by IT staff.

- **SC-003**: Manual onboarding support tickets decrease by 80%
  compared to the pre-automation baseline.

- **SC-004**: 99.5% of provisioned access grants comply with the
  entitlement matrix (no over-provisioning or under-provisioning).

- **SC-005**: The system supports at least 50 concurrent
  onboarding sessions without performance degradation.

- **SC-006**: 100% of provisioning actions, approval decisions,
  and rollback operations have a corresponding audit log entry
  (zero gaps).

- **SC-007**: Automatic rollback successfully reverses all
  completed steps in 100% of triggered compensation scenarios.

- **SC-008**: Approval request notifications are delivered within
  30 seconds of creation, with correct one-click action buttons.

- **SC-009**: VM environment setup completes within 15 minutes for
  a standard configuration and resumes within 1 minute after
  interruption (skipping completed steps).

- **SC-010**: 95% of new hires rate their onboarding experience
  as satisfactory or better on a post-onboarding survey.

- **SC-011**: Dry-run mode produces accurate grant previews that
  match what real execution would provision, with zero false
  positives or false negatives in the compliance pre-check.

### Assumptions

- The organization's infrastructure management platform (Nexus)
  remains available with its current authentication methods
  (bearer token, browser automation, cookie-based).
- The entitlement matrix is pre-populated with role/team/BU
  mappings before onboarding sessions are triggered.
- Managers have a designated approver hierarchy (direct manager,
  skip-level, IT lead) configured in the system.
- The system has network access to all external systems (identity
  provider, code hosting, infrastructure platform, collaboration
  platform).
- Standard provisioning tasks (identity groups, repositories,
  collaboration channels) complete within 5 minutes each.
- VM provisioning takes up to 10 minutes; environment setup takes
  up to 15 minutes.
- Notification delivery channels (direct messaging, email) are
  configured and accessible.
