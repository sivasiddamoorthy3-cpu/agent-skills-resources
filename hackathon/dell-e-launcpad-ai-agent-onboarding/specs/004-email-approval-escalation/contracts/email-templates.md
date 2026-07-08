# Email Templates Contract

**Feature**: 004-email-approval-escalation
**Date**: 2026-03-26
**Template Location**: `/prompts/email/`

This document defines the email templates used by the email notification system for approval workflow escalations. Each template is provided in both HTML (`.html`) and plain-text (`.txt`) formats to ensure compatibility across all email clients (multipart MIME).

---

## Template Rendering

- Templates use Jinja2 syntax for variable interpolation: `{{ variable_name }}`.
- All templates share a common HTML layout wrapper (`_base_layout.html`) providing consistent branding, header, footer, and unsubscribe link.
- Every email includes an unsubscribe link in the footer (per FR-016).
- Variables marked as **required** must always be provided. Variables marked as **optional** may be `null` or omitted.

---

## 1. Approval Request — `approval_request.html` / `approval_request.txt`

New approval request email sent to the assigned manager when an onboarding approval is created.

**Subject**: `Action Required: Access Approval for {{new_hire_name}}`

**Triggered by**: Approval request creation (User Story 1, FR-001)

**Priority**: High

**Variables**:

| Variable | Type | Required | Description |
|----------|------|----------|-------------|
| `new_hire_name` | string | Yes | Full name of the new hire |
| `new_hire_email` | string | Yes | Email address of the new hire |
| `role` | string | Yes | New hire's job title/role |
| `business_unit` | string | Yes | Business unit the new hire is joining |
| `team` | string | Yes | Team within the business unit |
| `resource_type` | string | Yes | Type of resource being requested (e.g., `iam_group`, `github_repo`, `saas_license`) |
| `resource_id` | string | Yes | Identifier of the specific resource |
| `access_level` | string | Yes | Requested access level (e.g., `read`, `write`, `admin`) |
| `justification` | string | Yes | Business justification for the access request |
| `sla_deadline` | string | Yes | ISO 8601 timestamp of the SLA deadline for this approval |
| `approve_url` | string | Yes | One-click approve action link with signed token |
| `reject_url` | string | Yes | Reject action link with signed token (opens rejection form) |
| `unsubscribe_url` | string | Yes | Unsubscribe action link |

**Content Structure**:
1. Greeting with approver name
2. Summary: "{new_hire_name} needs your approval for {resource_id} access"
3. Context table: new hire details (name, email, role, business unit, team)
4. Request details: resource type, resource ID, access level, justification
5. SLA deadline with human-readable time remaining
6. Prominent approve/reject action buttons
7. Footer with unsubscribe link

---

## 2. Level 2 Escalation — `escalation_l2.html` / `escalation_l2.txt`

Escalation email sent to the skip-level manager or IT lead when a Level 1 approval breaches SLA (4 hours).

**Subject**: `ESCALATED: Access Approval for {{new_hire_name}} — Level 2`

**Triggered by**: Escalation from Level 1 to Level 2 (User Story 2, FR-002)

**Priority**: High

**Variables**:

| Variable | Type | Required | Description |
|----------|------|----------|-------------|
| `new_hire_name` | string | Yes | Full name of the new hire |
| `new_hire_email` | string | Yes | Email address of the new hire |
| `role` | string | Yes | New hire's job title/role |
| `business_unit` | string | Yes | Business unit the new hire is joining |
| `team` | string | Yes | Team within the business unit |
| `resource_type` | string | Yes | Type of resource being requested |
| `resource_id` | string | Yes | Identifier of the specific resource |
| `access_level` | string | Yes | Requested access level |
| `justification` | string | Yes | Business justification for the access request |
| `sla_deadline` | string | Yes | ISO 8601 timestamp of the SLA deadline |
| `escalation_level` | int | Yes | Current escalation level (always `2` for this template) |
| `hours_pending` | float | Yes | Total hours the request has been pending |
| `original_approver` | string | Yes | Email address of the Level 1 approver who did not respond |
| `approve_url` | string | Yes | One-click approve action link with signed token |
| `reject_url` | string | Yes | Reject action link with signed token |
| `unsubscribe_url` | string | Yes | Unsubscribe action link |

**Content Structure**:
1. Escalation banner: "This approval request has been escalated to you"
2. Urgency context: "{hours_pending} hours pending, original approver ({original_approver}) did not respond"
3. Summary: "{new_hire_name} needs approval for {resource_id} access"
4. Context table: new hire details and request details (same as approval_request)
5. SLA deadline with time remaining
6. Prominent approve/reject action buttons
7. Footer with unsubscribe link

