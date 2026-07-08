# Device Management – Spec

## ADDED Requirements

### Requirement: SAC On-Demand

The system shall allow authorized operators to trigger a Special Administration Console (SAC) session to any managed device on demand.

#### Scenario: Operator triggers SAC session

- **WHEN** an authorized operator clicks "Start SAC" on a device detail page
- **THEN** a SAC session request is sent to the device
- **AND** the session status is displayed as "Starting"
- **AND** an audit log entry is created with operator identity and timestamp

#### Scenario: SAC session is active

- **WHEN** a SAC session is successfully established
- **THEN** the session status changes to "Active"
- **AND** a session timer is displayed

#### Scenario: SAC session idle timeout

- **WHEN** a SAC session has been idle for longer than the configured timeout (default: 15 min)
- **THEN** the session is automatically terminated
- **AND** an audit log entry records the timeout termination

#### Scenario: Operator terminates SAC session

- **WHEN** an operator clicks "End Session"
- **THEN** the SAC session is terminated
- **AND** an audit log entry records the manual termination

### Requirement: Remote Support Assist

The system shall enable support engineers to initiate remote troubleshooting sessions with managed devices, with SSH session provisioning, an embedded web terminal, duplicate session prevention, randomized mock usernames, and session state synchronization across pages.

#### Scenario: Support engineer starts remote session

- **WHEN** a support engineer clicks "Start Support" on a device with no existing session
- **THEN** the system performs RBAC authorization (mock: `support-engineer` role)
- **AND** provisions a mock SSH tunnel with connection details (host, port, username, one-time password, SSH command, expiry)
- **AND** the username is randomly selected from a pool of 10 mock engineer identities
- **AND** the session status is set to "Connected"
- **AND** an audit trail entry is created

#### Scenario: Duplicate session prevention

- **WHEN** a support engineer clicks "Start Support" on a device that already has an active session
- **THEN** the system returns the existing session instead of creating a duplicate
- **AND** no new session is created

#### Scenario: Session state sync on page load

- **WHEN** a user navigates to the DeviceDetail page for a device with an active support session
- **THEN** the frontend fetches the existing session via `GET /devices/{device_id}/support`
- **AND** the session details and embedded terminal are displayed immediately

#### Scenario: Embedded web terminal

- **WHEN** a support session is active
- **THEN** an xterm.js terminal widget is rendered inline in the Remote Support section
- **AND** the terminal connects via WebSocket to `/ws/terminal/{session_id}`
- **AND** the mock shell supports commands: help, whoami, uptime, hostname, ifconfig, dmesg, top, df, free, exit

#### Scenario: Support engineer collects logs

- **WHEN** a support engineer requests log collection during a remote session
- **THEN** the system retrieves the latest logs from the device
- **AND** logs are displayed in the support interface

#### Scenario: Session auto-expiry

- **WHEN** a support session's `expiresAt` timestamp is reached
- **THEN** the backend automatically removes the session on the next retrieval attempt (returning 404)
- **AND** the frontend countdown timer reaches zero
- **AND** the WebSocket connection is closed and the terminal is disposed
- **AND** the session UI is cleared and the user sees an "expired" notification
- **AND** the backend DELETE endpoint is called to clean up server-side state

#### Scenario: Remote session ends

- **WHEN** a remote support session is ended (manually or by expiry)
- **THEN** the WebSocket connection and terminal are cleaned up
- **AND** all actions taken during the session are recorded in the audit trail
- **AND** SSH tunnel credentials are invalidated
