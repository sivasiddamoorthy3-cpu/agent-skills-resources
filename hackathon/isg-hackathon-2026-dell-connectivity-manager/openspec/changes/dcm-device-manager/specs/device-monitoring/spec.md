# Device Monitoring – Spec

## ADDED Requirements

### Requirement: Connectivity State Tracking

The system shall track and display the real-time connectivity status of every Dell iDRAC-managed device, including status, last-seen timestamp, uptime, and connectivity history for graphing.

#### Scenario: Device sends heartbeat successfully

- **WHEN** a device sends a heartbeat within the configured interval
- **THEN** the device status is set to `ONLINE`
- **AND** the `lastSeen` timestamp is updated to the heartbeat time

#### Scenario: Device heartbeat is missing

- **WHEN** a device has not sent a heartbeat for more than the configured timeout
- **THEN** the device status is set to `OFFLINE`
- **AND** an alert-worthy event is generated

#### Scenario: Connectivity history is recorded

- **WHEN** a connectivity status change occurs
- **THEN** the new status and timestamp are appended to the device's `connectivityHistory` array
- **AND** the connectivity history graph on the Device Detail page reflects the change with GREEN dots for ONLINE and RED dots for OFFLINE
- **AND** transition lines are colored by the destination state: downward (ONLINE→OFFLINE) = RED, upward (OFFLINE→ONLINE) = GREEN, flat segments use the current state's color

### Requirement: Device List Dashboard

The system shall display a paginated, searchable, filterable list of all registered Dell iDRAC devices with their current connectivity and telemetry status.

#### Scenario: User views device list

- **WHEN** a user navigates to the device list page
- **THEN** all registered devices are displayed with columns: Device ID (iDRAC service tag), Product, Model, DCM Version, Connectivity Status, Telemetry Status, Uptime (hrs)
- **AND** devices are color-coded by status (green=ONLINE, red=OFFLINE)
- **AND** telemetry status badges show GREEN (green), ORANGE (amber), RED (red)
- **AND** results are paginated (default 10 per page) with page navigation controls

#### Scenario: User searches devices

- **WHEN** a user types a search query in the search box
- **THEN** devices are filtered by device ID, product, model, DCM version, status, or telemetry status matching the query

#### Scenario: User filters by connectivity status

- **WHEN** a user selects a connectivity status filter (e.g., OFFLINE)
- **THEN** only devices matching that connectivity status are shown
- **AND** pagination resets to page 1

#### Scenario: User filters by telemetry status

- **WHEN** a user selects a telemetry status filter (e.g., ORANGE)
- **THEN** only devices matching that telemetry status are shown
- **AND** pagination resets to page 1

#### Scenario: Auto-refresh on Device Detail

- **WHEN** a user is viewing a device detail page
- **THEN** telemetry, connectivity, and log data refresh automatically every 30 seconds
- **AND** a manual refresh button is available

### Requirement: Telemetry State Display

The system shall capture and display the telemetry state (GREEN/ORANGE/RED) of Dell iDRAC devices, derived from message latency (time since last telemetry message received).

#### Scenario: Telemetry latency is low (GREEN)

- **WHEN** the latency since the last telemetry message is less than 15 minutes
- **THEN** the telemetry status is set to `GREEN`

#### Scenario: Telemetry latency is elevated (ORANGE)

- **WHEN** the latency since the last telemetry message is greater than 45 minutes
- **THEN** the telemetry status is set to `ORANGE`

#### Scenario: Telemetry latency is critical (RED)

- **WHEN** the latency since the last telemetry message is greater than 60 minutes
- **THEN** the telemetry status is set to `RED`

#### Scenario: Device is OFFLINE

- **WHEN** a device's connectivity state is `OFFLINE`
- **THEN** the telemetry status is automatically set to `RED` regardless of latency

#### Scenario: User views device telemetry

- **WHEN** a user clicks on a device to view details
- **THEN** a Telemetry State chart shows latency (minutes) vs message count at each 5-minute interval
- **AND** data points are color-coded: GREEN (latency < 15 min), ORANGE (latency > 45 min), RED (latency > 60 min)
- **AND** the overall telemetry status (GREEN/ORANGE/RED) per device is indicated
- **AND** the connectivity history graph is displayed first, followed by the telemetry graph

### Requirement: Auto-Alert on Metric Read

When telemetry or connectivity data is read for a device, the system shall automatically run anomaly detection against the device's metric logs and persist any resulting alerts to the global alert store. Raw individual alerts (not grouped composites) are stored with strict deduplication by `(deviceId, title)`. Alerts are displayed on the device detail page and the dashboard active alerts section.

#### Scenario: Device detail page triggers auto-alert

- **WHEN** a user navigates to a device detail page (triggering telemetry and connectivity reads)
- **THEN** the backend automatically runs anomaly detection for that device using its telemetry, connectivity, and log data
- **AND** any alerts generated (OFFLINE status, RED/ORANGE telemetry, error spikes) are persisted to the global alert store
- **AND** the alerts are returned to the frontend and displayed in a dedicated alerts section on the device detail page

#### Scenario: Alert raised for OFFLINE device

- **GIVEN** a device with connectivity status `OFFLINE`
- **WHEN** its connectivity data is read
- **THEN** an alert with severity `critical` is raised: "Device {deviceId} is offline"
- **AND** the alert includes the last-seen timestamp and recommended action