---

## 3. Level 3 Escalation — `escalation_l3.html` / `escalation_l3.txt`

Urgent escalation email sent to IT Security when a Level 2 approval breaches SLA (8 hours total).

**Subject**: `URGENT: Access Approval Escalated to IT Security — {{new_hire_name}}`

**Triggered by**: Escalation from Level 2 to Level 3 (User Story 2, FR-002)

**Priority**: Urgent

**Variables**:

| Variable | Type | Required | Description |
|----------|------|----------|-------------|
| `new_hire_name` | string | Yes | Full name of the new hire |
| `new_hire_email` | string | Yes | Email address of the new hire |
| `role` | string | Yes | New hire's job title/role |
| `business_unit` | string | Yes | Business unit the new hire is joining |
| `team` | string | Yes | Team within the business unit |
| `resource_type` | string | Yes | Type of resource being requested |
| `resource_id` | string | Yes | Identifier of the specific resource |
| `access_level` | string | Yes | Requested access level |
| `justification` | string | Yes | Business justification for the access request |
| `sla_deadline` | string | Yes | ISO 8601 timestamp of the SLA deadline |
| `escalation_level` | int | Yes | Current escalation level (always `3` for this template) |
| `hours_pending` | float | Yes | Total hours the request has been pending |
| `original_approver` | string | Yes | Email address of the Level 1 approver |
| `escalation_history` | list | Yes | Ordered list of escalation events, each with `level`, `approver`, `escalated_at` (ISO 8601 timestamp) |
| `approve_url` | string | Yes | One-click approve action link with signed token |
| `reject_url` | string | Yes | Reject action link with signed token |
| `unsubscribe_url` | string | Yes | Unsubscribe action link |

**`escalation_history` item schema**:
```json
{
  "level": 1,
  "approver": "manager@company.com",
  "escalated_at": "2026-03-26T08:00:00Z"
}
```

**Content Structure**:
1. Urgent header with high-visibility styling (red accent, bold text)
2. Escalation banner: "URGENT — This approval request requires immediate attention"
3. Urgency context: "{hours_pending} hours pending, escalated through {escalation_level} levels"
4. Full escalation timeline table showing each level, approver, and timestamp
5. Summary: "{new_hire_name} needs approval for {resource_id} access"
6. Context table: new hire details and request details
7. SLA deadline with time remaining (likely near expiry)
8. Prominent approve/reject action buttons
9. Footer with unsubscribe link

---

## 4. Approval Expired — `expiration.html` / `expiration.txt`

Notification sent to all relevant parties when an approval request expires after exhausting all escalation levels.

**Subject**: `Approval Expired: {{resource_id}} access for {{new_hire_name}}`

**Triggered by**: Approval request expiration after Level 3 SLA breach (User Story 2, FR-003)

**Recipients**: Original manager, new hire, IT admin on record

**Priority**: Normal

**Variables**:

| Variable | Type | Required | Description |
|----------|------|----------|-------------|
| `new_hire_name` | string | Yes | Full name of the new hire |
| `resource_id` | string | Yes | Identifier of the resource that was requested |
| `resource_type` | string | Yes | Type of resource requested |
| `access_level` | string | Yes | Requested access level |
| `total_hours_pending` | float | Yes | Total hours from request creation to expiration |
| `escalation_history` | list | Yes | Full escalation timeline (same schema as escalation_l3) |
| `unsubscribe_url` | string | Yes | Unsubscribe action link |

**Content Structure**:
1. Header: "Approval Request Expired"
2. Summary: "The approval request for {resource_id} ({access_level}) access for {new_hire_name} has expired"
3. Expiration details: total time pending, resource details
4. Escalation timeline table
5. Next steps guidance (contact IT admin or re-submit request)
6. Footer with unsubscribe link

---

## 5. Approval Approved — `approval_approved.html` / `approval_approved.txt`

Notification sent to the new hire when a resource access request is approved.

**Subject**: `Good news: {{resource_id}} access approved`

**Triggered by**: Approval decision (approved) (User Story 3, FR-004)

**Recipient**: New hire

**Priority**: Normal

**Variables**:

| Variable | Type | Required | Description |
|----------|------|----------|-------------|
| `new_hire_name` | string | Yes | Full name of the new hire |
| `resource_id` | string | Yes | Identifier of the approved resource |
| `resource_type` | string | Yes | Type of resource approved |
| `access_level` | string | Yes | Approved access level |
| `approved_by` | string | Yes | Email address of the approver |
| `unsubscribe_url` | string | Yes | Unsubscribe action link |

