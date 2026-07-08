# Feature Specification: ServiceNow Service Catalog Integration

**Feature ID**: 005  
**Feature Branch**: `005-servicenow-integration`  
**Author**: LaunchPad AI Agent Team  
**Created**: 2026-04-10  
**Status**: Implemented  
**Input**: Integrate with Dell ServiceNow (emcesm.service-now.com) to automate access provisioning requests for new hires during onboarding

---

## Overview

The ServiceNow Service Catalog Integration brings one-click access provisioning into the LaunchPad onboarding experience. New hires can browse a curated catalog of requestable services (Confluence, GitHub, Jira, and future additions), submit individual or bulk ServiceNow catalog item requests directly from the LaunchPad UI, and track the real-time status of each request as it progresses through ServiceNow's fulfillment workflow. The integration uses a protocol-based client abstraction (`ServiceNowClient` protocol) that supports seamless switching between a mock client (development/demo) and a real ServiceNow REST API client (production), with a template engine that resolves per-service request payloads from configurable JSON templates. A structured access guide derived from the team's onboarding documentation provides step-by-step ServiceNow request flows, must-read docs, laptop setup guides, and essential site links — ensuring new hires have everything they need in a single dashboard.

---

## Clarifications

### Session 2026-04-10

- Q: Should ServiceNow requests be submitted via the Service Catalog REST API or the standard Table API? → A: Service Catalog API using `order_now` for single items and cart-based `add_to_cart` / `submit_order` for bulk requests.
- Q: How should we handle development/testing without a live ServiceNow instance? → A: Protocol-based client abstraction with a `MockServiceNowClient` that simulates realistic time-based state transitions (requested → in_process → closed_complete) and a 10% deterministic rejection rate.
- Q: Should bulk requests create one ServiceNow REQ per item or one REQ for all items? → A: One REQ with multiple RITMs (Requested Items), using the cart-based submission flow.
- Q: How often should request status be polled from ServiceNow? → A: On-demand with a configurable cache TTL (default 30 seconds) to avoid excessive API calls. Status is refreshed when the user views their requests.
- Q: Should duplicate requests for the same service be allowed? → A: No. Idempotency is enforced — if a pending request (status `requested` or `in_progress`) exists for the same requester + service combination, the submission is rejected with HTTP 409.

---

## User Scenarios & Testing *(mandatory)*

### US-001 — New Hire Requests a Single ServiceNow Catalog Service (Priority: P1)

A new hire navigates to the Access Launchpad dashboard, sees a grid of available services (Confluence, GitHub, Jira), clicks "Request Access" on one of them, confirms the request in a dialog, and receives immediate feedback that the ServiceNow request was submitted. The system resolves the service's request template with the user's context (NTID, email, manager), calls the ServiceNow `order_now` API, and persists the resulting REQ/RITM numbers locally.

**Why this priority**: This is the core value proposition — eliminating the multi-step manual ServiceNow request process that new hires currently struggle with during their first week.

**Independent Test**: From the Access Launchpad, click "Request Access" on Confluence, confirm the dialog, and verify a new `sn_access_requests` record is created with status `requested`, a valid `ticket_id` (REQ number), and a valid `ritm_id` (RITM number).

**Acceptance Scenarios**:

1. **Given** the service catalog contains active services, **When** a new hire loads the Access Launchpad dashboard, **Then** all active services are displayed as tiles with name, description, icon, and a "Request Access" button.
2. **Given** a new hire clicks "Request Access" on a service, **When** they confirm in the confirmation dialog, **Then** the system submits a ServiceNow catalog item request, creates a local `sn_access_requests` record with status `requested`, and displays the ticket ID.
3. **Given** a new hire has already submitted a pending request for a service, **When** they view the dashboard, **Then** the service tile shows the pending request status instead of a "Request Access" button.

---

### US-002 — New Hire Tracks Access Request Status (Priority: P1)

A new hire views the "Request Status" section of the Access Launchpad to see the current state of all their submitted access requests. The system polls ServiceNow for updated status on each non-terminal request, maps the ServiceNow state to a LaunchPad-friendly status, and displays the results with ticket IDs and timestamps.

**Why this priority**: Without status visibility, new hires repeatedly ping their managers and IT support asking "where is my access?" — one of the top complaints during onboarding.

**Independent Test**: Submit an access request, wait 30+ seconds for the mock client to transition to `in_process`, refresh the dashboard, and verify the status updates from `requested` to `in_progress`.

