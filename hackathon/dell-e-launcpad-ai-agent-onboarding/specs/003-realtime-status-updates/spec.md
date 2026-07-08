# Feature Specification: Real-Time Onboarding Status Updates

**Feature Branch**: `003-realtime-status-updates`  
**Created**: 2026-03-26  
**Status**: Draft  
**Input**: User description: "Add WebSocket support for real-time onboarding status updates"

## Clarifications

### Session 2026-03-26

- Q: Must events be delivered in the order they occurred on the server? → A: Yes — guaranteed in-order delivery per session (events carry a monotonic sequence number).
- Q: Does this feature cover only in-browser updates, or also push notifications and Teams integration? → A: All three — in-browser real-time updates, browser push notifications when the tab is backgrounded, and enhanced Teams DM notifications on key events.
- Q: After reconnection, should the user see a replay of missed events or jump to current state? → A: Instant catch-up — the UI jumps to the current state and displays a brief summary toast showing the count of events missed during disconnection.
- Q: Should events be throttled during rapid bursts (e.g., bulk provisioning)? → A: Yes — server-side batching with a 500ms window. Events occurring within the same window are grouped into a single delivery containing all payloads.
- Q: Should the real-time system expose operational metrics to IT admins? → A: Yes — active connection count, event delivery latency (p95), and error rate exposed in the existing System Health Panel.

### Cross-Reference: OpenSpec Consolidation (2026-03-26)

The following requirements were consolidated from the OpenSpec capability specs (notification-service, approval-workflow, manager-dashboard, it-admin-console) to ensure the real-time event bus serves as a unified delivery backbone:

- **Escalation events**: OpenSpec's notification-service spec requires escalation notifications at each SLA breach level. Added `escalation` as 8th event type (FR-016 expanded, US2 scenario added).
- **Non-fatality**: OpenSpec explicitly states notification failures are non-fatal. Added FR-020 formalizing fire-and-forget event delivery.
- **Manager summary emails**: OpenSpec requires manager email on session completion. Added FR-021 to route these through the event bus.
- **IT ops P1 alerts**: OpenSpec requires PagerDuty/Opsgenie alerts on provisioning failure. Added FR-022 to enable these via event bus subscription.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - New Hire Sees Live Provisioning Progress (Priority: P1)

As a new hire going through onboarding, I want to see each provisioning step complete in real time so that I know exactly what's happening without refreshing the page or waiting for stale data.

Today, the onboarding portal polls the server every 5–30 seconds for updates. During active provisioning (which takes 15–30 minutes), this means the new hire sees a delayed, choppy view of progress. With real-time updates, each state change (e.g., "IAM group added", "GitHub repo access granted", "VM provisioned") appears instantly as it happens.

**Why this priority**: This is the core value proposition. New hires are the primary users of the onboarding system, and live feedback during the most anxiety-inducing part of their first day (waiting for access) directly impacts their experience.

**Independent Test**: Can be fully tested by starting an onboarding session, watching the progress dashboard, and confirming that each provisioning event appears within 2 seconds of occurring on the server — without any page refresh or manual action.

**Acceptance Scenarios**:

1. **Given** a new hire has an active onboarding session and is viewing the progress dashboard, **When** the session transitions from PROVISIONING to VERIFICATION, **Then** the status badge updates within 2 seconds without any user action.
2. **Given** a new hire is on the chat page during provisioning, **When** a provisioning task completes (e.g., GitHub access granted), **Then** a status notification appears in the chat view within 2 seconds.
3. **Given** a new hire is viewing the checklist, **When** an auto-verifiable checklist item is marked complete by the system, **Then** the checklist updates immediately to reflect the new completion state and percentage.
4. **Given** a new hire has the portal open but their network temporarily drops, **When** connectivity is restored, **Then** the system automatically reconnects, jumps the UI to the current state, and displays a summary toast showing how many events occurred during the disconnection (e.g., "3 updates while you were offline").
5. **Given** a new hire has granted notification permission and switches to another browser tab, **When** their onboarding session reaches COMPLETED, **Then** a browser push notification appears informing them that onboarding is complete.
6. **Given** a new hire's onboarding session fails, **When** the session transitions to FAILED, **Then** a Teams DM is sent to the new hire (and their manager) via the Notification Agent, regardless of whether the portal is open.

---

### User Story 2 - Manager Sees Approval Requests and Team Progress in Real Time (Priority: P2)

As a manager, I want to be notified immediately when an approval request arrives or when one of my team's onboarding sessions changes state, so I can act quickly and avoid becoming a bottleneck in the approval workflow.

Currently, the approval queue polls every 15 seconds and team status every 5 seconds. This means a manager could wait up to 15 seconds to see a new approval request — during which escalation timers are running. Real-time delivery ensures managers can respond within seconds.

**Why this priority**: Approval latency directly impacts onboarding speed. The system has a 4-hour SLA before escalation; even small delays compound when multiple hires onboard simultaneously.

