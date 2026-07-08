# Mock Data – Spec

## ADDED Requirements

### Requirement: Device Registry Mock Data

The system shall provide a set of mock device records representing a realistic fleet of Dell iDRAC-managed devices.

#### Scenario: Mock device registry is loaded

- **WHEN** the application starts
- **THEN** at least 10 mock devices are available in the device registry
- **AND** each device is identified by an iDRAC service tag (7-character alphanumeric string)
- **AND** devices include product (PowerEdge), model (PowerEdge R750), and dcmVersion fields
- **AND** devices span multiple locations, iDRAC versions (Enterprise/Express), and varied tags (production, staging, tier-1, tier-2)

### Requirement: Connectivity Event Mock Data

The system shall provide mock connectivity events showing varied device states with connectivity history.

#### Scenario: Mock connectivity data is loaded

- **WHEN** the application starts
- **THEN** each mock device has connectivity data with realistic status distribution
- **AND** statuses include only ONLINE and OFFLINE
- **AND** each device includes a `connectivityHistory` array with timestamped ONLINE/OFFLINE status transitions for graphing
- **AND** uptime values are realistic (no IP, protocol, or latency fields)

### Requirement: Telemetry Event Mock Data

The system shall provide mock telemetry events with iDRAC time-series data.

#### Scenario: Mock telemetry data is loaded

- **WHEN** the application starts
- **THEN** each mock device has a `telemetry_state` metric with values containing `latencyMinutes`, `messageCount`, and derived `state` (GREEN/ORANGE/RED) sampled every 5 minutes
- **AND** state is derived from latency: GREEN (< 15 min), ORANGE (> 45 min), RED (> 60 min)
- **AND** each device has a `telemetryStatus` field (GREEN, ORANGE, or RED)
- **AND** devices with connectivity OFFLINE have telemetryStatus forced to RED
- **AND** some online devices have ORANGE telemetry status (elevated latency)

### Requirement: Log Entry Mock Data

The system shall provide mock log entries with varied severity levels and realistic messages.

#### Scenario: Mock log data is loaded

- **WHEN** the application starts
- **THEN** each mock device (identified by iDRAC service tag) has log entries spanning INFO, WARN, ERROR, and DEBUG levels
- **AND** log messages simulate real Dell Connectivity Manager agent scenarios (connection timeouts, config updates, telemetry failures)
- **AND** some devices have error clusters suitable for AI analysis demonstration