**Acceptance Scenarios**:

1. **Given** a new hire has submitted access requests, **When** they view the dashboard, **Then** a "Request Status" section shows all their requests with service name, ticket ID, RITM ID, current status, and timestamps.
2. **Given** a request's cached status is older than the cache TTL (30s), **When** the dashboard loads, **Then** the system polls ServiceNow for the latest state and updates the local record.
3. **Given** ServiceNow reports a state of `in_process`, **When** the status is refreshed, **Then** the local status is mapped to `in_progress`.
4. **Given** ServiceNow reports a state of `closed_complete`, **When** the status is refreshed, **Then** the local status is mapped to `completed` and no further polling occurs for that request.
5. **Given** ServiceNow reports a state of `closed_rejected`, `closed_incomplete`, or `closed_cancelled`, **When** the status is refreshed, **Then** the local status is mapped to `failed`.

---

### US-003 — New Hire Requests All Available Services at Once (Priority: P1)

A new hire clicks the "Request All Access" button on the dashboard to submit requests for all available services in a single action. The system uses the cart-based ServiceNow API flow — adding each service to the cart, then submitting the cart — producing one REQ with multiple RITMs. Services that already have pending requests are automatically skipped.

**Why this priority**: Most new hires need all three services. A bulk action reduces onboarding friction from three separate request flows to one click.

**Independent Test**: With no existing requests, click "Request All Access", confirm the dialog, and verify three `sn_access_requests` records are created sharing the same `ticket_id` (REQ number) but with distinct `ritm_id` values.

**Acceptance Scenarios**:

1. **Given** a new hire has no pending requests, **When** they click "Request All Access" and confirm, **Then** the system submits a bulk ServiceNow cart order and creates one `sn_access_requests` record per service, all sharing the same REQ number.
2. **Given** a new hire has a pending request for GitHub, **When** they click "Request All Access", **Then** GitHub is skipped and only Confluence and Jira are included in the cart order. The response includes a `skipped` array with the reason.
3. **Given** all services already have pending requests, **When** the bulk request is submitted, **Then** the response contains an empty `requests` array and all services listed in `skipped`.

---

### US-004 — New Hire Views Guided Access Setup Page (Priority: P2)

A new hire navigates to the Access Guide section of the onboarding portal to see structured, step-by-step instructions for each ServiceNow request flow (Confluence, GitHub, Jira), along with must-read documentation links, laptop/VM setup guides (VS Code, WSL, Remote VM), and essential site bookmarks (Dell Digital Cloud, Identity Now, TrackIt, Jira, Confluence, GitHub).

**Why this priority**: Even with automated requests, new hires need to know what happens after approval (e.g., "Have to be added to DCM Organization by Tech Lead") and how to set up their development environment.

**Independent Test**: Call `GET /access-guide` and verify it returns structured JSON with `request_flows` (3 services with steps), `must_read_docs` (6 docs), `setup_guides` (3 sections), and `essential_sites` (8 sites).

**Acceptance Scenarios**:

1. **Given** a new hire accesses the access guide endpoint, **When** the response is returned, **Then** it includes the ServiceNow base URL, step-by-step request flows for Confluence, GitHub, and Jira, and post-approval instructions where applicable.
2. **Given** the access guide includes a "Confluence" request flow, **When** the new hire reads it, **Then** it contains 8 ordered steps matching the manual ServiceNow process and a post-approval note about getting added to the DCM organization docs.
3. **Given** a new hire views the setup guides, **When** the response is returned, **Then** it includes VS Code, WSL Setup, and Remote VM sections with ordered step lists.

---

### US-005 — IT Admin Manages the Service Catalog (Priority: P3)

An IT administrator can manage the service catalog by adding, deactivating, or modifying services in the `sn_service_catalog` table. Each service entry includes a name, description, icon, category, ServiceNow catalog item name, sys_id, environment URL, request template (JSONB with `{{placeholder}}` patterns), display configuration, user-editable fields, and an active flag. Changes to the catalog are immediately reflected in the dashboard.

**Why this priority**: The initial MVP ships with three seeded services, but the catalog must be extensible for future services (e.g., VPN, Kafka Control Center, TrackIt) without code changes.

**Independent Test**: Insert a new service into `sn_service_catalog` with `active=TRUE`, call `GET /services-catalog`, and verify the new service appears in the response.

**Acceptance Scenarios**:

1. **Given** an admin inserts a new service with `active=TRUE`, **When** the catalog is queried, **Then** the new service appears in the list ordered by name.
2. **Given** an admin sets a service's `active` flag to `FALSE`, **When** the catalog is queried, **Then** the deactivated service no longer appears.
3. **Given** a service has a `request_template` with `{{manager_sys_id}}` placeholders, **When** a request is submitted, **Then** the template engine resolves all placeholders using the user's context before submitting to ServiceNow.

---

### Edge Cases

- What happens when the ServiceNow API is unavailable? The system raises an HTTP 500 error. In mock mode, the mock client is always available. In real mode, the real client should implement retry logic and surface clear error messages.
- What happens when a request template contains unresolvable `{{placeholder}}` patterns? The `TemplateResolutionError` is raised, and the request is rejected with a 400 error detailing which placeholders could not be resolved.
- What happens when the mock client restarts and loses in-memory state? The `register_existing` method re-registers tickets from the database so time-based state transitions resume from the original `created_at` timestamp.
- What happens when a user submits a duplicate request for a service they already have a pending request for? The system returns HTTP 409 Conflict with a clear message. The idempotency check queries for existing records with status `requested` or `in_progress` for the same requester + service pair.
- What happens when `service_ids` in a bulk request includes invalid IDs? Invalid/inactive services are skipped and included in the `skipped` array with a reason; valid services are still processed.
- What happens when the UI loses connectivity during a bulk request? The 30-second auto-refresh interval on the dashboard will re-fetch the current state once connectivity is restored, showing any partially-completed requests.

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a `GET /services-catalog` endpoint that returns all active services from the `sn_service_catalog` table, ordered by name. When a `requester_id` query parameter is provided, each service MUST include a `has_pending_request` boolean indicating whether that requester has an in-flight request for that service.

- **FR-002**: System MUST provide a `GET /services-catalog/{service_id}` endpoint that returns a single service's details. If the service does not exist or is inactive, the endpoint MUST return HTTP 404.

- **FR-003**: System MUST provide a `POST /access-requests` endpoint that submits a single ServiceNow catalog item request. The endpoint MUST resolve the service's `request_template` using the requester's context (NTID, email, full name, user sys_id, manager sys_id), call the ServiceNow `order_now` API, persist the resulting REQ/RITM numbers in `sn_access_requests`, and return the created record with HTTP 201.

- **FR-004**: System MUST provide a `POST /access-requests/bulk` endpoint that submits multiple ServiceNow catalog item requests using the cart-based flow (`add_to_cart` per item, then `submit_order`). The endpoint MUST produce one REQ with multiple RITMs, skip services with existing pending requests, and return both the created records and a `skipped` array.

- **FR-005**: System MUST provide a `GET /access-requests` endpoint that returns all access requests for a given `requester_id`, joining with the service catalog to include service names. Non-terminal requests (status not `completed` or `failed`) MUST have their status refreshed from ServiceNow if the cached status is older than the configurable TTL.

- **FR-006**: System MUST implement a template engine that recursively resolves `{{placeholder}}` patterns in JSON template structures (dicts, lists, strings). Unresolved placeholders MUST raise a `TemplateResolutionError` with details of which placeholders failed.

- **FR-007**: System MUST implement a `ServiceNowClient` protocol with five methods: `order_now`, `add_to_cart`, `submit_order`, `get_request_status`, and `get_item_status`. The active implementation MUST be selected via the `SERVICENOW_MODE` environment variable (`mock` or `real`), defaulting to `mock`.

- **FR-008**: System MUST provide a `MockServiceNowClient` that generates realistic REQ/RITM numbers (e.g., `REQ0012345`, `RITM0067890`), simulates time-based state transitions (0-30s: `requested`, 30-150s: `in_process`, 150s+: `closed_complete`), and deterministically rejects 10% of requests based on a hash of the REQ number.

- **FR-009**: System MUST provide a `GET /access-guide` endpoint that returns structured onboarding guide data including: ServiceNow base URL, step-by-step request flows for each service (with post-approval instructions), must-read documentation links, laptop/VM setup guides, and essential site bookmarks.

- **FR-010**: System MUST map ServiceNow states to LaunchPad statuses using the following mapping: `requested` → `requested`, `in_process` → `in_progress`, `closed_complete` → `completed`, `closed_rejected` / `closed_incomplete` / `closed_cancelled` → `failed`. Unknown states MUST preserve the current status with a warning log.