**Content Structure**:
1. Positive greeting: "Good news, {new_hire_name}!"
2. Summary: "Your request for {resource_id} access has been approved"
3. Resource details: resource type, resource ID, access level
4. Approved by information
5. Next steps: "Provisioning is continuing, you'll be notified when your access is ready"
6. Footer with unsubscribe link

---

## 6. Approval Rejected — `approval_rejected.html` / `approval_rejected.txt`

Notification sent to the new hire when a resource access request is rejected.

**Subject**: `Update: {{resource_id}} access request update`

**Triggered by**: Approval decision (rejected) (User Story 3, FR-004)

**Recipient**: New hire

**Priority**: Normal

**Variables**:

| Variable | Type | Required | Description |
|----------|------|----------|-------------|
| `new_hire_name` | string | Yes | Full name of the new hire |
| `resource_id` | string | Yes | Identifier of the rejected resource |
| `resource_type` | string | Yes | Type of resource requested |
| `access_level` | string | Yes | Requested access level |
| `rejected_by` | string | Yes | Email address of the person who rejected |
| `rejection_reason` | string | Yes | Reason provided for the rejection |
| `unsubscribe_url` | string | Yes | Unsubscribe action link |

**Content Structure**:
1. Neutral greeting: "{new_hire_name}, here's an update on your access request"
2. Summary: "Your request for {resource_id} ({access_level}) access was not approved"
3. Resource details: resource type, resource ID, access level
4. Rejection reason (quoted from approver)
5. Next steps: "Contact your manager or IT admin if you have questions"
6. Footer with unsubscribe link

**Notes**: The subject line is intentionally neutral ("access request update") rather than negative to avoid alarming preview text in email clients.

---

## 7. Status Pending — `status_pending.html` / `status_pending.txt`

Notification sent to the new hire when their onboarding is paused waiting for approval.

**Subject**: `Your onboarding is in progress — approval pending`

**Triggered by**: Approval request submitted (User Story 3, FR-004)

**Recipient**: New hire

**Priority**: Low

**Variables**:

| Variable | Type | Required | Description |
|----------|------|----------|-------------|
| `new_hire_name` | string | Yes | Full name of the new hire |
| `resource_id` | string | Yes | Identifier of the resource pending approval |
| `estimated_timeline` | string | Yes | Human-readable estimated timeline (e.g., "within 4 hours") based on the SLA |
| `unsubscribe_url` | string | Yes | Unsubscribe action link |

**Content Structure**:
1. Reassuring greeting: "{new_hire_name}, your onboarding is in progress"
2. Summary: "We're waiting on approval for {resource_id} access"
3. Estimated timeline based on SLA
4. Reassurance: "No action is needed from you — we'll let you know when there's an update"
5. Footer with unsubscribe link

---

## 8. Onboarding Summary — `onboarding_summary.html` / `onboarding_summary.txt`

Summary email sent to the new hire when all provisioning tasks complete and their onboarding session reaches COMPLETED status.

**Subject**: `Welcome aboard, {{new_hire_name}}! Your access is ready`

**Triggered by**: Session status reaching COMPLETED (User Story 3, FR-004)

**Recipient**: New hire

**Priority**: Normal

**Variables**:

| Variable | Type | Required | Description |
|----------|------|----------|-------------|
| `new_hire_name` | string | Yes | Full name of the new hire |
| `provisioned_resources` | list | Yes | List of successfully provisioned resources |
| `rejected_items` | list | Yes | List of rejected resource requests (may be empty) |
| `time_to_ready` | string | Yes | Human-readable total time from session start to completion (e.g., "2 hours 15 minutes") |
| `unsubscribe_url` | string | Yes | Unsubscribe action link |

**`provisioned_resources` item schema**:
```json
{
  "resource_id": "github/org/main-repo",
  "resource_type": "github_repo",
  "access_level": "write"
}
```

**`rejected_items` item schema**:
```json
{
  "resource_id": "aws/prod-account",
  "resource_type": "aws_account",
  "access_level": "admin",
  "rejected_by": "it-security@company.com",
  "rejection_reason": "Production admin access requires additional security review."
}
```

**Content Structure**:
1. Welcome greeting: "Welcome aboard, {new_hire_name}!"
2. Summary: "Your onboarding is complete. Here's what's been set up for you."
3. Provisioned resources table: resource ID, type, access level (for each)
4. Rejected items section (only shown if `rejected_items` is non-empty): resource ID, reason
5. Time to ready: "Your access was fully provisioned in {time_to_ready}"
6. Getting started guidance and helpful links
7. Footer with unsubscribe link

---

