## Context

The Dell Connectivity Manager currently supports starting a "Remote Support" session for a device, but the session only returns a session ID and timestamp — no actionable connection details. Operators have no way to actually connect to the device for troubleshooting. The feature needs to provision an SSH tunnel endpoint and return connection details so the operator can open a PuTTY/SSH client and interact with the device.

Current flow: Click "Start Support" → backend creates session record → frontend shows session ID and "End Session" button.

Desired flow: Click "Start Support" → backend performs RBAC check → provisions SSH tunnel → returns connection details (host, port, username, one-time password) → frontend displays connection info with copy-to-clipboard and terminal link.

## Goals / Non-Goals

**Goals:**
- Extend the `POST /devices/{device_id}/support` endpoint to return SSH connection details
- Simulate RBAC authorization check before provisioning the session
- Display connection details (host, port, username, one-time auth token) in the UI
- Provide "Copy SSH Command" functionality for quick clipboard copy
- Provide a clickable terminal link (`ssh://` protocol) for PuTTY integration
- Show session status lifecycle: Provisioning → Connected → Terminated
- Show expiry time for the SSH tunnel (configurable, default 30 min)

**Non-Goals:**
- Actual SSH server implementation (this is a prototype with mock data)
- Real RBAC/authentication system (simulated with mock roles)
- Persistent SSH tunnel infrastructure
- WebSocket-based terminal emulator in the browser *(superseded by `remote-support-session-fixes` change — embedded xterm.js terminal was later implemented)*

## Decisions

### 1. Mock SSH tunnel provisioning

**Decision**: The backend will simulate SSH tunnel provisioning by generating mock connection details (localhost, random port in 4400-4499 range, one-time password).

**Rationale**: This is a prototype — real SSH infrastructure is out of scope. The mock data demonstrates the UX flow and can be replaced with real provisioning later.

**Alternatives considered**:
- Embedding an xterm.js terminal in the browser — too complex for prototype, and the user specifically asked for PuTTY/SSH client integration.
- WebSocket proxy to a real SSH server — requires infrastructure not available in prototype.

### 2. RBAC simulation

**Decision**: The backend will check a simulated role (`support-engineer`) before provisioning. The mock always passes for the demo user.

**Rationale**: Demonstrates the authorization flow without real identity infrastructure. The check point is clear for future real RBAC integration.

### 3. Connection details in session response

**Decision**: Extend the support session response payload to include `connection` object with `host`, `port`, `username`, `password`, `sshCommand`, `expiresAt`, and `protocol` fields.

**Rationale**: All information needed for the operator to connect is returned in a single API call. The `sshCommand` is pre-formatted for easy copy-paste.

### 4. Frontend display approach

**Decision**: Show connection details inline in the Remote Support card — no modal or separate page. Include a copy button for the SSH command and a clickable `ssh://` link.

**Rationale**: Keeps the operator in context on the device detail page. The inline approach matches the existing SAC session display pattern.

## Risks / Trade-offs

- **[Mock data only]** → Clearly label the feature as "simulated" in the UI; architecture supports swapping in real SSH provisioning.
- **[SSH protocol link may not work on all OS]** → Provide the raw SSH command as fallback with copy-to-clipboard.
- **[One-time password visible in UI]** → Acceptable for prototype; production would use short-lived tokens with server-side validation.