- **FR-011**: System MUST enforce status caching with a configurable TTL (default 30 seconds, via `STATUS_CACHE_TTL_SECONDS` environment variable). Requests whose `updated_at` timestamp is within the TTL window MUST NOT trigger a ServiceNow API call.

- **FR-012**: System MUST enforce request idempotency: submitting a request for a service when a pending request (`requested` or `in_progress` status) already exists for the same requester MUST return HTTP 409 Conflict for single requests and skip the service with a reason in the `skipped` array for bulk requests.

### Non-Functional Requirements

- **NFR-001**: The `GET /services-catalog` endpoint MUST respond within 200ms under normal load (fewer than 50 concurrent users).
- **NFR-002**: The `POST /access-requests` endpoint MUST complete the full submit-and-persist cycle within 2 seconds, including the ServiceNow API call.
- **NFR-003**: The mock client MUST produce deterministic, reproducible state transitions to enable reliable end-to-end testing and demos.
- **NFR-004**: The template engine MUST handle arbitrarily nested JSON structures without recursion depth issues for templates up to 10 levels deep.
- **NFR-005**: The UI dashboard MUST auto-refresh service and request data every 30 seconds to provide near-real-time status updates without manual page reload.
- **NFR-006**: The ServiceNow client protocol abstraction MUST allow adding a new client implementation (e.g., `RealServiceNowClient`) without modifying any existing business logic or route code.
- **NFR-007**: All ServiceNow request/response payloads MUST be persisted in the `request_payload` and `response_payload` JSONB columns for audit and debugging purposes.
- **NFR-008**: Database queries on `sn_access_requests` MUST use indexes on `requester_id`, `service_id`, and `status` columns for efficient lookups.

---

## Data Model

### `sn_service_catalog` Table

Defines the requestable services available through the LaunchPad onboarding portal.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | `SERIAL` | `PRIMARY KEY` | Auto-incrementing service identifier |
| `name` | `VARCHAR(100)` | `NOT NULL` | Display name (e.g., "Confluence", "GitHub", "Jira") |
| `description` | `TEXT` | | Human-readable description of the service |
| `icon` | `VARCHAR(50)` | `DEFAULT 'box'` | Lucide icon name for UI rendering |
| `category` | `VARCHAR(50)` | `DEFAULT 'application'` | Service category for grouping |
| `servicenow_catalog_item` | `VARCHAR(100)` | `NOT NULL` | ServiceNow catalog item name (e.g., "Confluence-TechOps") |
| `servicenow_item_sys_id` | `VARCHAR(64)` | | ServiceNow catalog item sys_id for API calls |
| `environment_url` | `VARCHAR(255)` | | URL of the service environment |
| `request_template` | `JSONB` | `NOT NULL` | JSON template with `{{placeholder}}` patterns for request payload |
| `display_config` | `JSONB` | | Optional UI display configuration |
| `user_editable_fields` | `TEXT[]` | `DEFAULT '{}'` | List of fields the user can customize before submission |
| `active` | `BOOLEAN` | `DEFAULT TRUE` | Soft-delete flag; inactive services are excluded from queries |
| `created_at` | `TIMESTAMP` | `DEFAULT NOW()` | Record creation timestamp |

**Seed Data** (3 MVP services):
- **Confluence** (`Confluence-TechOps`): Wiki/docs platform — template includes application name, action type "New Account (Dell Internal)", environment `confluence.cec.lab.emc.com`, manager watchlist
- **GitHub** (`Github-TechOps`): Source code repos — template includes application name, action type "Access Request", application URL `https://eos2git.cec.lab.emc.com/`, manager watchlist
- **Jira** (`Jira-TechOps`): Project tracking — template includes application name, action type "New Account (Dell Internal)", environment `jira.cec.lab.emc.com`, manager watchlist

### `sn_access_requests` Table

Tracks individual ServiceNow ticket submissions and their lifecycle status.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | `SERIAL` | `PRIMARY KEY` | Auto-incrementing request identifier |
| `requester_id` | `VARCHAR(100)` | `NOT NULL` | Employee ID of the requester |
| `service_id` | `INTEGER` | `REFERENCES sn_service_catalog(id) ON DELETE CASCADE` | FK to the requested service |
| `ticket_id` | `VARCHAR(50)` | | ServiceNow REQ number (e.g., "REQ0012345") |
| `ritm_id` | `VARCHAR(50)` | | ServiceNow RITM number (e.g., "RITM0067890") |
| `status` | `VARCHAR(20)` | `CHECK (status IN ('requested','in_progress','completed','failed')) DEFAULT 'requested'` | LaunchPad-mapped status |
| `servicenow_state` | `VARCHAR(50)` | | Raw ServiceNow state string |
| `request_payload` | `JSONB` | | Resolved template payload sent to ServiceNow |
| `response_payload` | `JSONB` | | Full response received from ServiceNow |
| `created_at` | `TIMESTAMP` | `DEFAULT NOW()` | Record creation timestamp |
| `updated_at` | `TIMESTAMP` | `DEFAULT NOW()` | Last status update timestamp |

