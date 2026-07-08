## CHANGED Requirements

### Requirement: Correct state ordering — approval before provisioning
When a session has privileged grants requiring approval, the state machine MUST transition `POLICY_LOOKUP → APPROVAL_PENDING` before any provisioning begins. Standard (non-privileged) grants MAY be provisioned while approval is pending. The `PROVISIONING` state is entered only after all required approvals are resolved or when only standard grants remain. The crew MUST NOT transition to `PROVISIONING` and then attempt `APPROVAL_PENDING`.

## ADDED Requirements

### Requirement: Session creation with deduplication
The system SHALL create a new onboarding session for a new hire when triggered by a manager or HR system. Before creating, the system MUST check if an active session already exists for the same `employee_id`. If found, the system SHALL resume the existing session. A manager MAY force-create a new session (e.g., role change), which SHALL archive the previous session.

#### Scenario: New session created successfully
- **WHEN** a manager triggers onboarding for a new hire with no existing active session
- **THEN** the system creates a new session with status `INITIATED` and returns a session ID

#### Scenario: Duplicate session detected — resume existing
- **WHEN** onboarding is triggered for an employee who already has an active session
- **THEN** the system returns the existing session ID and resumes from its current state

#### Scenario: Force-create new session archives previous
- **WHEN** a manager force-creates a new session for an employee with an existing active session
- **THEN** the previous session is archived with status `ARCHIVED` and a new session is created

### Requirement: Session state machine with 13 states
The system SHALL manage each onboarding session through a defined state machine. Valid states are: `INITIATED`, `PROFILING`, `POLICY_LOOKUP`, `DRY_RUN_REVIEW`, `APPROVAL_PENDING`, `ESCALATED`, `PROVISIONING`, `VERIFICATION`, `COMPLETED`, `FAILED`, `PARTIALLY_COMPLETED`, `RETRY`, `ARCHIVED`. The system MUST persist every state transition to the `audit_log` table with a correlation ID. Terminal states are `COMPLETED`, `PARTIALLY_COMPLETED`, and `ARCHIVED`.

#### Scenario: Happy path state progression
- **WHEN** an onboarding session progresses without errors or approval requirements
- **THEN** the session transitions: INITIATED → PROFILING → POLICY_LOOKUP → PROVISIONING → VERIFICATION → COMPLETED

#### Scenario: Approval gate pauses progression
- **WHEN** the policy engine identifies a privileged grant requiring approval
- **THEN** the session transitions to `APPROVAL_PENDING` and waits for manager decision

#### Scenario: Approval SLA breached — escalation
- **WHEN** an approval request exceeds the SLA window without a decision
- **THEN** the session transitions to `ESCALATED` and the request is forwarded to the next escalation level

#### Scenario: Unrecoverable error triggers FAILED state
- **WHEN** a provisioning step fails after exhausting all retries
- **THEN** the session transitions to `FAILED` and saga compensation is triggered

#### Scenario: Failed session retried
- **WHEN** a failed session is re-entered into the pipeline
- **THEN** the session transitions from `FAILED` to `RETRY`, then re-enters the pipeline from `PROFILING`, `POLICY_LOOKUP`, `APPROVAL_PENDING`, or `PROVISIONING` depending on where it last failed

#### Scenario: Non-critical failure yields PARTIALLY_COMPLETED
- **WHEN** a non-critical provisioning step fails (e.g., SharePoint link delivery) but critical steps succeed
- **THEN** the session transitions to `PARTIALLY_COMPLETED` and the new hire is notified of what succeeded

#### Scenario: Session archived
- **WHEN** a session in `COMPLETED`, `PARTIALLY_COMPLETED`, or `FAILED` state is archived
- **THEN** the session transitions to `ARCHIVED` (terminal — no further transitions allowed)

### Requirement: Conversational profiling intake
The system SHALL conduct a conversational intake with the new hire or manager to determine role, team, and business unit. The agent MUST ask at minimum: role, team, and BU. The system SHALL use the collected profile to query the entitlement matrix.

#### Scenario: Successful profiling
- **WHEN** the agent asks role/team/BU questions and receives valid responses
- **THEN** the session transitions from `PROFILING` to `POLICY_LOOKUP` with the profile stored

#### Scenario: Invalid or ambiguous role provided
- **WHEN** the user provides a role not found in the entitlement matrix
- **THEN** the agent SHALL ask a clarifying question and list valid roles for the given team

### Requirement: Session completion with checklist delivery
The system SHALL mark a session as `COMPLETED` only after all required provisioning tasks are in `completed` status and the onboarding checklist has been delivered to the new hire. The system MUST update the manager dashboard and emit a completion metric event.

#### Scenario: Session marked COMPLETED
- **WHEN** all required provisioning tasks complete successfully and checklist is delivered
- **THEN** session status is set to `COMPLETED`, `completed_at` timestamp is recorded, and dashboard is updated
