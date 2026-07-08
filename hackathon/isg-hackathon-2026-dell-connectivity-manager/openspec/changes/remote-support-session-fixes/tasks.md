## 1. Spec Updates

- [x] 1.1 Update SPEC.md section 2.2.2 with embedded terminal, duplicate prevention, session sync, randomized usernames
- [x] 1.2 Update version line in SPEC.md

## 2. Backend

- [x] 2.1 Add mock username pool and randomize engineer/username selection in `start_support`
- [x] 2.2 Add duplicate session prevention: return existing active session if one exists for the device
- [x] 2.3 Add `GET /devices/{device_id}/support` endpoint to retrieve active session
- [x] 2.4 Add WebSocket endpoint `/ws/terminal/{session_id}` with mock shell simulation
- [x] 2.5 Export `get_support_session_by_device` from `database.py`

## 3. Frontend

- [x] 3.1 Install xterm and xterm-addon-fit dependencies
- [x] 3.2 Add `getSupport` API call to `api.js`
- [x] 3.3 Fetch existing support session on DeviceDetail mount
- [x] 3.4 Embed xterm.js terminal widget in Remote Support section connected to WebSocket
- [x] 3.5 Clean up WebSocket connection on session end / unmount

## 4. Verify

- [x] 4.1 Restart servers and verify end-to-end