**Indexes**:
- `idx_sn_access_requests_requester` on `requester_id` — fast lookup by employee
- `idx_sn_access_requests_service` on `service_id` — fast lookup by service
- `idx_sn_access_requests_status` on `status` — fast filtering by request state

---

## API Contracts

All endpoints are served under the `/services-catalog` and `/access-requests` route prefixes, tagged as `service-catalog`. Full contract details including request/response schemas are documented in [`contracts/service-catalog-api.md`](./contracts/service-catalog-api.md).

### Endpoint Summary

| Method | Path | Description | Status |
|--------|------|-------------|--------|
| `GET` | `/services-catalog` | List all active catalog services | 200 |
| `GET` | `/services-catalog/{service_id}` | Get a single service by ID | 200 / 404 |
| `POST` | `/access-requests` | Submit a single access request | 201 / 400 / 404 / 409 |
| `POST` | `/access-requests/bulk` | Submit bulk access requests (cart flow) | 201 / 400 |
| `GET` | `/access-requests` | List requests for a requester (with auto-refresh) | 200 |
| `GET` | `/access-guide` | Get structured onboarding access guide | 200 |

---

## State Diagram

### Access Request Lifecycle

```mermaid
stateDiagram-v2
    [*] --> requested : User submits request<br/>(POST /access-requests or /bulk)

    requested --> in_progress : ~30s pass<br/>(SN state: in_process)
    requested --> failed_early : ~10% rejection rate<br/>(SN: closed_rejected, deterministic hash)

    in_progress --> completed : ~2.5 min pass<br/>(SN: closed_complete)
    in_progress --> failed_late : SN: closed_incomplete<br/>or closed_cancelled

    state "failed" as failed_early
    state "failed" as failed_late

    completed --> [*]
    failed_early --> [*]
    failed_late --> [*]

    note right of requested : Initial state after<br/>order_now / submit_order
    note right of in_progress : SN state: in_process
    note right of completed : SN state: closed_complete
```

### State Mapping Table

| ServiceNow State | LaunchPad Status | Terminal? |
|------------------|-----------------|-----------|
| `requested` | `requested` | No |
| `in_process` | `in_progress` | No |
| `closed_complete` | `completed` | Yes |
| `closed_rejected` | `failed` | Yes |
| `closed_incomplete` | `failed` | Yes |
| `closed_cancelled` | `failed` | Yes |
| *(unknown)* | *(preserve current)* | No |

### Status Refresh Flow

```mermaid
flowchart TD
    A["Dashboard loads"] --> B["GET /access-requests"]
    B --> C["For each non-terminal request"]
    C --> D{"updated_at < TTL ago?"}
    D -->|No| E["Return cached status"]
    D -->|Yes| F["Poll SN client<br/>(get_request_status)"]
    F --> G["Map SN state →<br/>LaunchPad status"]
    G --> H["UPDATE sn_access_requests<br/>SET status, servicenow_state,<br/>updated_at = NOW()"]
    H --> I["Return updated status"]
```

---

## Key Entities

