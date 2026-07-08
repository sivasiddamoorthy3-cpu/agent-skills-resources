## MODIFIED Requirements

### Requirement: Remote Support Session

When an operator starts a remote support session for a device, the system SHALL perform RBAC authorization, provision an SSH tunnel endpoint, and return connection details so the operator can connect via PuTTY or SSH client. The session lifecycle is: Start → Provisioning → Connected → Terminated.

#### Scenario: Operator starts a remote support session

- **WHEN** an operator clicks "Start Support" on the device detail page
- **THEN** the system SHALL perform an RBAC authorization check for the current user
- **AND** provision a mock SSH tunnel with connection details
- **AND** return a session object containing: sessionId, deviceId, status, startedAt, engineer, and a `connection` object

#### Scenario: SSH connection details are returned

- **WHEN** the support session is successfully provisioned
- **THEN** the `connection` object SHALL include:
  - `host` — the SSH host (e.g., `localhost`)
  - `port` — a provisioned port in the 4400–4499 range (e.g., `4444`)
  - `username` — the authorized operator username (e.g., `support-engineer`)
  - `password` — a one-time authentication token
  - `sshCommand` — a pre-formatted SSH command string (e.g., `ssh support-engineer@localhost -p 4444`)
  - `protocol` — the connection protocol (`ssh`)
  - `expiresAt` — the session expiry timestamp (default 30 minutes from creation)

#### Scenario: Connection details displayed in UI

- **WHEN** the support session is active and connection details are available
- **THEN** the Remote Support section SHALL display:
  - Host, port, username, and one-time password
  - A "Copy SSH Command" button that copies the pre-formatted SSH command to the clipboard
  - A clickable terminal link using the `ssh://` protocol for PuTTY/terminal integration
  - The session expiry time
  - A status indicator showing the session lifecycle state

#### Scenario: RBAC authorization failure

- **WHEN** the operator does not have the `support-engineer` role
- **THEN** the system SHALL return a 403 Forbidden error
- **AND** the session SHALL NOT be provisioned

#### Scenario: Session expiry

- **WHEN** the session expiry time is reached
- **THEN** the SSH tunnel credentials are invalidated
- **AND** the session status transitions to "Expired"

#### Scenario: Operator ends the support session

- **WHEN** the operator clicks "End Session"
- **THEN** the SSH tunnel is terminated
- **AND** the session status transitions to "Ended"
- **AND** the connection details are cleared from the UI
