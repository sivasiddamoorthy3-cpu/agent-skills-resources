# Dell Connectivity Manager – Tasks

## 1. Mock Data

- [x] 1.1 Create `mock-data/devices.json` with 10+ device records
- [x] 1.2 Create `mock-data/connectivity.json` with connectivity events for all devices
- [x] 1.3 Create `mock-data/telemetry.json` with time-series telemetry data
- [x] 1.4 Create `mock-data/logs.json` with varied log entries including error clusters

## 2. Backend

- [x] 2.1 Create `backend/requirements.txt` with dependencies
- [x] 2.2 Create `backend/models.py` with Pydantic models for all entities
- [x] 2.3 Create `backend/database.py` with SQLite setup and mock data loading
- [x] 2.4 Create `backend/routers/devices.py` with device and monitoring endpoints
- [x] 2.5 Create `backend/routers/alerts.py` with alert endpoints
- [x] 2.6 Create `backend/routers/ai.py` with AI analysis endpoints
- [x] 2.7 Create `backend/ai/analyzer.py` with rule-based log analysis
- [x] 2.8 Create `backend/ai/summarizer.py` with log summarization
- [x] 2.9 Create `backend/ai/reporter.py` with report generation
- [x] 2.10 Create `backend/ai/suggester.py` with suggestion engine
- [x] 2.11 Create `backend/ai/alerter.py` with anomaly detection
- [x] 2.12 Create `backend/main.py` FastAPI app entry point with CORS and router mounting
- [x] 2.13 Add `GET /api/dashboard/stats` endpoint with fleet health, status breakdown, alert/session counts
- [x] 2.14 Add `GET /api/sessions` endpoint for active SAC and support sessions
- [x] 2.15 Add `get_fleet_health()` and `get_active_sessions()` to `database.py`

## 3. Frontend

- [x] 3.1 Initialize React project with Vite, TailwindCSS, and dependencies
- [x] 3.2 Create API service layer (`src/services/api.js`)
- [x] 3.3 Create DeviceList page with status indicators and filtering
- [x] 3.4 Create DeviceDetail page with connectivity, telemetry charts, and logs
- [x] 3.5 Create AI Panel component for log analysis, summarization, and suggestions
- [x] 3.6 Create Alerts page/panel
- [x] 3.7 Create SAC and Remote Support management UI
- [x] 3.8 Create App layout with navigation and routing
- [x] 3.9 Enhance Dashboard with fleet health bars, alert count, active sessions, auto-refresh (30s)
- [x] 3.10 Add `getDashboardStats()` and `getSessions()` to API service layer

- [x] 3.11 Create Sessions page (`/sessions` route) with SAC and support session listing
- [x] 3.12 Add auto-refresh (30s) and manual refresh button to DeviceDetail page
- [x] 3.13 Add pagination (10 per page) to DeviceList with page controls

## 4. AI Enhancements

- [x] 4.1 Add alert grouping logic to `alerter.py` (groups 3+ same-severity alerts)

## 5. Documentation

- [x] 5.1 Update SPEC.md with Dashboard/Fleet Health, Active Sessions, resolved open questions
- [x] 5.2 Update tasks.md with new tasks
- [x] 5.3 Update README.md with setup instructions and quick start guide
- [x] 5.4 Update SPEC.md: resolve agentic AI questions, fix architecture diagram, add pagination
- [x] 5.5 Update device-monitoring spec with pagination, search, auto-refresh scenarios
- [x] 5.6 Update design.md with AI architecture deep dive, LLM models, frameworks

## 6. Integration & Verification

- [x] 6.1 Verify backend starts and serves mock data correctly
- [x] 6.2 Verify frontend connects to backend and displays device data
- [x] 6.3 Verify AI endpoints return meaningful analysis results
- [x] 6.4 End-to-end walkthrough of all features

## 7. Rebrand & Data Model Update (Dell Connectivity Manager + iDRAC)

