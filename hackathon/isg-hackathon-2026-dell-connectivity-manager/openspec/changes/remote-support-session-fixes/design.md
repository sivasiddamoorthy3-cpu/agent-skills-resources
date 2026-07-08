## Context

The Remote Support SSH session feature was implemented but has 5 issues:
1. Static username (`support-engineer`) every time — needs randomized mock data.
2. External PuTTY/SSH connections get "Connection refused" — no real SSH server exists.
3. Clicking "Start Support" always creates a new session, causing duplicates in the Sessions page.
4. Navigating from Sessions page to DeviceDetail page resets the support session state to "Inactive" because the page doesn't fetch existing sessions on load.
5. Need an embedded terminal experience so operators don't leave the page.

## Goals / Non-Goals

**Goals:**
- Randomize mock engineer names and SSH usernames from a pool of realistic values.
- Add a WebSocket endpoint that acts as a mock shell (echoes commands, simulates device diagnostics output).
- Embed a terminal widget (xterm.js) in the DeviceDetail Remote Support section that connects to the WebSocket.
- Prevent duplicate support sessions: if a session already exists for a device, return it instead of creating a new one.
- Add `GET /devices/{device_id}/support` endpoint to retrieve the active session for a device.
- On DeviceDetail mount, fetch any existing active support session and populate the UI.

**Non-Goals:**
- Real SSH server or shell execution — the WebSocket endpoint simulates responses.
- Persistent terminal history across page refreshes.
- Multi-session support for the same device (only one active session per device).

## Decisions

### 1. Mock username pool

**Decision**: Maintain a list of 10 realistic mock engineer names. Randomly select one per session for both `engineer` and `connection.username`.

**Rationale**: Simple, no dependencies, provides visual variety in demos.

### 2. WebSocket mock terminal

**Decision**: Add a FastAPI WebSocket endpoint at `/ws/terminal/{session_id}` that accepts text commands and returns simulated output (echoed commands, mock diagnostics, help text).

**Rationale**: Eliminates the "Connection refused" error entirely. The terminal lives in-page via xterm.js connected to the WebSocket. No external PuTTY needed (though the SSH command/link remains as a secondary option).

**Alternatives considered**:
- Starting a real SSH server on the provisioned port — too complex and a security risk for a prototype.
- iframe to a web-based SSH client — requires external infrastructure.

### 3. Duplicate session prevention

**Decision**: In `POST /devices/{device_id}/support`, check `_support_sessions` for an existing active session for that device. If found, return it (200 OK) instead of creating a new one.

**Rationale**: Simplest fix — idempotent POST. The frontend doesn't need to change its call pattern.

### 4. Session state sync on page load

**Decision**: Add `GET /devices/{device_id}/support` that returns the active session or 404. DeviceDetail calls this on mount and populates `supportSession` state.

**Rationale**: The DeviceDetail component currently only sets `supportSession` from the POST response. On navigation from Sessions page, the state is null. Fetching on mount fixes this.

### 5. Embedded terminal placement

**Decision**: Show the xterm.js terminal inline below the SSH connection details in the Remote Support card. Auto-connect when a session is active.

**Rationale**: Keeps everything in context. The terminal is the primary interaction, with SSH command/PuTTY link as fallback.

## Risks / Trade-offs

- **[xterm.js bundle size]** → Acceptable for prototype; adds ~200KB gzipped.
- **[WebSocket mock is not a real shell]** → Clearly labeled; provides enough interactivity for demos.
- **[Idempotent POST]** → Slightly non-standard REST (POST returning existing resource), but acceptable for prototype simplicity.
