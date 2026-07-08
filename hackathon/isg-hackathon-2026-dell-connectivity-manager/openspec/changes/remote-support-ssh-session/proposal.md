## Why

When operators click "Start Support" on the device detail page, a remote support session is created but provides no actionable connection details. Operators need to actually connect to the device for troubleshooting — the session should provision SSH/terminal access and display connection details (host, port, credentials) so the operator can open a PuTTY or SSH client and interact with the device directly. The system must handle authorization/RBAC transparently so the operator doesn't need to manage credentials manually.

## What Changes

- When "Start Support" is clicked, the backend provisions a mock SSH tunnel session with connection details (host, port, username, auth token/password).
- The backend handles RBAC authorization checks and returns a ready-to-use SSH connection endpoint (e.g., `localhost:4444`).
- The frontend displays the SSH connection details (host, port, username, one-time password) in the Remote Support section after session creation.
- A "Copy SSH Command" button allows operators to quickly copy the `ssh` command to clipboard.
- A "Open Terminal" link/button provides a clickable `ssh://` protocol link for PuTTY/terminal integration.
- Session details include connection status, provisioned port, and expiry time.
- The session lifecycle is extended: Start → Provisioning → Connected → Terminate.

## Capabilities

### New Capabilities

_None — this enhances an existing capability._

### Modified Capabilities

- `device-monitoring`: The Remote Support management section gains SSH session provisioning with connection details, RBAC authorization, and terminal access information displayed in the UI.

## Impact

- `backend/routers/devices.py` – Update `start_support` endpoint to return SSH connection details (host, port, username, auth token, expiry).
- `backend/database.py` – Extend support session model to include SSH connection fields.
- `frontend/src/pages/DeviceDetail.jsx` – Update Remote Support UI to display connection details, copy command button, and terminal link.
- `SPEC.md` – Update section 2.2.2 (Remote Support Assist) with SSH session provisioning details.
