# API Contract: ServiceNow Service Catalog & Access Requests

**Feature ID**: 005  
**Base Path**: `/api` (all paths relative to the API root)  
**Tag**: `service-catalog`  
**Status**: Implemented

---

## Table of Contents

1. [GET /services-catalog](#1-get-services-catalog)
2. [GET /services-catalog/{service_id}](#2-get-services-catalogservice_id)
3. [POST /access-requests](#3-post-access-requests)
4. [POST /access-requests/bulk](#4-post-access-requestsbulk)
5. [GET /access-requests](#5-get-access-requests)
6. [GET /access-guide](#6-get-access-guide)

---

## 1. GET /services-catalog

List all active services from the ServiceNow catalog.

### Request

| Parameter | In | Type | Required | Description |
|-----------|----|------|----------|-------------|
| `requester_id` | query | `string` | No | Employee ID to check for pending requests per service |

### Response `200 OK`

Returns an array of `SNServiceResponse` objects.

```json
[
  {
    "id": 1,
    "name": "Confluence",
    "description": "Wiki and documentation platform for team collaboration. Required for accessing DCM Architecture docs, Developer Getting Started guides, and team knowledge bases.",
    "icon": "book-open",
    "category": "application",
    "environment_url": "confluence.cec.lab.emc.com",
    "servicenow_catalog_item": "Confluence-TechOps",
    "user_editable_fields": [],
    "has_pending_request": false
  },
  {
    "id": 2,
    "name": "GitHub",
    "description": "Source code repository and version control. Required for accessing DCM organization repos, code reviews, and CI/CD pipelines.",
    "icon": "git-branch",
    "category": "application",
    "environment_url": "https://eos2git.cec.lab.emc.com/",
    "servicenow_catalog_item": "Github-TechOps",
    "user_editable_fields": [],
    "has_pending_request": true
  },
  {
    "id": 3,
    "name": "Jira",
    "description": "Project tracking and issue management. Required for sprint boards, story tracking, and team task management.",
    "icon": "layout-dashboard",
    "category": "application",
    "environment_url": "jira.cec.lab.emc.com",
    "servicenow_catalog_item": "Jira-TechOps",
    "user_editable_fields": [],
    "has_pending_request": false
  }
]
```

### `SNServiceResponse` Schema

| Field | Type | Description |
|-------|------|-------------|
| `id` | `integer` | Service catalog entry ID |
| `name` | `string` | Display name of the service |
| `description` | `string \| null` | Human-readable description |
| `icon` | `string` | Lucide icon name (default: `"box"`) |
| `category` | `string` | Service category (default: `"application"`) |
| `environment_url` | `string \| null` | URL of the target environment |
| `servicenow_catalog_item` | `string` | ServiceNow catalog item name |
| `user_editable_fields` | `string[]` | Fields the user can customize (default: `[]`) |
| `has_pending_request` | `boolean` | Whether the requester has an in-flight request (default: `false`) |

### Notes

- Only services with `active=TRUE` are returned.
- Results are ordered alphabetically by `name`.
- The `has_pending_request` field is only populated when `requester_id` is provided; otherwise it defaults to `false`.

---

## 2. GET /services-catalog/{service_id}

Get a single service from the catalog by ID.

### Request

| Parameter | In | Type | Required | Description |
|-----------|----|------|----------|-------------|
| `service_id` | path | `integer` | Yes | The service catalog entry ID |

### Response `200 OK`

Returns a single `SNServiceResponse` object (same schema as above). The `has_pending_request` field is always `false` for this endpoint.

```json
{
  "id": 1,
  "name": "Confluence",
  "description": "Wiki and documentation platform for team collaboration.",
  "icon": "book-open",
  "category": "application",
  "environment_url": "confluence.cec.lab.emc.com",
  "servicenow_catalog_item": "Confluence-TechOps",
  "user_editable_fields": [],
  "has_pending_request": false
}
```

### Response `404 Not Found`

Returned when the service ID does not exist or the service is inactive.

```json
{
  "detail": "Service not found"
}
```

---

## 3. POST /access-requests

Submit a single ServiceNow access request for a catalog service.

### Request Body — `SNCreateRequestBody`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `requester_id` | `string` | Yes | Employee ID (NTID) of the requester |
| `service_id` | `integer` | Yes | ID of the service to request |
| `requester_email` | `string \| null` | No | Requester's email (defaults to `{requester_id}@dell.com`) |
| `requester_name` | `string \| null` | No | Requester's full name (defaults to `requester_id`) |

```json
{
  "requester_id": "new-hire-001",
  "service_id": 1,
  "requester_email": "new.hire@dell.com",
  "requester_name": "New Hire"
}
```

### Response `201 Created`

Returns the created `SNAccessRequestResponse`.

```json
{
  "id": 1,
  "service_id": 1,
  "service_name": "Confluence",
  "ticket_id": "REQ0012345",
  "ritm_id": "RITM0067890",
  "status": "requested",
  "servicenow_state": "requested",
  "created_at": "2026-04-10 14:30:00.000000",
  "updated_at": "2026-04-10 14:30:00.000000"
}
```

### `SNAccessRequestResponse` Schema

| Field | Type | Description |
|-------|------|-------------|
| `id` | `integer` | Local access request record ID |
| `service_id` | `integer` | FK to the requested service |
| `service_name` | `string` | Display name of the service |
| `ticket_id` | `string \| null` | ServiceNow REQ number (e.g., `"REQ0012345"`) |
| `ritm_id` | `string \| null` | ServiceNow RITM number (e.g., `"RITM0067890"`) |
| `status` | `string` | LaunchPad-mapped status: `requested`, `in_progress`, `completed`, `failed` |
| `servicenow_state` | `string \| null` | Raw ServiceNow state string |
| `created_at` | `string \| null` | ISO timestamp of record creation |
| `updated_at` | `string \| null` | ISO timestamp of last status update |

### Response `400 Bad Request`

Returned for general validation errors.

```json
{
  "detail": "Error description"
}
```

### Response `404 Not Found`

Returned when the requested `service_id` does not exist or is inactive.

```json
{
  "detail": "Service not found or inactive"
}
```

### Response `409 Conflict`

Returned when the requester already has a pending request (`requested` or `in_progress`) for the same service.

```json
{
  "detail": "A pending request already exists for this service"
}
```

### Processing Flow

1. Build user context from request body fields (employee_id, email, full_name, ntid)
2. Look up the service by `service_id` (must be active)
3. Check for existing pending request (idempotency guard)
4. Parse and resolve the service's `request_template` with user context via the template engine
5. Call `ServiceNowClient.order_now()` with the resolved variables
6. Persist the result (REQ number, RITM number, status, payloads) to `sn_access_requests`
7. Return the created record

---

## 4. POST /access-requests/bulk

Submit multiple ServiceNow access requests in a single cart-based transaction.

### Request Body — `SNBulkRequestBody`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `requester_id` | `string` | Yes | Employee ID (NTID) of the requester |
| `service_ids` | `integer[]` | Yes | Array of service IDs to request (must not be empty) |
| `requester_email` | `string \| null` | No | Requester's email (defaults to `{requester_id}@dell.com`) |
| `requester_name` | `string \| null` | No | Requester's full name (defaults to `requester_id`) |

```json
{
  "requester_id": "new-hire-001",
  "service_ids": [1, 2, 3],
  "requester_email": "new.hire@dell.com",
  "requester_name": "New Hire"
}
```

### Response `201 Created`

Returns a `SNBulkRequestResponse` with created requests and any skipped services.

```json
{
  "requests": [
    {
      "id": 1,
      "service_id": 1,
      "service_name": "Confluence",
      "ticket_id": "REQ0012346",
      "ritm_id": "RITM0067891",
      "status": "requested",
      "servicenow_state": "requested",
      "created_at": "2026-04-10 14:35:00.000000",
      "updated_at": "2026-04-10 14:35:00.000000"
    },
    {
      "id": 2,
      "service_id": 2,
      "service_name": "GitHub",
      "ticket_id": "REQ0012346",
      "ritm_id": "RITM0067892",
      "status": "requested",
      "servicenow_state": "requested",
      "created_at": "2026-04-10 14:35:00.000000",
      "updated_at": "2026-04-10 14:35:00.000000"
    },
    {
      "id": 3,
      "service_id": 3,
      "service_name": "Jira",
      "ticket_id": "REQ0012346",
      "ritm_id": "RITM0067893",
      "status": "requested",
      "servicenow_state": "requested",
      "created_at": "2026-04-10 14:35:00.000000",
      "updated_at": "2026-04-10 14:35:00.000000"
    }
  ],
  "skipped": []
}
```

### `SNBulkRequestResponse` Schema

| Field | Type | Description |
|-------|------|-------------|
| `requests` | `SNAccessRequestResponse[]` | Successfully submitted requests |
| `skipped` | `object[]` | Services that were skipped with reasons |

### Skipped Entry Schema

| Field | Type | Description |
|-------|------|-------------|
| `service_id` | `integer` | ID of the skipped service |
| `service_name` | `string` | Name of the skipped service (if found) |
| `reason` | `string` | Why the service was skipped |

**Possible skip reasons**:
- `"Service not found or inactive"` — the service_id does not exist or is inactive
- `"Pending request exists"` — the requester already has an in-flight request for this service

### Response `400 Bad Request`

Returned when `service_ids` is empty.

```json
{
  "detail": "service_ids must not be empty"
}
```

### Processing Flow

1. Build user context from request body fields
2. For each `service_id`:
   - Look up the service (skip if not found/inactive)
   - Check for existing pending request (skip if exists)
   - Resolve the service's request template
   - Call `ServiceNowClient.add_to_cart()` to add the item to the user's cart
3. If no services remain after filtering, return empty results
4. Call `ServiceNowClient.submit_order()` to submit the entire cart (produces one REQ, multiple RITMs)
5. Persist each request record to `sn_access_requests` (all share the same `ticket_id` REQ number, each has a unique `ritm_id`)
6. Return the created records and skipped list

---

## 5. GET /access-requests

List all access requests for a requester with auto-refreshed status.

### Request

| Parameter | In | Type | Required | Description |
|-----------|----|------|----------|-------------|
| `requester_id` | query | `string` | Yes | Employee ID to query requests for |

### Response `200 OK`

Returns an array of `SNAccessRequestResponse` objects, ordered by `created_at` descending (newest first).

```json
[
  {
    "id": 3,
    "service_id": 3,
    "service_name": "Jira",
    "ticket_id": "REQ0012346",
    "ritm_id": "RITM0067893",
    "status": "in_progress",
    "servicenow_state": "in_process",
    "created_at": "2026-04-10 14:35:00.000000",
    "updated_at": "2026-04-10 14:36:00.000000"
  },
  {
    "id": 2,
    "service_id": 2,
    "service_name": "GitHub",
    "ticket_id": "REQ0012346",
    "ritm_id": "RITM0067892",
    "status": "in_progress",
    "servicenow_state": "in_process",
    "created_at": "2026-04-10 14:35:00.000000",
    "updated_at": "2026-04-10 14:36:00.000000"
  },
  {
    "id": 1,
    "service_id": 1,
    "service_name": "Confluence",
    "ticket_id": "REQ0012345",
    "ritm_id": "RITM0067890",
    "status": "completed",
    "servicenow_state": "closed_complete",
    "created_at": "2026-04-10 14:30:00.000000",
    "updated_at": "2026-04-10 14:33:00.000000"
  }
]
```

### Status Auto-Refresh Behavior

For each non-terminal request (status is not `completed` or `failed`):

1. Check if the `updated_at` timestamp is within the cache TTL window (default: 30 seconds)
2. If the cache is stale, poll the ServiceNow client via `get_request_status(ticket_id)`
3. Map the returned ServiceNow state to a LaunchPad status
4. Update the `sn_access_requests` record with the new status, state, and timestamp
5. Return the updated record

For the mock client, if the ticket is not found in memory (e.g., after a restart), the system calls `register_existing(ticket_id, created_at)` to re-register it before polling.

---

## 6. GET /access-guide

Return the structured onboarding access guide with ServiceNow request flows, documentation, setup guides, and essential sites.

### Request

No parameters required.

### Response `200 OK`

Returns an `AccessGuideResponse` object.

```json
{
  "servicenow_url": "https://emcesm.service-now.com/",
  "request_flows": [
    {
      "service": "Confluence",
      "icon": "book-open",
      "steps": [
        { "order": 1, "instruction": "Login to Service Now" },
        { "order": 2, "instruction": "Under Request Service, go to Application Services" },
        { "order": 3, "instruction": "Add Manager to Watchlist" },
        { "order": 4, "instruction": "Under Select Application — Choose Confluence-TechOps" },
        { "order": 5, "instruction": "Action Requested — Access Request" },
        { "order": 6, "instruction": "Action Request Type — Choose New Account (Dell Internal)" },
        { "order": 7, "instruction": "Select Environment — confluence.cec.lab.emc.com" },
        { "order": 8, "instruction": "Click Order Now" }
      ],
      "post_approval": "Manager has to give access to DCM organization documentation. Message Scrum Master to get added to your team's DL in the Community Members Page.",
      "post_approval_link": "https://confluence.cec.lab.emc.com/spaces/DPSE/pages/1615489922/Community+Members"
    },
    {
      "service": "GitHub",
      "icon": "git-branch",
      "steps": [
        { "order": 1, "instruction": "Login to Service Now" },
        { "order": 2, "instruction": "Under Request Service, go to Application Services" },
        { "order": 3, "instruction": "Add Manager to Watchlist" },
        { "order": 4, "instruction": "Under Select Application — Choose Github-TechOps" },
        { "order": 5, "instruction": "Action Requested — Access Request" },
        { "order": 6, "instruction": "Application URL — Fill https://eos2git.cec.lab.emc.com/" },
        { "order": 7, "instruction": "Click Order Now" }
      ],
      "post_approval": "Have to be added to DCM Organization by Tech Lead.",
      "post_approval_link": null
    },
    {
      "service": "Jira",
      "icon": "layout-dashboard",
      "steps": [
        { "order": 1, "instruction": "Login to Service Now" },
        { "order": 2, "instruction": "Under Request Service, go to Application Services" },
        { "order": 3, "instruction": "Add Manager to Watchlist" },
        { "order": 4, "instruction": "Under Select Application — Choose Jira-TechOps" },
        { "order": 5, "instruction": "Action Requested — Access Request" },
        { "order": 6, "instruction": "Action Request Type — Choose New Account (Dell Internal)" },
        { "order": 7, "instruction": "Select Environment — jira.cec.lab.emc.com" },
        { "order": 8, "instruction": "Click Order Now" }
      ],
      "post_approval": "Scrum Master/Tech Lead has to add you to Jira Board.",
      "post_approval_link": null
    }
  ],
  "must_read_docs": [
    { "title": "DCM Architecture Home", "url": "https://confluence.cec.lab.emc.com/spaces/OII/pages/703002909/DCM+Architecture+Home" },
    { "title": "Developer Machine Setup - Step by Step Guide", "url": "https://confluence.cec.lab.emc.com/spaces/OII/pages/1241911196/Developer+Machine+Setup+-+Step+by+Step+Guide" },
    { "title": "Connectivity KOB Namespace Details", "url": "https://confluence.cec.lab.emc.com/spaces/OII/pages/1875786826/Connectivity+KOB+Namespace+Details" },
    { "title": "DCM KOB Migration One-Pager", "url": "https://confluence.cec.lab.emc.com/spaces/OII/pages/2231430374/DCM+KOB+MIGRATION+One-Pager" },
    { "title": "Developer Getting Started", "url": "https://confluence.cec.lab.emc.com/spaces/DPSE/pages/1704465261/Developer+Getting+Started" },
    { "title": "Confluent Kafka Control Center FAQ", "url": "https://confluence.dell.com/spaces/RAB/pages/1192971567/Instructions+to+Request+Access+for+Confluent+Kafka+Control+Center+FAQ+s" }
  ],
  "setup_guides": [
    {
      "title": "VS Code",
      "steps": [
        "Install VS Code from Company Portal",
        "Install Remote - SSH extension from VS Code Marketplace"
      ]
    },
    {
      "title": "WSL Setup",
      "steps": [
        "Install BeyondTrust PMW from Company Portal",
        "Go to My IT — BeyondTrust Form and select Add Access",
        "Select 24-Hour Power User Workstyle",
        "Add justification: 'For setting up WSL'",
        "Click Order Now and wait for approval",
        "Wait 20 minutes after approval, then reboot",
        "Install WSL from Company Portal",
        "Follow WSL setup guide on Confluence",
        "Follow Developer Machine Setup guide",
        "Follow DCM development environment setup on VM"
      ]
    },
    {
      "title": "Remote VM",
      "steps": [
        "Follow NextGen CEC UI User Guide to reserve a VM",
        "SSH into your reserved VM using provided IP and password",
        "Follow DCM development environment setup on clean VM"
      ]
    }
  ],
  "essential_sites": [
    { "name": "Dell Digital Cloud", "url": "https://digitalcloud.dell.com", "icon": "cloud" },
    { "name": "Identity Now", "url": "https://dell.identitynow.com", "icon": "shield" },
    { "name": "TrackIt", "url": "https://trackit.dell.com/", "icon": "ticket" },
    { "name": "My IT", "url": "https://dell.service-now.com/", "icon": "settings" },
    { "name": "ServiceNow", "url": "https://emcesm.service-now.com", "icon": "server" },
    { "name": "Jira", "url": "https://jira.cec.lab.emc.com", "icon": "layout-dashboard" },
    { "name": "Confluence", "url": "https://confluence.cec.lab.emc.com", "icon": "book-open" },
    { "name": "GitHub", "url": "https://eos2git.cec.lab.emc.com", "icon": "git-branch" }
  ]
}
```

### `AccessGuideResponse` Schema

| Field | Type | Description |
|-------|------|-------------|
| `servicenow_url` | `string` | Base URL for the ServiceNow instance |
| `request_flows` | `AccessGuideSection[]` | Step-by-step request instructions per service |
| `must_read_docs` | `object[]` | Required documentation links (`title`, `url`) |
| `setup_guides` | `SetupGuideSection[]` | Laptop/VM setup instructions |
| `essential_sites` | `EssentialSite[]` | Bookmarkable tool/site links |

### `AccessGuideSection` Schema

| Field | Type | Description |
|-------|------|-------------|
| `service` | `string` | Service name (e.g., "Confluence") |
| `icon` | `string` | Lucide icon name |
| `steps` | `AccessGuideStep[]` | Ordered list of instructions |
| `post_approval` | `string \| null` | What to do after the request is approved |
| `post_approval_link` | `string \| null` | URL for post-approval action |

### `AccessGuideStep` Schema

| Field | Type | Description |
|-------|------|-------------|
| `order` | `integer` | Step sequence number (1-based) |
| `instruction` | `string` | Human-readable instruction text |

### `SetupGuideSection` Schema

| Field | Type | Description |
|-------|------|-------------|
| `title` | `string` | Section title (e.g., "VS Code", "WSL Setup") |
| `steps` | `string[]` | Ordered list of setup instructions |

### `EssentialSite` Schema

| Field | Type | Description |
|-------|------|-------------|
| `name` | `string` | Display name of the site |
| `url` | `string` | Full URL |
| `icon` | `string` | Lucide icon name (default: `"globe"`) |

---

## Error Response Format

All error responses follow the standard FastAPI error format:

```json
{
  "detail": "Human-readable error message"
}
```

| HTTP Status | Meaning | Common Causes |
|-------------|---------|---------------|
| `400` | Bad Request | Empty `service_ids` in bulk request, template resolution failure |
| `404` | Not Found | Service ID doesn't exist or is inactive |
| `409` | Conflict | Duplicate pending request for same requester + service |
| `422` | Unprocessable Entity | Request body validation failure (Pydantic) |
| `500` | Internal Server Error | ServiceNow API failure, database error |