## 9. Digest Summary — `digest_summary.html` / `digest_summary.txt`

Consolidated digest email sent to users who have enabled digest mode, batching multiple events into a single email.

**Subject**: `LaunchPad Digest: {{event_count}} approval updates`

**Triggered by**: Digest timer expiration (configurable interval, default 60 minutes) (User Story 4, FR-012)

**Recipient**: User with digest mode enabled

**Priority**: Normal

**Variables**:

| Variable | Type | Required | Description |
|----------|------|----------|-------------|
| `user_name` | string | Yes | Display name of the recipient |
| `events` | list | Yes | List of event summaries to include in the digest |
| `event_count` | int | Yes | Total number of events in the digest (for subject line) |
| `unsubscribe_url` | string | Yes | Unsubscribe action link |

**`events` item schema**:
```json
{
  "event_type": "approval_request",
  "timestamp": "2026-03-26T10:00:00Z",
  "summary": "Access approval requested for Jane Doe (github/org/main-repo)",
  "action_url": "https://portal.example.com/approvals/uuid",
  "priority": "high"
}
```

| Field | Type | Description |
|-------|------|-------------|
| `event_type` | string | One of: `approval_request`, `escalation`, `approval_decision`, `status_update`, `onboarding_summary` |
| `timestamp` | string | ISO 8601 timestamp of the event |
| `summary` | string | Human-readable one-line summary of the event |
| `action_url` | string \| null | Link to take action or view details. `null` for informational events |
| `priority` | string | Event priority: `high`, `normal`, `low` |

**Content Structure**:
1. Greeting: "Hi {user_name}, here's your LaunchPad digest"
2. High-priority events section (if any): highlighted with action links
3. Chronological event list: timestamp, event type badge, summary, action link (if applicable)
4. Footer: "You're receiving this digest because you enabled digest mode. You can change this in your notification preferences."
5. Footer with unsubscribe link

---

## Template File Inventory

| # | Template Basename | HTML | TXT | Related FR |
|---|-------------------|------|-----|------------|
| 1 | `approval_request` | `approval_request.html` | `approval_request.txt` | FR-001 |
| 2 | `escalation_l2` | `escalation_l2.html` | `escalation_l2.txt` | FR-002 |
| 3 | `escalation_l3` | `escalation_l3.html` | `escalation_l3.txt` | FR-002 |
| 4 | `expiration` | `expiration.html` | `expiration.txt` | FR-003 |
| 5 | `approval_approved` | `approval_approved.html` | `approval_approved.txt` | FR-004 |
| 6 | `approval_rejected` | `approval_rejected.html` | `approval_rejected.txt` | FR-004 |
| 7 | `status_pending` | `status_pending.html` | `status_pending.txt` | FR-004 |
| 8 | `onboarding_summary` | `onboarding_summary.html` | `onboarding_summary.txt` | FR-004 |
| 9 | `digest_summary` | `digest_summary.html` | `digest_summary.txt` | FR-012 |
| — | `_base_layout` | `_base_layout.html` | — | FR-016 (unsubscribe link) |

**Total**: 9 templates (18 files: 9 HTML + 9 TXT) + 1 shared HTML layout = **19 files**

---

## Shared Layout — `_base_layout.html`

The base HTML layout provides consistent structure across all email templates.

**Structure**:
1. HTML doctype and head (inline CSS only, no external stylesheets for email client compatibility)
2. Corporate branding header (logo, "LaunchPad" title)
3. Content block (injected per template via Jinja2 `{% block content %}`)
4. Footer block:
   - "This is an automated notification from LaunchPad."
   - Unsubscribe link: "Manage your notification preferences or unsubscribe"
   - Company name and confidentiality notice

---

## Dry-Run Behavior

Per FR-009, when an onboarding session is in dry-run mode:
- Templates are rendered with actual variable data (for logging and debugging purposes).
- The rendered email is logged to the audit trail with `dry_run: true`.
- **No email is delivered** to the recipient.
- Email delivery logs record the event as `status: "dry_run_suppressed"`.

---

## Email Client Compatibility

- All HTML templates use **inline CSS** only (no `<style>` blocks, no external stylesheets) for maximum email client compatibility.
- HTML templates are designed to render correctly in: Outlook (Windows/Mac/Web), Gmail (Web/Mobile), Apple Mail, and Thunderbird.
- Tables use fixed widths with a max-width of 600px for responsive behavior.
- Action buttons use `<a>` tags styled as buttons with VML fallback for Outlook compatibility.
- Plain-text versions provide equivalent content with ASCII formatting for plain-text-only clients.
- All links use absolute URLs.
