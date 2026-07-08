# Feature Specification: Email Notification System for Approval Workflow Escalations

**Feature Branch**: `004-email-approval-escalation`  
**Created**: 2026-03-26  
**Status**: Draft  
**Input**: User description: "Add email notification system for approval workflow escalations"

## Clarifications

### Session 2026-03-26

- Q: Should approve/reject action links require portal login or use signed tokens? → A: Time-limited signed tokens (24h expiry) enabling one-click approve/reject without portal login.
- Q: Should the system enforce an email sending rate limit? → A: Global rate limit of 10 emails/second with queue-based throttling.
- Q: How long should email delivery log records be retained? → A: Match existing audit log retention period for consistent data governance.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Manager Receives Email When Approval Is Requested (Priority: P1)

A manager receives a professionally formatted email when a new onboarding approval request is created for one of their direct reports. The email contains all relevant context — who the new hire is, what resource access is being requested, why it is needed, and how long the manager has to respond before escalation occurs. The email includes direct action links to approve or reject the request without needing to navigate the admin portal.

**Why this priority**: This is the core purpose of the feature. Without email delivery, managers who are not actively monitoring the web portal or Teams may miss time-sensitive approval requests, causing SLA breaches and unnecessary escalations.

**Independent Test**: Trigger an approval request for a privileged resource and verify the assigned manager receives a formatted email within 2 minutes containing the new hire name, resource details, SLA deadline, and working approve/reject action links.

**Acceptance Scenarios**:

1. **Given** a new hire onboarding session reaches the approval stage with a privileged resource grant, **When** an approval request is created, **Then** the assigned approver (manager) receives an email within 2 minutes containing the new hire name, email, role, business unit, resource type, resource ID, access level, justification, SLA deadline, and approve/reject action links.
2. **Given** a manager receives an approval request email, **When** they click the "Approve" action link containing a valid signed token, **Then** the approval is processed immediately via one-click (no portal login required) and the manager sees a confirmation page.
3. **Given** a manager receives an approval request email, **When** they click the "Reject" action link containing a valid signed token, **Then** they are directed to a page where they can provide a rejection reason and submit the decision without requiring a separate portal login.
4. **Given** email delivery fails for an approval request, **When** the system detects the failure, **Then** the failure is logged in the audit trail, the Teams DM notification is still sent independently, and the system retries the email delivery up to 3 times with backoff.
5. **Given** a manager has disabled email notifications in their preferences, **When** an approval request is created, **Then** no email is sent and the Teams DM notification is sent as the primary channel.

---

### User Story 2 - Escalation Recipients Receive Email Alerts at Each Level (Priority: P1)

When an approval request breaches its SLA deadline and escalates to the next level, the new escalation approver receives an email alert. The email clearly communicates the urgency — including the escalation level, how long the request has been pending, and what happens if no action is taken. At each escalation tier (Level 2: skip-level manager / IT lead, Level 3: IT security), the email increases in urgency language and formatting.

**Why this priority**: Escalation is the safety net for the approval workflow. If escalation notifications only go through Teams, there is a significant risk that critical security approvals are delayed further. Email provides a durable, universally accessible fallback channel.

**Independent Test**: Create an approval request, allow it to breach the Level 1 SLA, and verify the Level 2 escalation recipient receives an email within 2 minutes with escalation context, time-pending indicator, and action links.

**Acceptance Scenarios**:

1. **Given** a pending approval request has breached its Level 1 SLA (4 hours), **When** the escalation service promotes it to Level 2, **Then** the skip-level manager or IT lead receives an email with subject indicating "Escalated", the escalation level (2), time pending, original request details, and approve/reject action links.
2. **Given** a pending approval request has breached its Level 2 SLA (8 hours total), **When** the escalation service promotes it to Level 3, **Then** IT Security receives an email with high-urgency formatting, escalation level (3), the full escalation history timeline, and action links.
3. **Given** an approval request is at Level 3 and breaches the final SLA, **When** the request expires, **Then** the original manager, the new hire, and the IT admin on record each receive an email notification that the approval has expired and the requested access was not provisioned.
4. **Given** a Level 2 escalation email is sent, **When** the previous approver (Level 1 manager) views the portal, **Then** the audit trail shows that escalation occurred and the new approver was notified by email.

---

### User Story 3 - New Hire Receives Email Updates on Approval Status (Priority: P2)

A new hire being onboarded receives email notifications at key points in the approval process: when their onboarding is waiting on approval, when the approval decision is made (approved or rejected), and when the overall onboarding is complete. This keeps the new hire informed even if they are not watching the portal.

