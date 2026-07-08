## ADDED Requirements

### Requirement: Team onboarding status overview
The Manager Dashboard SHALL display the onboarding status of all new hires on the manager's team. Each entry MUST show: new hire name, session state, completion percentage, time elapsed since start, and a link to the detailed session view.

#### Scenario: Manager views team onboarding status
- **WHEN** a manager opens the Manager Dashboard
- **THEN** the dashboard lists all active and recently completed onboarding sessions for their team with status, completion %, and elapsed time

### Requirement: Approval queue with one-click actions
The Manager Dashboard SHALL display a prioritized approval queue showing all pending approval requests. Each request MUST show: new hire name, resource requested, access level, justification, time pending, and escalation level. The manager MUST be able to approve or reject directly from the queue with an optional decision note.

#### Scenario: Manager approves from dashboard queue
- **WHEN** a manager clicks "Approve" on a pending approval request in the dashboard
- **THEN** the approval request status is updated to `approved`, the Access Provisioning Agent is triggered, and the item is removed from the queue

#### Scenario: Approval queue sorted by urgency
- **WHEN** the manager views the approval queue
- **THEN** requests are sorted by escalation level (highest first) then by time pending (oldest first)

### Requirement: Policy matrix management interface
The Manager Dashboard SHALL provide an interface for managers to view the entitlement matrix rows applicable to their team. Managers with the `policy_admin` RBAC role SHALL be able to add, edit, or deactivate entitlement matrix rows for their team. All changes MUST be logged in `audit_log`.

#### Scenario: Manager views team entitlement matrix
- **WHEN** a manager opens the policy matrix view
- **THEN** the system displays all entitlement matrix rows for the manager's team, grouped by role

#### Scenario: Manager adds new entitlement row
- **WHEN** a `policy_admin` manager adds a new entitlement row for role=`data-engineer`, resource=`analytics-repo`, access_level=`read`
- **THEN** the row is saved to `entitlement_matrix`, logged in `audit_log`, and takes effect for future onboarding sessions immediately

### Requirement: Analytics and reporting
The Manager Dashboard SHALL display onboarding analytics including: average time-to-first-commit, average time-to-environment-ready, % automated steps, and ticket reduction rate. Data MUST be filterable by date range and team.

#### Scenario: Manager views onboarding analytics
- **WHEN** a manager opens the analytics section and selects a 30-day date range
- **THEN** the dashboard displays average time-to-first-commit, automation rate, and ticket reduction for that period
