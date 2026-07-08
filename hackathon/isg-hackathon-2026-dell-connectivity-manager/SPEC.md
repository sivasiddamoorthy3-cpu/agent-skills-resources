# Dell Connectivity Manager – Project Specification

## 1. Project Overview

### 1.1 Problem Statement

Dell Connectivity Manager (DCM) is a platform to **manage and monitor Dell iDRAC-enabled devices** across the enterprise. The system provides real-time visibility into device health (connectivity & telemetry), on-demand management actions (SAC, remote support), and AI-powered intelligence for troubleshooting, reporting, and alerting. Devices are identified by their iDRAC asset/service tags.

### 1.2 Scope

The solution targets the **Dell Connectivity Manager Ecosystem** and serves the following stakeholder groups:

| Stakeholder | Primary Interest |
|---|---|
| **System Test** | Validate device states, telemetry accuracy, and management actions. |
| **Development** | Integration APIs, data pipelines, and AI model integration. |
| **Test / QA** | End-to-end verification, mock data scenarios. |
| **SRE** | Operational monitoring, alerting, and incident response. |
| **Leadership** | Business value, dashboards, and executive reporting. |

### 1.3 Evaluation Criteria

The project will be evaluated on four dimensions:

1. **Business Value** – Tangible impact on operational efficiency, cost reduction, and customer experience.
2. **Innovation** – Novel use of AI/ML, agentic workflows, or integration patterns.
3. **Implementation** – Code quality, architecture, and completeness of the working prototype.
4. **Presentation / Demo** – Clarity, storytelling, and live demonstration effectiveness.

---

## 2. Functional Requirements

### 2.1 Monitor

#### 2.1.1 Connectivity State

Track the real-time connectivity status of every Dell Connectivity Manager device.

| Attribute | Description |
|---|---|
| **Device ID** | iDRAC service tag (unique identifier) of the managed device. |
| **Product** | Dell product family (e.g., PowerEdge). |
| **Model** | Product model (e.g., PowerEdge R750). |
| **Status** | `ONLINE`, `OFFLINE` |
| **Last Seen** | Timestamp of the last successful heartbeat. |
| **Uptime** | Duration since last reboot / reconnect. |
| **Connectivity History** | Time-series of status transitions for graphing. Each data point is color-coded: GREEN dot for ONLINE, RED dot for OFFLINE. Transition lines are colored by the destination state: downward (ONLINE→OFFLINE) = RED, upward (OFFLINE→ONLINE) = GREEN. Flat segments use the current state's color. |

**Key Questions (Siva / Surendra to resolve):**
- Where is connectivity state sourced from? (Agent heartbeat, SNMP, API poll?)
- How frequently is it refreshed?

#### 2.1.2 Telemetry State

Capture and display telemetry data emitted by Dell iDRAC devices. The telemetry state is derived from the **latency** (time since the last telemetry message was received).

| Attribute | Description |
|---|---|
| **Device ID** | iDRAC service tag. |
| **Metric** | `telemetry_state` — derived from message latency. |
| **Latency** | Time in minutes since the last telemetry message was received. |
| **Message Count** | Number of telemetry messages received in the observation window. |
| **Timestamp** | Collection time (UTC). |
| **Collection Interval** | Every 5 minutes (300s). |
| **Telemetry Status** | `GREEN` (latency < 15 min), `ORANGE` (latency > 45 min), `RED` (latency > 60 min) |

**Business Rule:** If a device's connectivity state is `OFFLINE`, the telemetry state is automatically set to `RED` regardless of latency.

**Key Questions (Siva / Surendra to resolve):**
- What telemetry pipeline is used? (Event Hub, Kafka, direct API?)
- Where is telemetry stored? (Time-series DB, Data Lake, Synapse?)
- What is the retention policy?

### 2.1.3 Dashboard & Fleet Health

Fleet health overview with status breakdown, alert count, active sessions, and auto-refresh. Connectivity is displayed first, followed by telemetry.