#### Scenario: Alert raised for RED/ORANGE telemetry

- **GIVEN** a device with telemetry status `RED` or `ORANGE`
- **WHEN** its telemetry data is read
- **THEN** an alert is raised with severity `critical` (RED) or `warning` (ORANGE)
- **AND** the alert includes the telemetry state and metric log context

#### Scenario: Alert raised for error spike in logs

- **GIVEN** a device with 3 or more ERROR-level log entries
- **WHEN** its metric logs are analyzed during the auto-alert check
- **THEN** an alert with severity `critical` is raised: "High error rate on {deviceId}"
- **AND** the alert includes the error count and recommended action

#### Scenario: No duplicate alerts on re-navigation

- **GIVEN** an auto-alert has already been raised for a device for a specific condition
- **WHEN** the user navigates away and returns to the device detail page (or refreshes)
- **THEN** duplicate alerts for the same `(deviceId, title)` are not created
- **AND** the deduplication operates on raw individual alert titles, not on grouped/composite titles
- **AND** the alert count on the device detail page remains stable across repeated visits

### Requirement: Dashboard Active Alerts

The dashboard shall display a collapsible live list of all active alerts from the global alert store, giving operators immediate visibility into degraded devices without navigating to individual device pages. The alert list uses an expand/collapse dropdown so large numbers of alerts remain manageable.

#### Scenario: Active alerts displayed on dashboard

- **WHEN** a user views the dashboard
- **THEN** a collapsible list of all active alerts is displayed below the connectivity and telemetry donut charts
- **AND** each alert shows: severity badge, device ID (clickable link to device detail), title, description, and timestamp
- **AND** the list is collapsed by default when there are more than 3 alerts
- **AND** a chevron toggle in the header expands/collapses the full alert list

#### Scenario: Alert list updates on refresh

- **WHEN** new auto-alerts are generated (e.g., by visiting a degraded device's detail page)
- **AND** the dashboard refreshes (auto or manual)
- **THEN** the active alerts list reflects the latest alerts from the global store

#### Scenario: Empty alert state

- **GIVEN** no active alerts exist in the global store
- **WHEN** the dashboard is viewed
- **THEN** the active alerts section shows "No active alerts" with a healthy indicator

### Requirement: Multi-Agent AI Analysis

When a device has degraded connectivity (OFFLINE) or telemetry (RED/ORANGE), the system shall run a multi-agent analysis pipeline consisting of Cluster Agents (data collection) and Analysis Agents (intelligence). Results are displayed in a **tabbed AI Analysis panel** on the device detail page with tabs: Summary, RCA, Analyst, Suggest, Cluster — allowing side-by-side navigation instead of vertically stacked sections. Device-level AI Alerts also use a collapsible/dropdown list. The standalone AI Intelligence panel has been removed; all AI functionality is consolidated into this multi-agent pipeline.

#### Scenario: Auto-trigger on degraded device

- **WHEN** a user views a device detail page
- **AND** the device's connectivity is `OFFLINE` or telemetry status is `RED` or `ORANGE`
- **THEN** the multi-agent analysis pipeline runs automatically
- **AND** results are displayed in the "AI Analysis" section

#### Scenario: On-demand trigger for healthy device

- **WHEN** a user views a healthy device (connectivity ONLINE, telemetry GREEN)
- **THEN** the "AI Analysis" section shows a "Run Analysis" button
- **AND** clicking the button triggers the multi-agent pipeline on demand

#### Scenario: Cluster agents collect diagnostic data

- **WHEN** the multi-agent pipeline is triggered for a device
- **THEN** four cluster agents run in parallel:
  - **Kubernetes Agent** — collects pod status, restart counts, resource limits, node conditions
  - **Dynatrace Agent** — collects service response times, error rates, process health
  - **Database Agent** — collects connection pool status, query latency, replication lag
  - **Kafka Agent** — collects consumer lag, partition health, broker status
- **AND** each agent produces a standardized payload: `{ agent, status, findings[], metrics{}, timestamp }`

#### Scenario: Analysis agents produce insights

- **GIVEN** all cluster agents have returned their diagnostic payloads
- **THEN** four analysis agents process the data:
  - **RCA Agent** — determines probable root cause with evidence chain and confidence score
  - **Analyst Agent** — correlates findings across infrastructure layers, assesses impact
  - **Summary Agent** — produces a natural-language executive summary with severity, timeline, and recommended actions
  - **Suggest Agent** — produces prioritized remediation suggestions with action, expected impact, confidence score, and priority level

#### Scenario: AI Analysis section displays results

- **WHEN** the analysis pipeline completes
- **THEN** the device detail page displays a tabbed panel with:
  - **Summary tab** — Executive summary from the Summary Agent with severity badge and recommended actions
  - **RCA tab** — Root cause from the RCA Agent with confidence score and evidence chain
  - **Analyst tab** — Correlated insights from the Analyst Agent with severity indicators
  - **Suggest tab** — Remediation suggestions from the Suggest Agent with priority, confidence, expected impact, and source
  - **Cluster tab** — Individual cluster agent findings in a 2-column grid with status indicators (healthy/warning/critical) and metrics
  - Timestamp of the analysis displayed at the bottom of each tab