- [x] 7.1 Rebrand all files from "DCM Device Manager" to "Dell Connectivity Manager"
- [x] 7.2 Update `mock-data/devices.json`: iDRAC service tags as device IDs, add product/model, rename dcmClientVersion → dcmVersion
- [x] 7.3 Update `mock-data/connectivity.json`: remove ip/protocol/latencyMs, add connectivityHistory arrays
- [x] 7.4 Update `mock-data/telemetry.json`: replace cpu/memory/disk with inlet_temp_c/power_watts/fan_speed_rpm, add telemetryStatus
- [x] 7.5 Update `mock-data/logs.json`: replace device IDs with iDRAC service tags
- [x] 7.6 Update `backend/models.py`: add product/model, rename to dcmVersion, remove ip/protocol/latencyMs, add connectivityHistory/telemetryStatus
- [x] 7.7 Update `backend/database.py`: merge telemetryStatus/uptimeHours into device data, update fleet health to iDRAC metrics
- [x] 7.8 Update `backend/routers/devices.py`: add filter params for product, model, dcmVersion, telemetryStatus
- [x] 7.9 Update `backend/ai/reporter.py`: use dcmVersion, remove IP/latency, update thresholds to iDRAC metrics
- [x] 7.10 Update `backend/ai/alerter.py`: replace CPU/Memory/Disk thresholds with iDRAC metric thresholds
- [x] 7.11 Update frontend DeviceList: new columns (Device ID, Product, Model, DCM Version, Telemetry, Connectivity, Uptime), multi-field search, telemetry/connectivity filter dropdowns
- [x] 7.12 Update frontend DeviceDetail: remove IP/Latency/Protocol cards, add iDRAC telemetry chart (dual Y-axis), add connectivity history step graph
- [x] 7.13 Update frontend DashboardPage: fleet health cards use Inlet Temp/Power/Fan Speed with units
- [x] 7.14 Update all openspec specs (proposal.md, design.md, tasks.md, feature specs) to reflect new data model
- [x] 7.15 Update CONFLUENCE-PAGE.md, README.md, SPEC.md branding
- [x] 7.16 Fix mock data loading issues on UI dashboard
- [x] 7.17 Restart backend and verify end-to-end

## 8. Spec Change: Telemetry States, Connectivity Simplification, UI Refinement

- [x] 8.1 Update `mock-data/devices.json`: product="PowerEdge", model="PowerEdge R750" for all 12 devices
- [x] 8.2 Update `mock-data/telemetry.json`: replace inlet_temp_c/power_watts/fan_speed_rpm with single `telemetry_state` metric (GREEN/ORANGE/RED every 5 min); rename ACTIVE→GREEN, STALE→ORANGE, ERROR→RED
- [x] 8.3 Update `mock-data/connectivity.json`: remove DEGRADED/UNKNOWN states, convert to ONLINE/OFFLINE only
- [x] 8.4 Update `mock-data/trends.json`: remove degradedCount, ensure online+offline=12 per day
- [x] 8.5 Update `backend/models.py`: connectivity status comment to ONLINE/OFFLINE; telemetry values to `list` (strings); status comment to GREEN/ORANGE/RED
- [x] 8.6 Update `backend/database.py`: defaults OFFLINE/RED; `get_fleet_health()` and `get_telemetry_health_breakdown()` read telemetryStatus directly
- [x] 8.7 Update `backend/routers/reports.py`: remove degradedCount from monthly/yearly derivation and averages
- [x] 8.8 Update `backend/ai/alerter.py`: remove DEGRADED check, remove inlet/power/fan threshold alerts, add RED/ORANGE telemetry state alerts
- [x] 8.9 Update `backend/ai/reporter.py`: remove DEGRADED check, replace metric thresholds with telemetry state (RED/ORANGE) recommendations
- [x] 8.10 Update `frontend/StatusBadge.jsx`: remove DEGRADED/UNKNOWN, only ONLINE/OFFLINE
- [x] 8.11 Update `frontend/DeviceList.jsx`: TelemetryBadge GREEN/ORANGE/RED, filter dropdowns updated
- [x] 8.12 Update `frontend/DeviceDetail.jsx`: replace iDRAC telemetry graph (inlet/power/fan) with Telemetry State timeline; connectivity history ONLINE/OFFLINE only; remove Logs section entirely
- [x] 8.13 Update `frontend/DashboardPage.jsx`: replace Recharts pie charts with stat cards + progress bars (no render crash)
- [x] 8.14 Update `frontend/ReportsPage.jsx`: remove Degraded line from connectivity trend chart
- [x] 8.15 Update all specs: SPEC.md, proposal.md, design.md, device-monitoring/spec.md, mock-data/spec.md, ai-intelligence/spec.md, tasks.md, README.md