| Attribute | Description |
|---|---|
| **Total Devices** | Count of all registered devices. |
| **Connectivity Breakdown** | Donut chart: ONLINE, OFFLINE counts (displayed first). |
| **Telemetry Health** | Donut chart: GREEN, ORANGE, RED counts (displayed second). |
| **Active Alerts** | Count of unresolved alerts across the fleet. |
| **Active Sessions** | Count of active SAC and Remote Support sessions. |
| **Active Alerts** | Collapsible live list of active alerts for OFFLINE / RED / ORANGE devices — header shows count badge and expand/collapse chevron; each alert shows severity badge, device ID (clickable link), title, description, and timestamp. Collapsed by default when alert count exceeds 3. Displayed below the donut charts. |
| **Proactive Alert Scan** | On dashboard load (and every auto-refresh), the backend runs anomaly detection across all devices and populates the alert store, so the dashboard always shows current alerts without requiring the user to visit individual device pages first. |
| **Auto-Refresh** | Dashboard data refreshes automatically every 30 seconds. |

**Feature Summary (from README):**
- **Dashboard** – Fleet health overview with status breakdown, active alerts list for degraded devices, alert count, active sessions, and auto-refresh.
- **Monitor** – Connectivity state (ONLINE/OFFLINE) & Telemetry state (GREEN/ORANGE/RED) with timeline charts.
- **Manage** – SAC on-demand & Remote support assist with session lifecycle.
- **Multi-Agent AI Analysis** – Two-tier agent pipeline (Cluster Agents → Analysis Agents including RCA, Analyst, Summary, Suggest) providing deep diagnostics on the device detail page.
- **Alerts** – Auto-alert on metric read with dedup; anomaly scanning across all devices.

### 2.2 Management

#### 2.2.1 SAC (Special Administration Console) On-Demand

Provide the ability to trigger an SAC session to a managed device on demand.

- **Trigger** – User-initiated from the Dell Connectivity Manager UI.
- **Authentication** – Role-based; only authorized operators can invoke SAC.
- **Session Lifecycle** – Start → Active → Terminate; with audit logging.
- **Timeout** – Configurable idle timeout (default: 15 min).
- **Layout** – The SAC and Remote Support panels are displayed side-by-side in a two-column grid. Both cards align to the top of their row (`items-start`) so the SAC card does not stretch vertically when the Remote Support card expands with terminal/connection details.

#### 2.2.2 Remote Support Assist

Enable remote troubleshooting sessions for support engineers with SSH/terminal access to devices.

- **SSH Session Provisioning** – When "Start Support" is clicked, the system performs RBAC authorization, provisions a mock SSH tunnel, and returns connection details (host, port, username, one-time password, pre-formatted SSH command, expiry time).
- **Randomized Mock Usernames** – Each session randomly selects an engineer name and SSH username from a pool of realistic mock identities.
- **Connection Details Display** – The UI displays host, port, username, password, a "Copy SSH Command" button (clipboard), and a clickable `ssh://` protocol link for PuTTY/terminal integration.
- **Embedded Web Terminal** – An xterm.js terminal widget is embedded inline in the Remote Support section, connected via WebSocket (`/ws/terminal/{session_id}`) to a mock shell that echoes commands and simulates diagnostic output. Eliminates "Connection refused" errors.
- **Duplicate Session Prevention** – Only one active support session per device. If a session already exists, the system returns it instead of creating a duplicate.
- **Session State Sync** – On DeviceDetail page load, the frontend fetches any existing active session via `GET /devices/{device_id}/support`, ensuring correct state display when navigating from the Sessions page.
- **Session Lifecycle** – Start → Provisioning → Connected → Terminated/Expired; with audit logging.
- **Access Control** – RBAC check for `support-engineer` role before provisioning. Unauthorized users receive 403 Forbidden.
- **Expiry & Auto-Disconnect** – SSH tunnel sessions expire after 30 minutes (configurable). The backend enforces expiry by checking `expiresAt` on every session retrieval and automatically removing expired sessions (returning 404). The frontend displays a live countdown timer showing remaining time and, when the timer reaches zero, automatically closes the WebSocket connection, disposes the terminal, clears the session UI, and calls the backend DELETE endpoint to clean up. Credentials are invalidated on expiry.
- **Audit Trail** – All actions logged with operator identity and timestamp.

#### 2.2.3 Active Sessions Overview

Provide a consolidated view of all active management sessions.

- **SAC Sessions** – List all active SAC sessions with device ID, operator, start time, and timeout.
- **Support Sessions** – List all active support sessions with device ID, engineer, and start time.
- **Accessible from** – Dashboard and dedicated Sessions page (`/sessions` route).

---

## 3. AI Use Cases

### 3.1 Overview

AI capabilities augment the monitoring and management functions by turning raw device data and logs into actionable intelligence.

### 3.2 Use Case Catalog