**Independent Test**: Can be tested by triggering an approval request from one browser session and confirming it appears in the manager's approval queue in another session within 2 seconds.

**Acceptance Scenarios**:

1. **Given** a manager has the approval queue open, **When** a new approval request is created for their email, **Then** the request appears in the queue within 2 seconds without page refresh.
2. **Given** a manager is viewing team onboarding status, **When** a team member's session transitions to a new state (e.g., PROVISIONING → COMPLETED), **Then** the status table updates within 2 seconds.
3. **Given** a manager approves a request, **When** another manager is also viewing that approval, **Then** the approval disappears from their queue or updates to "approved" within 2 seconds.
4. **Given** a manager has granted notification permission and is not viewing the portal, **When** a new approval request is created for their email, **Then** a browser push notification appears and a Teams DM is sent, alerting them to the pending approval.
5. **Given** a manager has the approval queue open, **When** an approval request escalates from level 1 to level 2 due to 4-hour SLA breach, **Then** the approval request in the queue updates to show the new escalation level and time elapsed within 2 seconds, and a Teams DM is sent to the newly assigned approvers.

---

### User Story 3 - IT Admin Monitors System Health and Audit Events Live (Priority: P3)

As an IT admin, I want the system health panel and audit log to reflect changes in real time so I can detect and respond to failures (circuit breaker trips, provisioning failures, rollback events) as they happen rather than discovering them on the next poll cycle.

**Why this priority**: While less frequent than new hire or manager interactions, real-time admin monitoring is critical during incidents. A 30-second health poll delay could mean the difference between catching a cascading failure early and discovering it after multiple sessions are affected.

**Independent Test**: Can be tested by triggering a health status change (e.g., a component going unhealthy) and confirming the admin panel reflects it within 2 seconds.

**Acceptance Scenarios**:

1. **Given** an IT admin has the system health panel open, **When** a system component's health status changes, **Then** the panel updates within 2 seconds.
2. **Given** an IT admin is viewing the audit log for a specific session, **When** a new audit entry is created for that session, **Then** the entry appears at the top of the log within 2 seconds.
3. **Given** an IT admin triggers an emergency rollback, **When** each rollback step completes, **Then** the rollback progress display updates in real time showing each completed action.
4. **Given** an IT admin views the System Health Panel, **When** real-time connections are active, **Then** the panel displays active connection count, event delivery latency (p95), and connection error rate alongside existing API/database health indicators.

---

### Edge Cases

