# Device Monitoring – Spec (Delta)

## MODIFIED Requirements

### Requirement: Telemetry State Display

The system shall capture and display telemetry metrics (CPU, Memory, Disk) emitted by DCM clients. The dashboard summary cards SHALL show a telemetry health breakdown (Green/Orange/Red counts) alongside the connectivity state breakdown (Online/Offline). The dashboard SHALL NOT display Degraded count, Active Sessions count, Fleet Avg CPU/Memory/Disk bars, or a Recent Devices list.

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

#### Scenario: Dashboard displays telemetry health breakdown

- **WHEN** the dashboard loads and calls `/api/dashboard/stats`
- **THEN** the response includes `telemetryBreakdown: { green: N, orange: N, red: N }`
- **AND** the dashboard renders three telemetry health summary cards: "Telemetry Healthy" (green), "Telemetry Intermittent" (orange), "Telemetry No Data" (red)

#### Scenario: Telemetry health cards use traffic-light colors

- **WHEN** the telemetry health summary cards render
- **THEN** the Green card uses an emerald/green color scheme
- **AND** the Orange card uses an amber/orange color scheme
- **AND** the Red card uses a red color scheme
- **AND** each card shows the count of devices in that state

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

#### Scenario: Dashboard shows Online and Offline counts

- **WHEN** the dashboard renders connectivity summary cards
- **THEN** it displays "Total Devices" (12), "Online" (7), "Offline" (5), and "Active Alerts" cards
- **AND** no "Degraded" or "Active Sessions" cards are shown