| # | Use Case | Description | Business Value |
|---|---|---|---|
| 1 | **Auto-Alert on Metric Read** | When telemetry or connectivity data is read for a device (e.g., device detail page load), automatically analyze the device's metric logs and raise alerts for any anomalies detected (OFFLINE connectivity, RED/ORANGE telemetry, error spikes in logs). Alerts are persisted to the global alert store with strict deduplication by `(deviceId, title)` — raw individual alerts are stored (not grouped composites) so repeated page visits never create duplicates. Alerts are displayed on both the device detail page and the dashboard active alerts section. | Zero-click alerting — issues surface immediately when an operator views a device, without requiring manual anomaly scans. |
| 2 | **Multi-Agent AI Analysis** | When connectivity is OFFLINE or telemetry is RED/ORANGE, run a multi-agent analysis pipeline. **Cluster Agents** (Kubernetes, Dynatrace, Database, Kafka) collect domain-specific diagnostics and produce formatted data. This data is fed to **Analysis Agents** (RCA Agent, Analyst Agent, Summary Agent, Suggest Agent) which provide root-cause analysis, cross-domain correlation insights, a natural-language executive summary, and prioritized remediation suggestions with expected impact and confidence scores. Results are displayed in a **tabbed panel** on the device detail page with tabs: Summary, RCA, Analyst, Suggest, Cluster — allowing side-by-side navigation without scrolling through stacked sections. Device-level AI Alerts also use a collapsible/dropdown list. | Deep, multi-source diagnostics without manual investigation — operators see correlated insights from infrastructure, APM, database, and messaging layers in one view, plus actionable remediation suggestions. |

### 3.3 Agentic AI Approach

Explore an **agentic architecture** where the AI operates as an autonomous agent that can:

- **Observe** – Continuously ingest telemetry, connectivity, and log streams.
- **Reason** – Apply chain-of-thought reasoning over device history and knowledge base.
- **Act** – Trigger diagnostics, generate reports, create/escalate alerts, or recommend SAC sessions.
- **Learn** – Incorporate feedback loops from operator actions to improve future suggestions.

### 3.4 Multi-Agent Architecture

The multi-agent pipeline operates in two tiers when a device has degraded connectivity or telemetry:

**Tier 1 — Cluster Agents (Data Collection)**

| Agent | Domain | Data Produced |
|---|---|---|
| **Kubernetes Agent** | Container orchestration | Pod status, restart counts, resource limits, node conditions, events. |
| **Dynatrace Agent** | APM / observability | Service response times, error rates, process health, host metrics. |
| **Database Agent** | Data tier | Connection pool status, query latency, replication lag, lock contention. |
| **Kafka Agent** | Message streaming | Consumer lag, partition health, broker status, throughput metrics. |

Each cluster agent outputs a standardized diagnostic payload: `{ agent, status, findings[], metrics{}, timestamp }`.

**Tier 2 — Analysis Agents (Intelligence)**

| Agent | Role | Input | Output |
|---|---|---|---|
| **RCA Agent** | Root-cause analysis | All cluster agent payloads + device logs | Probable root cause with evidence chain and confidence score. |
| **Analyst Agent** | Cross-domain correlation | All cluster agent payloads | Correlated insights across infrastructure layers, impact assessment. |
| **Summary Agent** | Executive summary | RCA + Analyst outputs | Natural-language summary with severity, timeline, and recommended actions. |
| **Suggest Agent** | Remediation suggestions | RCA + Analyst + cluster agent payloads | Prioritized list of actionable remediation steps, each with action description, expected impact, confidence score, and priority level (critical/high/medium/low). |

**Trigger:** The pipeline runs automatically when `connectivity == OFFLINE` or `telemetryStatus in (RED, ORANGE)`. For healthy devices, the pipeline is available on-demand.

**Resolved Decisions:**
- **LLM / foundation model:** Prototype uses rule-based heuristics; production path targets Azure OpenAI GPT-4o / GPT-4o-mini.
- **Orchestration framework:** LangChain or Semantic Kernel (evaluated; LangChain preferred for Python ecosystem).
- **Agent scoping:** Tools are individually scoped functions; agent can only invoke defined tool set.
- **Guardrails:** Deterministic rules in prototype; production will add prompt engineering, output validation, and human-in-the-loop approval for destructive actions.

---

## 4. Architecture & Integration Points

### 4.1 High-Level Component Diagram

