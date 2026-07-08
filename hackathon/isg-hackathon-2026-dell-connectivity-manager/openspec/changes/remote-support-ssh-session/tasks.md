## 1. Spec Updates

- [x] 1.1 Update SPEC.md section 2.2.2 (Remote Support Assist) with SSH session provisioning, connection details, RBAC, and PuTTY/SSH integration
- [x] 1.2 Update version line in SPEC.md

## 2. Backend

- [x] 2.1 Update `backend/routers/devices.py` `start_support` endpoint to provision SSH connection details (host, port, username, password, sshCommand, protocol, expiresAt) and simulate RBAC check
- [x] 2.2 No change needed — `database.py` stores session dicts as-is (schema-less)

## 3. Frontend

- [x] 3.1 Update `DeviceDetail.jsx` Remote Support section to display SSH connection details (host, port, username, password, expiry)
- [x] 3.2 Add "Copy SSH Command" button with clipboard functionality
- [x] 3.3 Add clickable terminal link (`ssh://` protocol) for PuTTY integration
- [x] 3.4 Show session lifecycle status indicator (Connected badge, RBAC status)

## 4. Verify

- [x] 4.1 Restart servers and verify end-to-end