- **SNServiceCatalog**: A requestable service entry in the catalog — name, description, ServiceNow catalog item identifier, request template with placeholder patterns, and active/inactive flag. Backed by the `sn_service_catalog` table.
- **SNAccessRequest**: A submitted access request ticket — tracks the requester, target service, ServiceNow REQ/RITM numbers, current status (mapped from ServiceNow state), and full request/response payloads. Backed by the `sn_access_requests` table.
- **ServiceNowClient (Protocol)**: The swappable client interface with five async methods: `order_now`, `add_to_cart`, `submit_order`, `get_request_status`, `get_item_status`. Implementations: `MockServiceNowClient` (dev/demo), `RealServiceNowClient` (production).
- **MockServiceNowClient**: In-memory mock with realistic REQ/RITM generation, time-based state transitions, 10% deterministic rejection, cart management, and `register_existing` for persistence recovery after restart.
- **TemplateEngine**: Resolves `{{placeholder}}` patterns in nested JSON structures. Context is built from user data (NTID, email, full name, user sys_id, manager sys_id). Raises `TemplateResolutionError` for unresolvable placeholders.
- **AccessRequestService**: Business logic orchestrator — coordinates template resolution, client calls, DB persistence, idempotency checks, and cached status refresh.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A new hire can request access to all three MVP services (Confluence, GitHub, Jira) in under 30 seconds using the "Request All Access" button, compared to the previous manual process averaging 15+ minutes per service.
- **SC-002**: 100% of submitted requests are persisted with valid REQ/RITM numbers in the `sn_access_requests` table, with complete request/response payload audit trails.
- **SC-003**: Request status reflects the current ServiceNow state within 30 seconds of the user viewing their requests (one cache TTL cycle).
- **SC-004**: The mock client produces deterministic, testable state transitions — all end-to-end tests pass without flakiness related to timing.
- **SC-005**: Duplicate request submissions are blocked with HTTP 409 — zero duplicate ServiceNow tickets are created for the same requester + service pair.
- **SC-006**: The access guide endpoint returns complete structured data for all three request flows, six must-read docs, three setup guides, and eight essential sites.
- **SC-007**: The system supports adding new services to the catalog via database INSERT without any code changes — new services appear on the dashboard immediately.

---

## Dependencies & Integration Points

### Internal Dependencies

| Dependency | Purpose | Interface |
|------------|---------|-----------|
| PostgreSQL Database | Persistence for `sn_service_catalog` and `sn_access_requests` tables | asyncpg via `src/db/` |
| Migration 006 | Schema creation and MVP seed data | `src/db/migrations/006_servicenow_catalog.sql` |
| API Schemas | Pydantic models for request/response validation | `src/api/schemas.py` (SN* classes) |
| FastAPI Router | HTTP endpoint registration | `src/api/routes/service_catalog.py` |
| Database Dependency Injection | DB pool access via `get_db` | `src/api/deps.py` |

### External Dependencies

| Dependency | Purpose | Interface |
|------------|---------|-----------|
| ServiceNow REST API | Production catalog item ordering and status tracking | `ServiceNowClient` protocol → `RealServiceNowClient` |
| ServiceNow Instance | Dell EMC ServiceNow (`emcesm.service-now.com`) | HTTPS REST API |

### UI Components

| Component | File | Purpose |
|-----------|------|---------|
| `AccessRequestDashboard` | `src/ui/src/components/access/AccessRequestDashboard.tsx` | Main dashboard: service grid, request status, bulk actions |
| `ServiceTile` | `src/ui/src/components/access/ServiceTile.tsx` | Individual service card with request action |
| `ConfirmationDialog` | `src/ui/src/components/access/ConfirmationDialog.tsx` | Single request confirmation modal |
| `RequestAllDialog` | `src/ui/src/components/access/RequestAllDialog.tsx` | Bulk request confirmation modal |
| `RequestStatusCard` | `src/ui/src/components/access/RequestStatusCard.tsx` | Individual request status display |

### Configuration

| Environment Variable | Default | Description |
|---------------------|---------|-------------|
| `SERVICENOW_MODE` | `mock` | Client implementation: `mock` or `real` |
| `STATUS_CACHE_TTL_SECONDS` | `30` | Seconds before re-polling ServiceNow for status |

---

## Assumptions

- The Dell EMC ServiceNow instance (`emcesm.service-now.com`) provides a Service Catalog REST API compatible with the `order_now` / cart-based ordering pattern. Configuration details (instance URL, credentials, OAuth tokens) will be provided for production deployment.
- The three MVP services (Confluence-TechOps, GitHub-TechOps, Jira-TechOps) are available as catalog items in the ServiceNow instance with matching sys_ids.
- New hires are identified by their employee ID (NTID), which serves as the `requester_id` across the system.
- Manager sys_ids for the `{{manager_sys_id}}` template placeholder will be resolved from the user's profile data. In mock mode, synthetic sys_ids are generated.
- The Access Guide content (step-by-step flows, must-read docs, setup guides, essential sites) is hardcoded in the route handler for the MVP. Future iterations may source this from a CMS or database.
- The UI uses a hardcoded requester ID (`new-hire-001`) for the MVP demo. Production will integrate with the authenticated session's employee ID.
- The mock client's in-memory state is lost on server restart. The `register_existing` mechanism re-hydrates state from the database for continuity but will re-derive state transitions from the original `created_at` timestamp.
