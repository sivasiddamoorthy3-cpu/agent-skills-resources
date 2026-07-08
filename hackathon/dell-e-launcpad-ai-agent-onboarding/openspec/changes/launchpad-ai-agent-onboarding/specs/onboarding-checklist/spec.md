## ADDED Requirements

### Requirement: Dynamic checklist generation per role and team
The system SHALL auto-generate an onboarding checklist for each session based on the new hire's role, team, and BU. Standard checklist items MUST include: SSO access verified, repo clone tested, VM SSH confirmed, Teams channels joined, and runbooks reviewed. Additional items SHALL be derived from the entitlement matrix for the specific role/team.

#### Scenario: Checklist generated on session start
- **WHEN** a new onboarding session completes the PROFILING state
- **THEN** the system generates a checklist in `onboarding_checklist` with all standard and role-specific items for that session

#### Scenario: Custom items added by manager
- **WHEN** a manager adds a custom checklist item (e.g., "Schedule 1:1 with tech lead")
- **THEN** the item is added to `onboarding_checklist` with category=`custom` and is visible to the new hire in the portal

### Requirement: Auto-verification of access checklist items
The system SHALL automatically verify and mark complete any checklist item that can be confirmed programmatically. Auto-verifiable items include: successful SSH connection to VM, first Git commit detected, Teams channel membership confirmed, and IAM group membership verified.

#### Scenario: SSH connection verified automatically
- **WHEN** the agent detects a successful SSH connection from the new hire to the provisioned VM
- **THEN** the "VM SSH confirmed" checklist item is marked `completed` with `verified_by=agent` and `verified_at` timestamp

#### Scenario: First commit detected
- **WHEN** the GitHub API reports a commit from the new hire's account in any provisioned repository
- **THEN** the "First commit made" checklist item is marked `completed` with `verified_by=agent`

### Requirement: Manual sign-off for human-verified items
Checklist items that cannot be auto-verified (e.g., "Attended team standup", "Completed security training") SHALL require manual sign-off by the manager or designated buddy. The system MUST send a reminder to the manager if manual items remain incomplete after 48 hours.

#### Scenario: Manager signs off on manual item
- **WHEN** a manager marks a manual checklist item as complete in the Manager Dashboard
- **THEN** the item status is set to `completed` with `verified_by=<manager_email>` and `verified_at` timestamp

#### Scenario: Reminder sent for incomplete manual items
- **WHEN** 48 hours have elapsed and manual checklist items remain in `pending` status
- **THEN** the Notification Agent sends a reminder to the manager listing the incomplete items

### Requirement: Real-time progress tracking
The system SHALL expose checklist progress as a percentage (completed items / total required items × 100) visible in real time to the new hire, manager, and IT admin. The session SHALL NOT be marked `COMPLETED` until all required checklist items are in `completed` status.

#### Scenario: Progress percentage updated in real time
- **WHEN** a checklist item is marked complete
- **THEN** the progress percentage is recalculated and pushed to the new hire portal and manager dashboard within 2 seconds
