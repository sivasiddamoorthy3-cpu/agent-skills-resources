## ADDED Requirements

### Requirement: System health monitoring
The IT Admin Console SHALL display real-time system health for all components: agent services, PostgreSQL, external API integrations (IAM, GitHub, Nexus, Teams), and the notification service. Health status MUST be derived from `/health` and `/ready` endpoints. Unhealthy components MUST be highlighted with last-known-good timestamp.

#### Scenario: IT admin views system health
- **WHEN** an IT admin opens the system health panel
- **THEN** the console displays green/yellow/red status for each component with last-checked timestamp

#### Scenario: Unhealthy component highlighted
- **WHEN** the Nexus Infrastructure Management integration fails its health check
- **THEN** the Nexus component is shown in red with the last-known-good timestamp and a link to recent error logs

### Requirement: Entitlement matrix configuration
The IT Admin Console SHALL provide a full CRUD interface for the `entitlement_matrix` table. IT admins MUST be able to create, read, update, and deactivate entitlement rows for any role, BU, or team. All changes MUST be logged in `audit_log` with the admin's identity. Bulk import via CSV SHALL be supported.

#### Scenario: IT admin creates new entitlement row
- **WHEN** an IT admin creates a new entitlement row via the console
- **THEN** the row is saved to `entitlement_matrix`, logged in `audit_log`, and takes effect for future sessions immediately

#### Scenario: Bulk import via CSV
- **WHEN** an IT admin uploads a CSV file with entitlement rows
- **THEN** the system validates each row, imports valid rows, and returns a report of any validation errors

### Requirement: Audit log review with search and filter
The IT Admin Console SHALL provide a searchable, filterable view of the `audit_log` table. IT admins MUST be able to filter by: session_id, actor, target_system, status, date range, and correlation_id. The console SHALL support export to JSON and CSV.

#### Scenario: IT admin searches audit log by session
- **WHEN** an IT admin enters a session_id in the audit log search
- **THEN** all audit entries for that session are displayed in chronological order

#### Scenario: IT admin exports audit log for compliance
- **WHEN** an IT admin selects a date range and clicks "Export CSV"
- **THEN** the system generates and downloads a CSV file with all audit entries in that range

### Requirement: Emergency rollback controls
The IT Admin Console SHALL provide an emergency rollback interface for IT admins with the `rollback` RBAC permission. The admin MUST be able to select a completed or failed session and trigger full compensation. The console MUST display a preview of all rollback actions before execution and require explicit confirmation.

#### Scenario: IT admin previews rollback actions
- **WHEN** an IT admin selects a session for rollback
- **THEN** the console displays a list of all grants to be revoked with the compensation action for each, before any execution

#### Scenario: IT admin confirms and executes rollback
- **WHEN** an IT admin confirms the rollback
- **THEN** the system executes compensation actions in reverse order, logs each to `audit_log` with status=`rolled_back`, and displays real-time progress in the console

### Requirement: FAQ management
The IT Admin Console SHALL allow IT admins to create, edit, and delete FAQ entries displayed in the New Hire Portal. Changes MUST take effect immediately without requiring a deployment.

#### Scenario: IT admin adds FAQ entry
- **WHEN** an IT admin creates a new FAQ entry with a question and answer
- **THEN** the entry is immediately visible in the New Hire Portal FAQ section