```
┌─────────────────────────────────────────────────────────┐
│              Dell Connectivity Manager                   │
│                                                         │
│  ┌──────────┐  ┌──────────────┐  ┌───────────────────┐  │
│  │ Frontend  │  │  Backend API │  │   AI Agent Layer  │  │
│  │  (React)  │──│  (FastAPI /  │──│  (Rule-based +    │  │
│  │           │  │   REST)      │  │   LLM-ready)      │  │
│  └──────────┘  └──────┬───────┘  └────────┬──────────┘  │
│                       │                    │             │
│         ┌─────────────┼────────────────────┘             │
│         ▼             ▼                                  │
│  ┌─────────────┐ ┌──────────┐ ┌────────────────┐        │
│  │  Telemetry  │ │  Device  │ │   Log Store    │        │
│  │  Data Store │ │  Registry│ │                │        │
│  └──────┬──────┘ └────┬─────┘ └───────┬────────┘        │
│         │              │               │                 │
└─────────┼──────────────┼───────────────┼─────────────────┘
          ▼              ▼               ▼
   ┌─────────────────────────────────────────────┐
   │      Dell iDRAC Agents (on managed devices)   │
   │  • Heartbeat  • Telemetry  • Logs  • SAC    │
   └─────────────────────────────────────────────┘
```

### 4.2 Integration Points

| Integration | Direction | Purpose |
|---|---|---|
| **DCM Client Agent** | Inbound | Heartbeat, telemetry push, log forwarding. |
| **Synapse** | TBD | Data warehousing / analytics (role to be defined). |
| **SAC Service** | Outbound | Trigger and manage SAC sessions. |
| **Remote Support API** | Bidirectional | Initiate and coordinate remote support. |
| **AI / LLM Service** | Outbound | Send prompts, receive analysis & suggestions. |
| **Alerting System** | Outbound | Publish alerts (email, Teams, PagerDuty, etc.). |

### 4.3 Synapse

> **Status: TBD** – The role of Synapse in this architecture needs to be defined. Potential uses include serving as the analytics layer for telemetry aggregation, historical trending, and report generation.

---

## 5. Mock Data Strategy

For the prototype, mock data will simulate real device telemetry, connectivity events, and logs.

### 5.1 Device Registry (mock)

Devices are identified by their iDRAC service tags and include product/model information.

```json
{
  "deviceId": "HXRT4M2",
  "hostname": "idrac-east-001.dell.local",
  "product": "PowerEdge",
  "model": "PowerEdge R750",
  "os": "iDRAC9 Enterprise",
  "dcmVersion": "4.2.1",
  "location": "East US",
  "tags": ["production", "tier-1"]
}
```

### 5.2 Connectivity Event (mock)

Connectivity tracks status over time for graphing (no IP/protocol/latency). Only two states: ONLINE (GREEN line) and OFFLINE (RED line).

```json
{
  "deviceId": "HXRT4M2",
  "status": "ONLINE",
  "lastSeen": "2026-02-20T05:30:00Z",
  "uptimeHours": 720,
  "connectivityHistory": [
    {"timestamp": "2026-02-20T04:30:00Z", "status": "ONLINE"},
    {"timestamp": "2026-02-20T04:35:00Z", "status": "ONLINE"},
    {"timestamp": "2026-02-20T04:40:00Z", "status": "OFFLINE"}
  ]
}
```

### 5.3 Telemetry Event (mock)

Telemetry tracks the device health state derived from message latency. Each data point records latency (minutes since last message) and message count. The telemetry state color is determined by latency thresholds: GREEN (< 15 min), ORANGE (> 45 min), RED (> 60 min). If connectivity is OFFLINE, telemetry is forced to RED.

```json
{
  "deviceId": "HXRT4M2",
  "telemetryStatus": "GREEN",
  "metrics": [
    {
      "metric": "telemetry_state",
      "values": [{"latencyMinutes": 5, "messageCount": 12, "state": "GREEN"}, {"latencyMinutes": 8, "messageCount": 11, "state": "GREEN"}],
      "timestamps": ["2026-02-20T04:30:00Z", "2026-02-20T04:35:00Z"],
      "collectionInterval": "300s",
      "status": "GREEN"
    }
  ]
}
```

### 5.4 Log Entry (mock)

```json
{
  "deviceId": "HXRT4M2",
  "timestamp": "2026-02-20T05:29:45Z",
  "level": "ERROR",
  "source": "dcm-agent",
  "message": "Failed to push telemetry: connection timeout after 30s",
  "traceId": "abc-123-def-456"
}
```

