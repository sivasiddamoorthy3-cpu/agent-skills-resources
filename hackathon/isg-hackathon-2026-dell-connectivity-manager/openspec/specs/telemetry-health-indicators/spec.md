# Telemetry Health Indicators – Spec

## ADDED Requirements

### Requirement: Per-Device Telemetry Health Classification

The system SHALL classify each device's telemetry health into one of three states (Green, Orange, Red) based on the recency and frequency of telemetry data received in the last hour.

#### Scenario: Device sending telemetry every 5 minutes (Green)

- **WHEN** a device has sent ≥12 telemetry data points in the last hour
- **THEN** the device's telemetry health is classified as `GREEN`
- **AND** the device is considered to be sending telemetry normally

#### Scenario: Device sending telemetry intermittently (Orange)

- **WHEN** a device has sent 3–4 telemetry data points in the last hour
- **THEN** the device's telemetry health is classified as `ORANGE`
- **AND** the device is considered to be sending telemetry intermittently

#### Scenario: Device not sending telemetry (Red)

- **WHEN** a device has sent 0 telemetry data points in the last hour
- **THEN** the device's telemetry health is classified as `RED`
- **AND** the device is considered to have stopped sending telemetry

#### Scenario: Device with 1–2 or 5–11 data points in the last hour

- **WHEN** a device has sent 1–2 data points in the last hour
- **THEN** the device's telemetry health is classified as `RED`
- **WHEN** a device has sent 5–11 data points in the last hour
- **THEN** the device's telemetry health is classified as `ORANGE`

### Requirement: Telemetry Health Classification is Backend-Computed

The system SHALL compute telemetry health classification on the backend by analyzing timestamps in telemetry data. No LLM call SHALL be made for this classification.

#### Scenario: Backend computes classification on dashboard stats request

- **WHEN** the `/api/dashboard/stats` endpoint is called
- **THEN** the response includes a `telemetryBreakdown` field with counts: `{ green: N, orange: N, red: N }`
- **AND** the classification is computed by counting telemetry data points per device within the last hour

#### Scenario: Device with no telemetry record

- **WHEN** a device exists in the registry but has no telemetry data at all
- **THEN** the device's telemetry health is classified as `RED`

### Requirement: Telemetry Health Badge Component

The system SHALL provide a visual badge component that renders the telemetry health state using traffic-light colors.

#### Scenario: Badge renders Green state

- **WHEN** a device's telemetry health is `GREEN`
- **THEN** the badge displays with a green color indicator and label "Healthy"

#### Scenario: Badge renders Orange state

- **WHEN** a device's telemetry health is `ORANGE`
- **THEN** the badge displays with an orange/amber color indicator and label "Intermittent"

#### Scenario: Badge renders Red state

- **WHEN** a device's telemetry health is `RED`
- **THEN** the badge displays with a red color indicator and label "No Data"