## 9. Spec Change: Latency-Based Telemetry, Offline→RED Rule, Connectivity-First Ordering

- [x] 9.1 Update SPEC.md: telemetry state derived from latency (<15m GREEN, >45m ORANGE, >60m RED), offline→RED rule, connectivity-first column ordering
- [x] 9.2 Update device-monitoring/spec.md: latency-based telemetry scenarios, offline→RED scenario, connectivity-first column order, telemetry graph = latency vs message count
- [x] 9.3 Update mock-data/spec.md: telemetry values now contain latencyMinutes + messageCount + state
- [x] 9.4 Update proposal.md, design.md: latency-based telemetry, connectivity-first UI ordering
- [x] 9.5 Update `mock-data/telemetry.json`: new latency-based value format, OFFLINE devices = RED
- [x] 9.6 Update `backend/database.py`: enforce offline→RED rule in get_all_devices and get_device
- [x] 9.7 Update `frontend/DeviceList.jsx`: reorder columns — Connectivity before Telemetry
- [x] 9.8 Update `frontend/DeviceDetail.jsx`: reorder graphs — Connectivity first, Telemetry second; update telemetry chart to show latency vs message count
- [x] 9.9 Restart servers and verify end-to-end

## 10. Connectivity Graph Color-Coding: ONLINE=GREEN, OFFLINE=RED

- [x] 10.1 Update SPEC.md: connectivity history graph renders ONLINE in GREEN, OFFLINE in RED
- [x] 10.2 Update device-monitoring/spec.md: connectivity history scenario specifies GREEN/RED line colors
- [x] 10.3 Update tasks.md with Section 10
- [x] 10.4 Update `frontend/DeviceDetail.jsx`: connectivity history chart uses GREEN for ONLINE, RED for OFFLINE segments (buggy two-line approach)
- [x] 10.5 Verify end-to-end

## 11. Fix: Connectivity Graph Color Rendering Bug

- [x] 11.1 Update SPEC.md: clarify per-point color-coded dots and segment coloring by starting point state
- [x] 11.2 Update device-monitoring/spec.md: clarify connectivity graph rendering
- [x] 11.3 Fix `frontend/DeviceDetail.jsx`: replace buggy two-line approach with segment-based rendering (one Line per consecutive same-state segment)
- [x] 11.4 Verify end-to-end

## 12. Fix: Connectivity Transition Line Colors by Destination State

- [x] 12.1 Update SPEC.md: transition lines colored by destination state (down=RED, up=GREEN)
- [x] 12.2 Update device-monitoring/spec.md: transition line color rule
- [x] 12.3 Fix `frontend/DeviceDetail.jsx`: pair-wise segment rendering, each pair colored by destination state
- [x] 12.4 Verify end-to-end

## 13. Auto-Alert on Metric Read

- [x] 13.1 Update SPEC.md: add use case #6 "Auto-Alert on Metric Read"
- [x] 13.2 Update device-monitoring/spec.md: add auto-alert scenarios (trigger, OFFLINE, RED/ORANGE, error spike, dedup)
- [x] 13.3 Update proposal.md: update ai-alerting capability description
- [x] 13.4 Add backend endpoint `GET /api/devices/{id}/auto-alerts`: runs anomaly detection, persists alerts, returns them
- [x] 13.5 Add dedup logic to alerter to prevent duplicate alerts for same device + condition
- [x] 13.6 Update frontend `DeviceDetail.jsx`: call auto-alerts on load, display alerts section
- [x] 13.7 Verify end-to-end