---

## 6. Task Breakdown & Ownership

### 6.1 Business Value – Yatheesh / Alok

| # | Deliverable | Details |
|---|---|---|
| 1 | **Identify additional business-value propositions** | Research and document at least 3–5 additional business-value points beyond the core feature set (e.g., cost savings from reduced MTTR, improved SLA compliance, reduced manual toil). |
| 2 | **Quantify value where possible** | Attach rough metrics or estimates (e.g., "Reduce average troubleshooting time from 45 min to 10 min"). |
| 3 | **Prepare presentation talking points** | Create a set of concise, compelling value statements ready for the final presentation deck. |
| 4 | **Competitive / landscape analysis** | Briefly compare to existing tools or approaches to highlight differentiation. |

### 6.2 Prototype Envision – Siva / Surendra

| # | Deliverable | Details |
|---|---|---|
| 1 | **Telemetry State Design** | Define how telemetry data is collected, transported, stored, and displayed. Document the data flow diagram and technology choices. |
| 2 | **Connectivity State Design** | Define how device connectivity is detected (heartbeat interval, timeout logic). Document state-machine transitions (`ONLINE` → `DEGRADED` → `OFFLINE`). |
| 3 | **Integration Points** | Map out all integration touch-points (see §4.2). Define API contracts or interface stubs. |
| 4 | **Git Repository Setup** | Create the repository, configure branch protection, and add all team members as collaborators with read/write access. |
| 5 | **Confluence Page** | Set up the project Confluence space with sections for: Architecture, Meeting Notes, Decisions, and Demo Plan. |
| 6 | **Mock Data Setup** | Implement mock data generators or static JSON fixtures (see §5) so that the UI and AI layers can develop in parallel. |

### 6.3 AI Use Cases – Shiva / Himani

| # | Deliverable | Details |
|---|---|---|
| 1 | **Use-Case Deep Dive** | For each AI use case (§3.2), document: input data, expected output, user persona, and success criteria. |
| 2 | **Business-Value Prioritization** | Rank use cases by business impact vs. implementation effort (2×2 matrix). Identify the "must-have" for demo. |
| 3 | **Agentic Approach Design** | Propose the agentic architecture (§3.3): agent capabilities, tool definitions, orchestration flow, and safety guardrails. |
| 4 | **Proof of Concept** | Build a minimal working example of at least one AI use case (recommended: Log Troubleshooting or Summarization) using mock log data. |

---

## 7. Open Questions & Decisions

| # | Question | Owner | Status |
|---|---|---|---|
| 1 | What is the role of **Synapse** in the architecture? | TBD | ⬜ Open |
| 2 | Which **AI model / framework** will be used? | Shiva / Himani | ✅ Resolved – Rule-based AI for prototype; LLM-ready interfaces for future integration. |
| 3 | What is the **alert delivery mechanism**? (Email, Teams, webhook?) | TBD | ⬜ Open |
| 4 | What **tech stack** for the prototype? (Frontend, backend, data store) | Siva / Surendra | ✅ Resolved – FastAPI (Python), React + TailwindCSS (Vite), JSON mock data store. |
| 5 | How will **authentication & RBAC** be handled in the prototype? | TBD | ⬜ Open (deferred – prototype uses demo operator/engineer identities). |
| 6 | What is the **demo scenario / storyline** for the final presentation? | All | ⬜ Open |

---

## 8. Glossary

| Term | Definition |
|---|---|
| **DCM** | Dell Connectivity Manager – the platform for managing Dell iDRAC-enabled devices. |
| **SAC** | Special Administration Console – emergency/out-of-band access to a device. |
| **Telemetry** | Telemetry state derived from message latency: GREEN (< 15 min), ORANGE (> 45 min), RED (> 60 min). OFFLINE devices are always RED. |
| **Connectivity State** | Real-time ONLINE/OFFLINE status of a managed device. |
| **Synapse** | Azure Synapse Analytics (role TBD in this project). |
| **Agentic AI** | An AI system that autonomously observes, reasons, and acts on behalf of users. |
| **MTTR** | Mean Time To Resolution – average time to resolve an incident. |

---

*Document created: 2026-02-20 | Last updated: 2026-02-26 (v16 – Remote Support fixes: embedded web terminal, duplicate prevention, session sync, randomized usernames)*