- What happens when a user has multiple browser tabs open to different portal pages — do all tabs receive updates correctly without conflicts?
- How does the system behave when hundreds of onboarding sessions are active simultaneously and generating frequent updates? Events are batched in 500ms windows per subscription, and each user only receives events scoped to their role and context (FR-011, FR-018), limiting per-client event volume.
- What happens when the real-time connection cannot be established (e.g., corporate proxy blocks it) — does the system fall back gracefully?
- How does the system handle a user who leaves their browser tab open overnight — does the connection stay alive or gracefully reconnect?
- What happens when the server restarts — do connected clients automatically reconnect and receive the current state?
- What happens if the event bus itself fails (e.g., memory pressure) — does the provisioning pipeline continue unaffected? (FR-020: yes, event delivery is non-fatal.)
- What happens when an approval escalates while the original approver's portal is open — does the request visually update to show the new escalation level?

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST deliver onboarding session state changes to connected users within 2 seconds of the event occurring on the server, in the order they occurred (guaranteed in-order delivery per session).
- **FR-002**: The system MUST deliver provisioning task completion events (success, failure, retry) to the session owner in real time.
- **FR-003**: The system MUST deliver checklist item status changes to the session owner in real time.
- **FR-004**: The system MUST deliver new approval requests to the relevant approver in real time.
- **FR-005**: The system MUST deliver approval decisions (approve/reject) back to the session owner in real time.
- **FR-006**: The system MUST deliver system health status changes to IT admin users viewing the health panel.
- **FR-007**: The system MUST deliver new audit log entries to IT admin users who are actively viewing the audit log for that session.
- **FR-008**: The system MUST automatically reconnect when a connection is interrupted, without requiring user action.
- **FR-009**: After reconnection, the system MUST synchronize the client to the current state using an instant catch-up strategy: the UI jumps directly to the latest state and displays a brief summary toast indicating how many events were missed during disconnection. No sequential replay of missed events.
- **FR-010**: The system MUST fall back to the existing periodic polling behavior when real-time connections cannot be established.
- **FR-011**: The system MUST scope updates so that users only receive events relevant to their role and context (e.g., a new hire sees only their own session updates; a manager sees only their team's updates).
- **FR-012**: The system MUST support multiple simultaneous connections per user (e.g., multiple browser tabs) without data inconsistency.
- **FR-013**: The system MUST display a visual indicator to the user showing whether they are receiving real-time updates or have fallen back to polling.
- **FR-014**: The system MUST send browser push notifications for key events (session state reaching COMPLETED, FAILED, or PARTIALLY_COMPLETED; new approval requests; approval decisions) when the user has granted notification permission and the portal tab is not focused.
- **FR-015**: The system MUST prompt users to grant browser notification permission on first visit, with a clear explanation of what notifications they will receive. Users who decline MUST NOT be prompted again during the same session.
- **FR-016**: The system MUST trigger a Teams DM via the existing Notification Agent when key events occur (session completion, session failure, new approval request, approval escalation), regardless of whether the user has the portal open.
- **FR-017**: Browser push notifications and Teams DMs MUST NOT duplicate each other for the same event if the user is actively viewing the portal — in-browser real-time updates take precedence; push notifications fire only when the tab is backgrounded; Teams DMs fire independently as an out-of-band channel.
- **FR-018**: When multiple events occur within a 500ms window for the same subscription, the server MUST batch them into a single delivery containing all event payloads in sequence order. The client renders the batch as one coherent UI update.
- **FR-019**: The system MUST expose real-time connection operational metrics — active connection count, event delivery latency (p95), and connection error rate — in the existing System Health Panel, alongside current API and database health indicators.
- **FR-020**: Event emission and delivery MUST be non-fatal to the core provisioning pipeline. If the event bus, push notification, or SSE delivery fails, the failure MUST be logged (with correlation ID) but MUST NOT abort, delay, or roll back any provisioning operation. Event emission MUST be fire-and-forget.
- **FR-021**: The system MUST deliver approval escalation events to the relevant approvers in real time. When an approval request breaches its SLA and escalates to the next level, the newly assigned approvers MUST receive the escalation event within 2 seconds via the event bus, and the existing Notification Agent MUST send a Teams DM and email with escalation details.
- **FR-022**: The event bus MUST enable the existing Notification Agent to send end-of-onboarding manager summary emails. When a session reaches COMPLETED or PARTIALLY_COMPLETED, the Notification Agent subscribes to the corresponding state_change event and triggers the summary email with all grants provisioned, checklist status, and time-to-ready metric.
- **FR-023**: The event bus MUST enable IT ops failure alerting via PagerDuty/Opsgenie. When a provisioning task fails after retry exhaustion (task_failed event with retry_count >= max_retries), the Notification Agent MUST trigger a P1 alert including session ID, task type, target system, error message, and audit log link.

### Key Entities

- **Event**: A discrete status change that occurs during onboarding. Has a type (state_change, task_completed, task_failed, checklist_update, approval_request, approval_decision, escalation, health_change, audit_entry), a monotonically increasing sequence number per session, a timestamp, and a payload containing the changed data. Events within a session are delivered in sequence-number order.
- **Subscription**: A user's active connection to receive events. Scoped by user role and the specific resources they are viewing (e.g., a specific session ID, a specific approver email, system health).
- **Connection**: A persistent bidirectional channel between the user's browser and the server. Has a status (connected, reconnecting, disconnected, polling_fallback) visible to the user.
- **Notification Preference**: A user's opt-in/out choice for browser push notifications. Stored per user. Controls whether push notifications are sent when the portal tab is not focused. Teams DMs are always sent for key events regardless of this preference.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Status changes appear in the user's browser within 2 seconds of occurring — measured across all event types, for 95% of events under normal load.
- **SC-002**: The system supports at least 200 simultaneous real-time connections without degradation in update delivery time.
- **SC-003**: When a connection drops, the client reconnects and displays current state within 5 seconds of network recovery — 95% of the time.
- **SC-004**: Polling-based page refresh calls are reduced by at least 80% for users with active real-time connections, compared to the current polling-only behavior.
- **SC-005**: Users with active real-time connections report higher satisfaction with onboarding visibility compared to poll-only (target: 90% of users perceive updates as "instant").
- **SC-006**: The fallback to polling is seamless — users on poll-only mode experience no functional loss, only a delay in update delivery (existing 5–30 second intervals).
- **SC-007**: Zero missed events — after reconnection, the user's view is fully synchronized with the server state (no stale data persists).
- **SC-008**: IT admins can identify real-time connection issues (high error rate, latency spikes, connection drops) from the System Health Panel within 30 seconds of occurrence, without needing to access server logs.

### Assumptions

- The existing session state machine and audit logging infrastructure will emit events that the real-time system can subscribe to; no changes to the core onboarding pipeline logic are needed beyond adding event emission hooks.
- Corporate network environments may restrict certain connection types; the fallback to polling ensures universal compatibility.
- The current user base is expected to be in the low hundreds of concurrent users; the 200-connection target provides comfortable headroom.
- Authentication and authorization for real-time connections will use the same mechanisms as the existing REST endpoints.
- Event delivery is best-effort during the connection; the reconnection + sync mechanism provides the consistency guarantee.
