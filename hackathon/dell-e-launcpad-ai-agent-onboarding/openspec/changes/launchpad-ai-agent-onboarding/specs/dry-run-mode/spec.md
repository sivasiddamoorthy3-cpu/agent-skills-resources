## ADDED Requirements

### Requirement: Dry-run simulation without real changes
The system SHALL support a dry-run mode that executes the full onboarding workflow — profiling, policy lookup, access plan generation — without making any real changes to IAM, GitHub, Nexus, or Teams. Dry-run mode MUST be explicitly enabled per session via a flag. No `provisioning_tasks` records SHALL be created with status other than `simulated` during dry-run.

#### Scenario: Dry-run session executes without real provisioning
- **WHEN** a session is created with `dry_run=true`
- **THEN** the full workflow runs, all provisioning steps are simulated, and no real API calls are made to IAM, GitHub, Nexus, or Teams

#### Scenario: Dry-run results are clearly labeled
- **WHEN** a dry-run session completes
- **THEN** all output — grant previews, checklist items, VM details — is labeled as "SIMULATED" and the session status is set to `DRY_RUN_COMPLETE`

### Requirement: Grant preview report
The system SHALL generate a grant preview report at the end of a dry-run session. The report MUST list every proposed access grant with: resource type, resource ID, access level, approval required (yes/no), and the entitlement matrix row that justifies it.

#### Scenario: Grant preview report generated
- **WHEN** a dry-run session completes policy lookup
- **THEN** the system generates a structured report listing all proposed grants with justification from the entitlement matrix

### Requirement: Compliance pre-check with violation flagging
During dry-run, the Compliance Agent MUST validate all proposed grants against the policy matrix and flag any violations. Violations MUST appear in the grant preview report with severity (BLOCK/WARN) and the specific policy rule violated.

#### Scenario: Policy violation flagged in dry-run
- **WHEN** the access plan contains a grant that violates the entitlement matrix (e.g., access level exceeds what is defined)
- **THEN** the violation is flagged in the grant preview report with severity=BLOCK and the specific rule violated

#### Scenario: Clean dry-run — no violations
- **WHEN** all proposed grants comply with the entitlement matrix
- **THEN** the grant preview report shows all grants as APPROVED with no violations

### Requirement: Diff report showing before/after state
The system SHALL generate a diff report comparing the new hire's current access state (empty for new hires) against the proposed post-onboarding state. The diff MUST be formatted as a structured comparison per integrated system (IAM, GitHub, Nexus, Teams).

#### Scenario: Diff report generated per system
- **WHEN** a dry-run session completes
- **THEN** the diff report shows per-system changes: IAM groups to be added, GitHub repos to be granted, VM to be provisioned, Teams channels to be joined
