# Device Monitoring – Spec

## Requirements

### Requirement: Telemetry State Display

The system shall capture and display telemetry metrics (CPU, Memory, Disk) emitted by DCM clients. The dashboard SHALL display two donut/pie charts side by side:

1. **Connectivity Chart**: Shows the proportion of Online vs Offline devices out of total. The total device count SHALL be displayed as a center label inside the donut.
2. **Telemetry Health Chart**: Shows the proportion of Healthy (green) / Intermittent (orange) / No Data (red) devices based on telemetry data from the last 1 hour. The total device count SHALL be displayed as a center label inside the donut.

The dashboard SHALL NOT use flat tile/card grids for connectivity or telemetry breakdowns. Active Alerts SHALL remain visible as a small summary element.

#### Scenario: Telemetry data is received

- **WHEN** a telemetry event is received for a device
- **THEN** the metric value is stored with its timestamp
- **AND** the telemetry status is set to `ACTIVE`

#### Scenario: Telemetry data is stale

- **WHEN** no telemetry event has been received for a metric for more than 3× the collection interval
- **THEN** the telemetry status for that metric is set to `STALE`

#### Scenario: User views device telemetry

- **WHEN** a user clicks on a device to view details
- **THEN** the latest telemetry metrics are displayed with values, timestamps, and status indicators
- **AND** a time-series chart shows metric history for the selected time range

#### Scenario: Dashboard displays connectivity pie chart

- **WHEN** the dashboard loads
- **THEN** a donut pie chart is rendered showing Online (emerald/green) and Offline (red) segments
- **AND** the total device count is displayed as a center label inside the donut
- **AND** a legend shows the count for each segment (e.g., "Online: 7", "Offline: 5")

#### Scenario: Dashboard displays telemetry health pie chart

- **WHEN** the dashboard loads
- **THEN** a donut pie chart is rendered showing Healthy (emerald/green), Intermittent (amber/orange), and No Data (red) segments
- **AND** the total device count is displayed as a center label inside the donut
- **AND** a legend shows the count for each segment

#### Scenario: Dashboard does NOT show flat tile cards for status breakdowns

- **WHEN** the dashboard loads
- **THEN** no flat tile/card grid is displayed for connectivity status (Total/Online/Offline)
- **AND** no flat tile/card grid is displayed for telemetry health (Healthy/Intermittent/No Data)
- **AND** Active Alerts count remains visible as a small summary element

#### Scenario: Telemetry health pie chart uses traffic-light colors

- **WHEN** the telemetry health pie chart renders
- **THEN** the Healthy segment uses emerald/green (#059669)
- **AND** the Intermittent segment uses amber/orange (#d97706)
- **AND** the No Data segment uses red (#dc2626)

#### Scenario: Dashboard does NOT show Degraded, Active Sessions, Fleet Health, or Recent Devices

- **WHEN** the dashboard loads
- **THEN** no "Degraded" summary card is displayed
- **AND** no "Active Sessions" summary card or section is displayed
- **AND** no Fleet Avg CPU/Memory/Disk health bars are displayed
- **AND** no "Recent Devices" list is displayed

### Requirement: Connectivity State Tracking

The system shall track the connectivity state of each DCM-managed device. Mock data SHALL reflect a realistic distribution: 7 devices ONLINE, 5 devices OFFLINE. The DEGRADED and UNKNOWN connectivity states SHALL NOT appear in mock data.

#### Scenario: Device connectivity states in mock data

- **WHEN** the application loads mock data
- **THEN** `connectivity.json` contains 7 devices with status `ONLINE` and 5 devices with status `OFFLINE`
- **AND** no device has status `DEGRADED` or `UNKNOWN`

#### Scenario: Telemetry aligns with connectivity

- **WHEN** mock data is loaded
- **THEN** 5 of the 7 ONLINE devices have telemetry health GREEN (≥12 data points/hr)
- **AND** 2 of the 7 ONLINE devices have telemetry health ORANGE (3–11 data points/hr)
- **AND** all 5 OFFLINE devices have telemetry health RED (0 data points)

#### Scenario: Dashboard proactively scans all devices for alerts on load

- **WHEN** the dashboard loads or auto-refreshes
- **THEN** the backend runs anomaly detection across all devices (OFFLINE connectivity, RED/ORANGE telemetry, error spikes)
- **AND** detected alerts are persisted to the alert store with deduplication
- **AND** the dashboard Active Alerts panel displays the current alerts immediately without requiring the user to visit individual device pages first

#### Scenario: Dashboard shows Online and Offline counts

- **WHEN** the dashboard renders the connectivity pie chart
- **THEN** the Online segment shows 7 and the Offline segment shows 5
- **AND** the center label shows 12 (total devices)
