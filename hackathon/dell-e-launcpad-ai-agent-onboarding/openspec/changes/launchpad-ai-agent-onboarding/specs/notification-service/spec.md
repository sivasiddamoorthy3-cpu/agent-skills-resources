## CHANGED Requirements

### Requirement: Notification failures are non-fatal
Notification delivery failures (Teams DM, email) SHALL NOT abort or roll back the provisioning pipeline. The Notification Agent MUST catch all delivery exceptions, log them to the audit trail with `status=failed`, and continue. Provisioning correctness takes priority over notification delivery. This ensures the system degrades gracefully when Teams/email credentials are not configured (e.g., local dev environment).

## ADDED Requirements

### Requirement: Real-time provisioning status updates to new hire
The system SHALL send a Teams DM to the new hire after each provisioning step completes (success or failure). Messages MUST include the resource provisioned, status, and next steps. The Notification Agent MUST deliver messages within 30 seconds of a status change.

#### Scenario: Provisioning step completion notified
- **WHEN** the Access Provisioning Agent completes a provisioning task (e.g., GitHub access granted)
- **THEN** the new hire receives a Teams DM within 30 seconds with the resource name, status, and any relevant links (e.g., repo URL)

#### Scenario: Provisioning failure notified to new hire
- **WHEN** a provisioning task fails after retry exhaustion
- **THEN** the new hire receives a Teams DM explaining what failed and that IT ops has been notified

### Requirement: Approval request notification with one-click actions
The system SHALL deliver approval requests to the designated approver via Teams Adaptive Card and email. The notification MUST include: new hire name, resource requested, access level, justification, and one-click Approve/Reject buttons. The system MUST record the approver's response and update `approval_requests` accordingly.

#### Scenario: Approval notification delivered via Teams
- **WHEN** the policy engine routes a privileged grant to the approval workflow
- **THEN** the manager receives a Teams Adaptive Card with new hire details, resource info, and Approve/Reject buttons

#### Scenario: Approval notification delivered via email
- **WHEN** the policy engine routes a privileged grant to the approval workflow
- **THEN** the manager receives an email with the same information and action links

### Requirement: Escalation notifications
The system SHALL send escalation notifications at each SLA breach level. Level 2 escalation MUST notify both the skip-level manager and IT lead. Level 3 MUST notify IT security. All escalation notifications MUST include the original request details, time elapsed, and escalation reason.

#### Scenario: Level 2 escalation notification sent
- **WHEN** an approval request has been pending for 4 hours
- **THEN** the skip-level manager and IT lead receive a Teams message and email with the escalation details and original request

### Requirement: End-of-onboarding manager summary
The system SHALL send an end-of-onboarding summary email to the manager when a session reaches `COMPLETED` or `PARTIALLY_COMPLETED`. The summary MUST include: all grants provisioned, checklist completion status, time-to-ready metric, and any items requiring manual follow-up.

#### Scenario: Manager summary sent on completion
- **WHEN** a session transitions to `COMPLETED`
- **THEN** the manager receives an email summary listing all provisioned resources, checklist status (100% complete), and time-to-ready in minutes

#### Scenario: Manager summary sent on partial completion
- **WHEN** a session transitions to `PARTIALLY_COMPLETED`
- **THEN** the manager receives an email summary listing what succeeded, what failed, and specific manual follow-up actions required

### Requirement: IT ops failure alerts
The system SHALL send a P1 alert to IT ops via PagerDuty/Opsgenie when a provisioning task fails after retry exhaustion. The alert MUST include: session ID, task type, target system, error message, and a link to the audit log.

#### Scenario: P1 alert sent on provisioning failure
- **WHEN** a provisioning task fails after 3 retries
- **THEN** a P1 alert is triggered in PagerDuty/Opsgenie with session ID, task details, and audit log link
