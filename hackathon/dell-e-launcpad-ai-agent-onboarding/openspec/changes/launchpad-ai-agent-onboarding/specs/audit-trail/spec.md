## ADDED Requirements

### Requirement: Immutable audit log for all state-changing actions
The system SHALL record every state-changing action to the `audit_log` table. Each entry MUST include: session_id, action, actor, actor_type (agent/manager/system), target_resource, target_system, status, details (JSONB), correlation_id, and timestamp. The audit log MUST be append-only — no updates or deletes are permitted.

#### Scenario: Provisioning action logged
- **WHEN** the Access Provisioning Agent completes an IAM group assignment
- **THEN** an entry is written to `audit_log` with action=`iam_group_added`, status=`success`, actor=`access-provisioning-agent`, and the correlation_id of the session

#### Scenario: Failed action logged with error details
- **WHEN** a provisioning task fails after retry exhaustion
- **THEN** an entry is written to `audit_log` with status=`failed` and details containing the error message and retry count

#### Scenario: Rollback action logged
- **WHEN** saga compensation removes a previously granted IAM group membership
- **THEN** an entry is written to `audit_log` with action=`iam_group_removed`, status=`rolled_back`, and `rollback_ref` pointing to the original grant entry

### Requirement: Correlation ID propagation across all operations
The system SHALL generate a UUID correlation_id at session creation and propagate it through all agent actions, API calls, and log entries within that session. All structured log lines MUST include the correlation_id for distributed tracing.

#### Scenario: Correlation ID present in all logs
- **WHEN** an onboarding session is active
- **THEN** every log line, audit entry, and OpenTelemetry span for that session contains the same correlation_id

### Requirement: Compliance reporting export
The system SHALL provide an API endpoint to export audit logs for a given session or date range in JSON and CSV formats. The export MUST include all fields required for SOX and GDPR compliance review.

#### Scenario: Audit log exported for compliance review
- **WHEN** an IT admin requests an audit export for a specific session ID
- **THEN** the system returns a JSON or CSV file containing all audit_log entries for that session, including actor, action, timestamp, and status

### Requirement: Rollback capability via audit trail
The system SHALL support emergency rollback of all grants for a session by reading the `audit_log` and executing compensation actions in reverse chronological order. Only IT admins with the `rollback` RBAC permission SHALL be able to trigger a rollback.

#### Scenario: Emergency rollback triggered by IT admin
- **WHEN** an IT admin triggers a rollback for a completed session
- **THEN** the system reads all `success` entries from `audit_log` for that session, executes compensation actions in reverse order, and logs each rollback action with status=`rolled_back`
