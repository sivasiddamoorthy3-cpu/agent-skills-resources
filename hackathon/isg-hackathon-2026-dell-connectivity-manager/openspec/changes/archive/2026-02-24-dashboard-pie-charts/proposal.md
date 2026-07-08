## Why

The dashboard currently uses flat tile/card grids for connectivity status (Total/Online/Offline/Alerts) and telemetry health (Healthy/Intermittent/No Data). Pie charts provide a more intuitive, at-a-glance visualization of proportional breakdowns, making it immediately clear how the fleet is distributed across states.

## What Changes

- **Replace** the 4-tile connectivity status card grid with a single pie chart showing Total Devices split into Online vs Offline segments
- **Replace** the 3-tile telemetry health card grid with a single pie chart showing device telemetry health split into Healthy/Intermittent/No Data segments (based on last 1 hour)
- **Keep** the Active Alerts count as a small summary card alongside the charts
- **Layout**: Two pie charts side by side on the dashboard, with center labels showing total count

## Capabilities

### New Capabilities

_(none)_

### Modified Capabilities

- `device-monitoring`: Dashboard visualization changes from tile cards to pie charts for connectivity and telemetry breakdowns

## Impact

- **Frontend**: `DashboardPage.jsx` — complete rewrite of the visualization section
- **Dependencies**: Uses existing Recharts library (already installed for ReportsPage)
- **Backend**: No changes — same `/api/dashboard/stats` endpoint with `statusBreakdown` and `telemetryBreakdown`
- **No new API endpoints or data changes**
