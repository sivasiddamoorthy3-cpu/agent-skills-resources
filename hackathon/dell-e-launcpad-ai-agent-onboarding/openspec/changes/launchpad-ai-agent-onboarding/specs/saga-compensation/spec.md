## ADDED Requirements

### Requirement: Compensation action stored before execution
The system SHALL store a compensation action (rollback instruction) in `provisioning_tasks.compensation_action` (JSONB) before executing each provisioning step. The compensation action MUST contain enough information to fully reverse the provisioning step without requiring external state.

#### Scenario: Compensation action persisted before IAM grant
- **WHEN** the Access Provisioning Agent is about to add a user to an IAM group
- **THEN** the compensation action `{"action": "remove_iam_group", "user_id": "<id>", "group_id": "<id>"}` is written to `provisioning_tasks.compensation_action` before the API call is made

#### Scenario: Compensation action persisted before VM provisioning
- **WHEN** the Access Provisioning Agent is about to provision a Nexus VM
- **THEN** the compensation action `{"action": "destroy_vm", "vm_id": null}` is written first; after provisioning, `vm_id` is updated with the actual VM ID

### Requirement: Reverse-order compensation on failure
The system SHALL trigger saga compensation when a session transitions to `FAILED`. Compensation MUST execute in reverse chronological order of completed tasks. Each compensation action MUST be idempotent and retriable. The system MUST log every compensation action to `audit_log` with status=`rolled_back`.

#### Scenario: Compensation executes in reverse order
- **WHEN** a session fails after completing tasks: IAM → GitHub → Nexus VM (in that order)
- **THEN** compensation executes: destroy Nexus VM → revoke GitHub access → remove IAM group (reverse order)

#### Scenario: Compensation action fails — retried
- **WHEN** a compensation action fails (e.g., Nexus API unavailable)
- **THEN** the system retries the compensation up to 3 times with exponential backoff before marking it as `compensation_failed` and alerting IT ops

### Requirement: Partial completion handling for non-critical failures
The system SHALL classify provisioning tasks as critical or non-critical based on the entitlement matrix. If only non-critical tasks fail (e.g., SharePoint link delivery), the session SHALL transition to `PARTIALLY_COMPLETED` instead of `FAILED`. Critical task failures MUST trigger full compensation.

#### Scenario: Non-critical task failure — partial completion
- **WHEN** SharePoint link delivery fails but IAM, GitHub, and VM provisioning succeed
- **THEN** the session transitions to `PARTIALLY_COMPLETED`, the new hire is notified of what succeeded, and a support ticket is auto-generated for the failed item

#### Scenario: Critical task failure — full compensation
- **WHEN** IAM group assignment fails after retry exhaustion
- **THEN** the session transitions to `FAILED` and full saga compensation is triggered for all completed tasks

### Requirement: Compensation audit trail
Every compensation action MUST be recorded in `audit_log` with `rollback_ref` pointing to the original grant entry. The system SHALL provide a compensation summary report accessible to IT admins showing all rolled-back grants for a session.

#### Scenario: Compensation audit entry created
- **WHEN** a compensation action removes an IAM group membership
- **THEN** an `audit_log` entry is created with action=`iam_group_removed`, status=`rolled_back`, and `rollback_ref` set to the ID of the original `iam_group_added` entry