## 14. Multi-Agent AI Analysis

- [x] 14.1 Update SPEC.md: add use case #7 "Multi-Agent AI Analysis" + section 3.4 Multi-Agent Architecture
- [x] 14.2 Update device-monitoring/spec.md: add multi-agent scenarios (auto-trigger, on-demand, cluster agents, analysis agents, display)
- [x] 14.3 Update proposal.md: add ai-multi-agent capability
- [x] 14.4 Create `backend/ai/agents/` module with cluster agents (k8s, dynatrace, db, kafka) producing standardized payloads
- [x] 14.5 Create `backend/ai/agents/` analysis agents (rca, analyst, summary) consuming cluster data
- [x] 14.6 Create `backend/ai/multi_agent.py` orchestrator to run the pipeline
- [x] 14.7 Add backend endpoint `GET /api/devices/{id}/ai-analysis`: runs multi-agent pipeline, returns results
- [x] 14.8 Update frontend `DeviceDetail.jsx`: add AI Analysis section (auto-trigger for degraded, on-demand for healthy)
- [x] 14.9 Verify end-to-end

## 15. Dashboard Active Alerts & Alert Dedup Fix

- [x] 15.1 Update SPEC.md: dashboard active alerts section + dedup clarification on raw alerts
- [x] 15.2 Update device-monitoring/spec.md: dashboard active alerts scenarios + strengthen dedup scenario
- [x] 15.3 Update proposal.md: ai-alerting and frontend impact descriptions
- [x] 15.4 Fix backend dedup bug: store raw individual alerts (not grouped) so `(deviceId, title)` key works correctly
- [x] 15.5 Update dashboard stats endpoint to return full active alerts list
- [x] 15.6 Update frontend DashboardPage: display active alerts list with severity, device link, title, description, timestamp
- [x] 15.7 Verify end-to-end: no duplicates on re-navigation, alerts visible on dashboard

## 16. Remove AI Intelligence Panel & Add Suggest Agent to Multi-Agent Pipeline

- [x] 16.1 Update SPEC.md: remove AI Intelligence feature, remove use cases 1-5, update multi-agent use case to include Suggest Agent
- [x] 16.2 Update device-monitoring/spec.md: add Suggest Agent to analysis agents scenario and display scenario
- [x] 16.3 Update proposal.md: remove ai-log-analysis/ai-summarization, update ai-multi-agent with Suggest Agent
- [x] 16.4 Add `suggest_agent` to `backend/ai/agents/analysis_agents.py`
- [x] 16.5 Update `backend/ai/multi_agent.py` orchestrator to include Suggest Agent
- [x] 16.6 Remove backend AI Intelligence endpoints from `routers/ai.py` (keep report-insights)
- [x] 16.7 Remove frontend `AIPanel` component usage from `DeviceDetail.jsx`, remove unused API calls from `api.js`
- [x] 16.8 Update frontend AI Analysis section to display Suggest Agent results
- [x] 16.9 Verify end-to-end

## 17. Tabbed AI Analysis Panel & Collapsible Alert Lists

- [x] 17.1 Update SPEC.md: tabbed AI Analysis panel layout, collapsible alert lists
- [x] 17.2 Update device-monitoring/spec.md: tabbed display scenario, collapsible dashboard alerts
- [x] 17.3 Update proposal.md: tabbed panel and collapsible alerts in frontend impact
- [x] 17.4 Implement tabbed AI Analysis panel in `DeviceDetail.jsx` (Summary, RCA, Analyst, Suggest, Cluster tabs)
- [x] 17.5 Implement collapsible/dropdown AI Alerts on `DeviceDetail.jsx`
- [x] 17.6 Implement collapsible/dropdown Active Alerts on `DashboardPage.jsx`
- [x] 17.7 Restart servers and verify end-to-end
