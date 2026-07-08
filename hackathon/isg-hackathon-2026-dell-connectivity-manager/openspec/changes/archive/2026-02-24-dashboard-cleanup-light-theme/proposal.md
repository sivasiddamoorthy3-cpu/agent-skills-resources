## Why

The dashboard currently uses a dark theme, shows unnecessary cards (Degraded, Active Sessions, Fleet Avg CPU/Memory/Disk, Recent Devices), and the mock data doesn't align with a realistic connectivity–telemetry mapping. The application is also still branded as "Dell Device Manager" instead of the correct "Dell Connectivity Manager". These issues need to be addressed for a clean, demo-ready dashboard that uses Dell's light blue-and-white brand theme.

## What Changes

- **Remove** "Degraded" and "Active Sessions" summary cards from the main dashboard
- **Remove** Fleet Avg CPU/Memory/Disk health bars from the main dashboard
- **Remove** Recent Devices list from the main dashboard
- **Update** mock data for consistent connectivity–telemetry mapping: 7 online (5 green + 2 orange telemetry), 5 offline (all red telemetry)
- **Rename** application title from "Dell Device Manager" to "Dell Connectivity Manager" globally
- **Retheme** the entire frontend from dark (slate-900) to Dell's light blue-and-white brand theme

## Capabilities

### New Capabilities
- `dell-light-theme`: Global light theme using Dell brand colors (blue #0076CE primary, white backgrounds, gray-100/200 borders)

### Modified Capabilities
- `device-monitoring`: Remove Degraded card, Active Sessions card, Fleet Health bars, and Recent Devices from the dashboard. Update mock data for realistic connectivity–telemetry alignment.

## Impact

- **Frontend**: All pages (App.jsx, DashboardPage, ReportsPage, DeviceList, DeviceDetail, AlertsPage, SessionsPage) — rethemed from dark to light
- **Mock data**: `connectivity.json`, `telemetry.json`, `devices.json` — updated device statuses for 7 online / 5 offline distribution
- **Backend**: `main.py` — remove `fleetHealth` and `activeSessions` from dashboard stats response (optional cleanup)
- **No new dependencies**: Uses existing TailwindCSS utility classes
