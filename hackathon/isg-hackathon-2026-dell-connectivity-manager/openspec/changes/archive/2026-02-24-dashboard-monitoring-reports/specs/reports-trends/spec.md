# Reports & Trends – Spec

## ADDED Requirements

### Requirement: Trend Data Endpoint

The system SHALL provide a REST endpoint that returns fleet-level trend data for connectivity and telemetry health over time, supporting daily, monthly, and yearly time ranges.

#### Scenario: Fetch daily trend data

- **WHEN** a client calls `GET /api/reports/trends?range=daily`
- **THEN** the system returns the last 30 daily snapshots from `trends.json`
- **AND** each entry contains: `date`, `onlineCount`, `offlineCount`, `degradedCount`, `telemetryGreen`, `telemetryOrange`, `telemetryRed`

#### Scenario: Fetch monthly trend data

- **WHEN** a client calls `GET /api/reports/trends?range=monthly`
- **THEN** the system returns 12 monthly data points derived algorithmically from the 30-day data
- **AND** each monthly value is the average of the daily data with ±10–15% controlled variance
- **AND** the variance uses a seeded random for consistent results across requests

#### Scenario: Fetch yearly trend data

- **WHEN** a client calls `GET /api/reports/trends?range=yearly`
- **THEN** the system returns 3 yearly data points derived from monthly averages with ±20% variance
- **AND** the variance uses a seeded random for consistent results across requests

#### Scenario: Invalid range parameter

- **WHEN** a client calls `GET /api/reports/trends` with an invalid or missing `range` parameter
- **THEN** the system defaults to `daily`

### Requirement: Compact Mock Trend Data

The system SHALL store trend data as 30 fleet-level daily snapshots in `mock-data/trends.json`, keeping the file under 2KB. Monthly and yearly data SHALL be derived algorithmically by the backend.

#### Scenario: Trend data loaded on startup

- **WHEN** the backend application starts
- **THEN** `mock-data/trends.json` is loaded into memory alongside existing mock data files

#### Scenario: Trend data shape

- **WHEN** trend data is loaded
- **THEN** each entry contains exactly the fields: `date` (ISO date string), `onlineCount` (integer), `offlineCount` (integer), `degradedCount` (integer), `telemetryGreen` (integer), `telemetryOrange` (integer), `telemetryRed` (integer)
- **AND** all count fields sum to 12 (total devices) per entry

### Requirement: Reports Page with Trend Charts

The system SHALL provide a Reports page accessible via the main navigation, displaying connectivity and telemetry trend charts with selectable time ranges.

#### Scenario: User navigates to Reports page

- **WHEN** a user clicks the "Reports" nav link
- **THEN** the Reports page loads with two chart panels: Connectivity Trend (line chart) and Telemetry Health Trend (stacked bar chart)
- **AND** the default time range is "Daily"

#### Scenario: User switches time range

- **WHEN** a user clicks the "Monthly" or "Yearly" tab
- **THEN** both charts update to show the selected time range data
- **AND** the data is fetched from `GET /api/reports/trends?range=<selected>`

#### Scenario: Connectivity trend chart display

- **WHEN** the connectivity trend chart renders
- **THEN** it displays three line series: Online (green), Offline (red), Degraded (amber)
- **AND** the X-axis shows dates and Y-axis shows device counts

#### Scenario: Telemetry health trend chart display

- **WHEN** the telemetry health trend chart renders
- **THEN** it displays a stacked bar chart with three segments: Green, Orange, Red
- **AND** each bar represents one time period (day, month, or year)

### Requirement: Reports Navigation Entry

The system SHALL add a "Reports" link to the main navigation bar, positioned between "Sessions" and "Alerts".

#### Scenario: Reports nav link is visible

- **WHEN** the application loads
- **THEN** the navigation bar includes a "Reports" link with a chart icon
- **AND** clicking it navigates to `/reports`

#### Scenario: Reports nav link active state

- **WHEN** the user is on the Reports page
- **THEN** the "Reports" nav link is highlighted as active