**Why this priority**: While managers and escalation recipients need to take action, new hires benefit from transparency. However, the new hire cannot take action on approvals themselves, so this is informational and lower priority than the action-oriented emails in US1 and US2.

**Independent Test**: Run an onboarding session that requires approval, approve it, and verify the new hire receives emails at each milestone (approval pending, approved, onboarding complete).

**Acceptance Scenarios**:

1. **Given** an onboarding session creates an approval request, **When** the request is submitted, **Then** the new hire receives an email informing them their onboarding is paused pending approval, with an estimated timeline based on the SLA.
2. **Given** a pending approval for a new hire's session is approved, **When** the approval decision is recorded, **Then** the new hire receives an email informing them the resource was approved and provisioning is continuing.
3. **Given** a pending approval for a new hire's session is rejected, **When** the rejection is recorded, **Then** the new hire receives an email explaining the resource was not approved, with the approver's stated reason.
4. **Given** all provisioning tasks complete for a new hire, **When** the session reaches COMPLETED status, **Then** the new hire receives a summary email listing all provisioned resources, any rejected items, and links to relevant getting-started guides.

---

### User Story 4 - Users Manage Email Notification Preferences (Priority: P3)

Users (managers, IT leads, IT security, new hires) can manage their email notification preferences. They can enable or disable email notifications, choose which event types they want to receive emails for, and opt for digest mode (batch emails hourly) instead of immediate delivery. Preferences are respected across all email sending flows.

**Why this priority**: Preference management is important for user satisfaction and reducing email fatigue, but the system must work first. This story refines the experience after core delivery is established.

**Independent Test**: Change a manager's email preference to "disabled", trigger an approval request, and verify no email is sent while the Teams DM still delivers.

**Acceptance Scenarios**:

1. **Given** a user accesses their notification preferences, **When** they disable email notifications for approval requests, **Then** future approval request events do not generate emails for that user, while other notification channels remain active.
2. **Given** a user enables "digest mode" for email notifications, **When** multiple approval events occur within the digest window, **Then** the user receives a single consolidated email summarizing all events instead of individual emails.
3. **Given** a user has no explicit email preference set, **When** an approval event occurs, **Then** the system defaults to sending individual emails for all event types (opt-out model).

---

### Edge Cases

- What happens when the approver's email address is invalid or the email bounces? The system logs the bounce, marks the delivery as failed in the audit trail, and does not retry after a permanent bounce (hard bounce). Transient failures (soft bounces) are retried up to 3 times.
- What happens when the email service is completely unavailable? The system uses circuit-breaker logic — after 5 consecutive failures within 10 minutes, it opens the circuit and stops attempting email delivery for 60 seconds, relying on Teams DM as the primary channel during the outage. All failures are logged.
- What happens when an approval is decided before the escalation email is sent? The email is suppressed — the system checks the current approval status before sending any scheduled or queued email. If the request is no longer pending, the email is discarded.
- What happens when the approve/reject action link is clicked after the request has already been decided or expired? The user sees a clear message explaining the request has already been resolved, showing the current status and who made the decision.
- What happens when a new hire's onboarding session is in dry-run mode? No real email notifications are sent. Dry-run sessions log what would have been sent without delivering.
- What happens when many approval requests breach SLA simultaneously (e.g., 50 escalations at once)? The outbound email queue throttles delivery to 10 emails/second. All emails are queued in FIFO order and delivered within the 2-minute SLA. The circuit breaker monitors for downstream failures independently of throttling.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST send an email notification to the assigned approver when a new approval request is created, containing the new hire's name, email, role, business unit, requested resource details, justification, SLA deadline, and approve/reject action links.
- **FR-002**: System MUST send an escalation email to the new approver at each escalation level change (Level 1→2, Level 2→3), including the escalation level, time the request has been pending, and full approval context.
- **FR-003**: System MUST send an expiration email to all relevant parties (original manager, new hire, IT admin) when an approval request expires after exhausting all escalation levels.
- **FR-004**: System MUST send informational emails to new hires at key approval milestones: request submitted (pending), request approved, request rejected, and onboarding completed.
- **FR-005**: System MUST include approve/reject action links in all approval-related emails sent to approvers. Each link MUST contain a time-limited signed token (24-hour expiry) that enables one-click action without requiring an active portal login session. The system MUST validate token authenticity, expiry, and current approval status before processing the action. Expired or invalid tokens MUST redirect the user to a portal login page with context preserved.
- **FR-006**: System MUST deliver emails within 2 minutes of the triggering event under normal operating conditions.
- **FR-007**: System MUST retry failed email deliveries up to 3 times with exponential backoff before marking the delivery as permanently failed.
- **FR-008**: System MUST log all email send attempts (success and failure) to the existing audit trail with the action type, recipient, and delivery status.
- **FR-009**: System MUST NOT send emails for dry-run onboarding sessions. Dry-run mode logs what would have been sent without delivering.
- **FR-010**: System MUST operate email delivery as fire-and-forget — email sending failures MUST NOT block or affect the core approval workflow, escalation processing, or onboarding pipeline.
- **FR-011**: System MUST respect user email notification preferences. Users with email notifications disabled MUST NOT receive emails, while other channels (Teams DM, push notifications) continue to function independently.
- **FR-012**: System MUST support a digest mode where users can receive a consolidated email summary instead of individual emails for each event, batched at a configurable interval.
- **FR-013**: System MUST use a circuit-breaker pattern for the email delivery service — after repeated consecutive failures, the system temporarily stops email delivery attempts and relies on alternative notification channels.
- **FR-014**: System MUST suppress email delivery when the approval request status has changed since the email was queued (e.g., already approved before escalation email sends).
- **FR-015**: System MUST default to sending email notifications for all event types when a user has not explicitly configured their preferences (opt-out model).
- **FR-016**: System MUST include an unsubscribe link in every email that allows the recipient to manage their notification preferences.
- **FR-017**: System MUST enforce a global email sending rate limit of 10 emails per second. When the outbound queue exceeds this rate, emails MUST be queued and delivered in FIFO order. The rate limit MUST NOT cause any email to miss the 2-minute delivery SLA under normal load.
- **FR-018**: System MUST retain email delivery log records for the same duration as the existing audit log retention policy. Records MUST be auto-purged after the retention period expires.

