## Why

The Remote Support SSH session feature has several UX and functional issues: duplicate sessions are created for the same device, session state is lost when navigating between pages, usernames are static instead of varied mock data, and the SSH connection is refused because there's no actual terminal endpoint. These fixes are critical for a coherent demo experience.

## What Changes

- **Random mock usernames** — The backend generates varied mock engineer/username values from a pool instead of always assigning the same static user.
- **Embedded web terminal** — The frontend embeds an in-page terminal (via WebSocket-backed mock shell) so operators can interact without needing an external PuTTY client. Eliminates the "Connection refused" error.
- **Duplicate session prevention** — The backend returns the existing active session for a device instead of creating a new one, preventing duplicates in the Sessions page.
- **Session state sync** — The DeviceDetail page fetches existing active sessions on load, so navigating from the Sessions page correctly shows the active session instead of "Inactive".
- **GET endpoint for device sessions** — New backend endpoint `GET /devices/{device_id}/support` to retrieve the active support session for a device.

## Capabilities

### New Capabilities

_None._

### Modified Capabilities

- `device-monitoring`: Remote Support session management gains duplicate prevention, session state retrieval on page load, randomized mock usernames, and embedded web terminal.

## Impact

- `backend/routers/devices.py` — Add GET support session endpoint, add duplicate check in POST, randomize mock usernames.
- `backend/main.py` — Add WebSocket endpoint for mock terminal.
- `frontend/src/pages/DeviceDetail.jsx` — Fetch existing session on load, embed web terminal component.
- `frontend/src/services/api.js` — Add `getSupport` API call.
- `frontend/package.json` — Add `xterm` and `xterm-addon-fit` dependencies for embedded terminal.
- `SPEC.md` — Update section 2.2.2 with embedded terminal, duplicate prevention, session sync.
