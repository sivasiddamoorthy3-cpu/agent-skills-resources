# Device Monitoring – Spec (Delta)

## MODIFIED Requirements

### Requirement: Telemetry State Display

The system shall capture and display telemetry metrics (CPU, Memory, Disk) emitted by DCM clients. The dashboard summary cards SHALL now include a telemetry health breakdown (Green/Orange/Red counts) alongside the existing connectivity state breakdown (Online/Offline/Degraded/Unknown).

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
- **AND** the dashboard renders three additional summary cards: "Telemetry Healthy" (green), "Telemetry Intermittent" (orange), "Telemetry No Data" (red)

#### Scenario: Telemetry health cards use traffic-light colors

- **WHEN** the telemetry health summary cards render
- **THEN** the Green card uses an emerald/green color scheme
- **AND** the Orange card uses an amber/orange color scheme
- **AND** the Red card uses a red color scheme
- **AND** each card shows the count of devices in that state
