## MODIFIED Requirements

### Requirement: Remote Support Session

When an operator starts a remote support session for a device, the system SHALL perform RBAC authorization, provision an SSH tunnel endpoint, and return connection details. The system SHALL prevent duplicate sessions per device, support session retrieval on page load, use randomized mock usernames, and provide an embedded web terminal.

#### Scenario: Operator starts a remote support session (no existing session)

- **WHEN** an operator clicks "Start Support" and no active session exists for the device
- **THEN** the system SHALL create a new session with a randomized mock engineer name and username selected from a pool
- **AND** return the session with SSH connection details and a WebSocket terminal URL

#### Scenario: Operator starts a remote support session (existing session)

- **WHEN** an operator clicks "Start Support" and an active session already exists for the device
- **THEN** the system SHALL return the existing active session instead of creating a duplicate
- **AND** the Sessions page SHALL NOT show duplicate entries for the same device

#### Scenario: Retrieve active session on page load

- **WHEN** the DeviceDetail page loads for a device
- **THEN** the frontend SHALL call `GET /devices/{device_id}/support` to check for an existing active session
- **AND** if an active session exists, display the session details including connection info and embedded terminal
- **AND** if no active session exists, show the "Start Support" button in Inactive state

#### Scenario: Randomized mock usernames

- **WHEN** a new support session is created
- **THEN** the `engineer` and `connection.username` fields SHALL be randomly selected from a pool of at least 8 mock engineer names
- **AND** each session creation MAY produce a different username

#### Scenario: Embedded web terminal

- **WHEN** a support session is active
- **THEN** the Remote Support section SHALL display an embedded terminal widget (xterm.js) below the SSH connection details
- **AND** the terminal SHALL connect to a WebSocket endpoint at `/ws/terminal/{session_id}`
- **AND** the WebSocket endpoint SHALL simulate a mock shell that echoes commands and provides simulated diagnostic output

#### Scenario: Terminal connection succeeds without errors

- **WHEN** the operator views an active support session
- **THEN** the embedded terminal SHALL connect successfully without "Connection refused" errors
- **AND** the operator SHALL be able to type commands and see simulated responses

#### Scenario: Session state persists across navigation

- **WHEN** the operator navigates from the Sessions page to a device detail page by clicking on an active support session entry
- **THEN** the device detail page SHALL display the active session with all connection details and the embedded terminal
- **AND** the session status SHALL NOT show as "Inactive"

#### Scenario: Session auto-expiry with countdown timer

- **WHEN** a support session is active
- **THEN** the frontend SHALL display a live countdown timer showing the remaining time until `expiresAt`
- **AND** when the countdown reaches zero, the frontend SHALL automatically close the WebSocket connection, dispose the terminal, clear the session UI, and call `DELETE /devices/{device_id}/support`
- **AND** the backend SHALL check `expiresAt` on every `GET /devices/{device_id}/support` request and auto-remove expired sessions (returning 404)

#### Scenario: Operator ends the support session

- **WHEN** the operator clicks "End Session"
- **THEN** the SSH tunnel is terminated and the WebSocket connection is closed
- **AND** the session status transitions to "Ended"
- **AND** the connection details and embedded terminal are cleared from the UI
