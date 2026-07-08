## ADDED Requirements

### Requirement: Approval request creation and delivery
The system SHALL create an approval request record in `approval_requests` for every privileged grant identified by the policy engine. The Notification Agent MUST deliver the approval request to the designated approver via Teams Adaptive Card and email with one-click approve/reject actions. The `expires_at` field MUST be set to 4 hours from creation.

#### Scenario: Approval request sent to manager
- **WHEN** the policy engine identifies a privileged grant requiring approval
- **THEN** an approval request is created in `approval_requests` with status `pending`, and the manager receives a Teams message and email with approve/reject options

#### Scenario: Manager approves request
- **WHEN** the manager clicks "Approve" in the Teams message or email
- **THEN** the approval request status is set to `approved`, `decided_at` is recorded, and the Access Provisioning Agent is triggered to execute the privileged grant

#### Scenario: Manager rejects request
- **WHEN** the manager clicks "Reject" in the Teams message or email
- **THEN** the approval request status is set to `rejected`, the new hire is notified, and the session transitions to `PARTIALLY_COMPLETED` if other grants succeeded

### Requirement: 3-level escalation on SLA breach
The system SHALL escalate unanswered approval requests according to the following SLA:
- Level 1 (0–4 hours): Direct manager
- Level 2 (4–8 hours): Skip-level manager + IT lead
- Level 3 (8+ hours): Auto-approve standard grants + alert IT security

The system MUST update `escalation_level` in `approval_requests` at each escalation step and notify the new hire of the delay.

#### Scenario: Level 1 escalation — no response in 4 hours
- **WHEN** an approval request has been pending for 4 hours with no decision
- **THEN** the request is escalated to skip-level manager and IT lead, `escalation_level` is set to 2, and the new hire is notified of the delay

#### Scenario: Level 2 escalation — no response in 8 hours
- **WHEN** an approval request has been pending for 8 hours with no decision
- **THEN** standard grants are auto-approved, IT security is alerted, `escalation_level` is set to 3

#### Scenario: Approval request expires
- **WHEN** an approval request reaches `expires_at` without a decision at level 3
- **THEN** the request status is set to `expired`, IT ops is notified, and the session is flagged for manual intervention

### Requirement: Approval audit trail
Every approval decision (approve, reject, escalate, expire) MUST be recorded in `audit_log` with the actor, timestamp, and decision note. The system SHALL prevent any privileged grant from being executed without a corresponding `approved` record in `approval_requests`.

#### Scenario: Privileged grant blocked without approval
- **WHEN** the Access Provisioning Agent attempts to execute a privileged grant without an `approved` approval request
- **THEN** the execution is blocked, the attempt is logged in `audit_log` as a violation, and IT security is alerted
