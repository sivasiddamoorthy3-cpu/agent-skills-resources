## CHANGED Requirements

### Requirement: Entitlement matrix listing with optional filters
The `GET /api/entitlements` endpoint SHALL support optional query parameters `role`, `business_unit`, and `team`. When all three are provided, it SHALL return exact matches. When only some filters are provided, it SHALL return all active entitlements matching the provided filters using partial/wildcard matching. When no filters are provided, it SHALL return all active entitlements. The repository SHALL expose a `list_all` method that accepts optional filter parameters and uses SQL `ILIKE` or `IS NULL` matching.

## ADDED Requirements

### Requirement: IAM group membership provisioning
The system SHALL add new hires to IAM SSO groups as defined by the entitlement matrix for their role, team, and BU. Each IAM provisioning task MUST be recorded in `provisioning_tasks` with an idempotency key before execution. The system MUST verify group membership after assignment.

#### Scenario: Standard IAM group assignment
- **WHEN** the Access Provisioning Agent executes an IAM group task approved by the Compliance Agent
- **THEN** the user is added to the specified SSO group, the task status is set to `completed`, and the action is logged in `audit_log`

#### Scenario: Idempotent retry — already a member
- **WHEN** the same IAM group task is triggered again (e.g., after a network failure)
- **THEN** the system detects the existing `completed` idempotency key and skips execution, returning the cached result

### Requirement: GitHub repository access and SSH key provisioning
The system SHALL grant GitHub repository access and team membership to new hires per the entitlement matrix. The system MUST generate an SSH key pair, store the public key in the user's GitHub profile, and deliver the private key securely via Teams DM. Repository access levels (read/write/admin) MUST match the entitlement matrix exactly.

#### Scenario: GitHub repo access granted
- **WHEN** the Access Provisioning Agent executes a GitHub repo task
- **THEN** the user is added to the specified repository with the correct access level and the task is logged

#### Scenario: SSH key generated and delivered
- **WHEN** GitHub provisioning completes
- **THEN** an SSH key pair is generated, the public key is added to the user's GitHub account, and the private key is delivered via Teams DM with usage instructions

### Requirement: VM provisioning via Nexus Infrastructure Management (Ubuntu & OpenSUSE)
The system SHALL provision VMs for new hires via Dell's Nexus Infrastructure Management platform (https://nexus.cec.delllabs.net/infrastructure/infrastructure-management). Supported OS images are **Ubuntu 24.04 / 22.04** and **OpenSUSE Leap 15.x**. The OS type SHALL be auto-detected from the Nexus image name and confirmed via SSH probe of `/etc/os-release`. The system MUST support three authentication methods: (1) REST API via Bearer token (`NexusTool`), (2) browser automation via Playwright + Xvfb with Okta SSO (`NexusBrowserTool`), and (3) cookie-based authentication (`nexus_cookie_auth.py`). The system MUST deliver the VM IP address and SSH credentials to the new hire via Teams DM upon successful provisioning.

#### Scenario: VM provisioned successfully via REST API
- **WHEN** the Access Provisioning Agent submits a VM provisioning request to the Nexus backoffice API with a valid Bearer token
- **THEN** a VM is created with the specified image, the IP address and SSH credentials are retrieved, and delivered to the new hire via Teams DM

#### Scenario: VM provisioned via browser automation
- **WHEN** the system uses browser automation to create a reservation through the Nexus portal with Okta SSO login
- **THEN** the reservation is submitted, the VM IP is auto-detected from the portal, and credentials are delivered to the new hire

#### Scenario: VM provisioning fails — compensation triggered
- **WHEN** Nexus Infrastructure Management returns an error after retry exhaustion
- **THEN** the provisioning task is marked `failed`, saga compensation is triggered for previously completed tasks, and IT ops is notified

### Requirement: VM environment setup via SSH
After VM provisioning, the system SHALL automate installation of the full development environment on the remote VM via SSH using the `VMSetup` tool (`src/tools/vm_setup.py`). Installed software includes: system packages, Dell CA certificates, Git, Docker + Compose v2, Python 3, Java 21 + Maven, Go, Node.js (via nvm), kubectl, and Kafka CLI tools. The setup SHALL use `OSConfig` dataclasses for OS-specific package names and paths. The setup MUST support checkpoint-based resume via `setup_checkpoint.json` and probe-based detection of already-installed software.

#### Scenario: Full environment setup succeeds
- **WHEN** the VMSetup tool connects to the VM via SSH and runs all setup steps
- **THEN** all software is installed, verified, and an environment summary is printed

#### Scenario: Setup resumed after interruption
- **WHEN** the SSH connection drops or the script is interrupted mid-setup
- **THEN** re-running the setup detects the checkpoint file and resumes from the last completed step

### Requirement: Microsoft Teams channel membership
The system SHALL add new hires to the appropriate Microsoft Teams channels as defined by the entitlement matrix. The system MUST also post a welcome message in each channel upon successful membership addition.

#### Scenario: Teams channel membership added
- **WHEN** the Access Provisioning Agent executes a Teams channel task
- **THEN** the user is added to the channel, a welcome message is posted, and the task is logged

### Requirement: Idempotent provisioning with circuit breaker
All provisioning tasks MUST use idempotency keys in the format `{session_id}:{task_type}:{target_resource}`. The system MUST implement a circuit breaker per external system that opens after 5 consecutive failures and enters half-open state after 60 seconds. Retry policy: max 3 retries with exponential backoff (1s, 4s, 16s).

#### Scenario: Circuit breaker opens after repeated failures
- **WHEN** 5 consecutive calls to the same external system fail
- **THEN** the circuit breaker opens, subsequent calls fail immediately with a circuit-open error, and a P2 alert is sent to IT ops

#### Scenario: Circuit breaker recovers
- **WHEN** 60 seconds have elapsed since the circuit opened
- **THEN** the circuit enters half-open state and allows one test request; if successful, the circuit closes