### Key Entities

- **EmailNotification**: Represents a single outbound email — recipient address, subject, body content, template identifier, associated event type, delivery status (queued, sent, failed, bounced), retry count, and timestamps.
- **EmailTemplate**: A named template used to render email content — template identifier, subject line pattern, body layout, and required data fields. Each approval workflow event type maps to a specific template.
- **EmailPreference**: Per-user email notification settings — email address, enabled/disabled flag, per-event-type opt-in/opt-out selections, digest mode flag, and digest interval. Extends the existing notification preference system.
- **EmailDeliveryLog**: Record of each email delivery attempt — notification ID, attempt number, delivery status, error details (if failed), bounce type (hard/soft), and timestamp. Used for retry logic and audit compliance. Retention period matches the existing audit log retention policy.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 95% of approval request emails are delivered to the approver's inbox within 2 minutes of request creation.
- **SC-002**: Escalation email notifications reach the new approver within 2 minutes of the escalation event, for at least 95% of escalations.
- **SC-003**: Approval SLA breach rate decreases by at least 30% compared to the Teams-only notification baseline, measured over the first 30 days after deployment.
- **SC-004**: At least 80% of approval decisions originate from the email action link (approve/reject click-through) within the first 30 days, indicating managers find the email channel effective.
- **SC-005**: Email delivery failure rate stays below 2% of total send attempts over any 7-day rolling window.
- **SC-006**: Zero onboarding pipeline disruptions are caused by email delivery failures — the fire-and-forget pattern ensures 100% independence from core workflow execution.
- **SC-007**: New hires report awareness of their approval status without needing to check the portal, measured by a satisfaction survey achieving at least 4 out of 5 average rating on the question "I was kept informed about my onboarding progress."

## Assumptions

- The organization has an existing SMTP relay or email sending service (e.g., corporate mail server, transactional email provider) available for the system to connect to. Configuration details (host, port, credentials) will be provided during setup.
- All user email addresses stored in the system are valid corporate email addresses capable of receiving messages.
- The existing Teams DM notification channel remains the primary notification method. Email is an additional parallel channel, not a replacement.
- Email content will be plain-text and HTML (multipart) to ensure compatibility across email clients, following standard corporate email formatting conventions.
- The approve/reject action links in emails use time-limited signed tokens (24-hour expiry) that enable one-click approval without requiring an active portal session. Expired tokens redirect to the portal login page with approval context preserved.
- The escalation timer configuration (4 hours for Level 1, 8 hours for Level 2/3) remains unchanged. This feature adds email delivery to the existing escalation flow without modifying the timing logic.
- Digest mode batching interval defaults to 1 hour but is configurable per user.
- Email notification preferences are stored alongside existing push notification preferences, extending the current notification preference system.
