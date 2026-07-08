## Context

The DCM Device Manager dashboard currently uses a dark (slate-900) theme and displays several cards that are not relevant for the demo: Degraded status, Active Sessions, Fleet Avg CPU/Memory/Disk, and Recent Devices. The mock data has 7 ONLINE, 2 DEGRADED, 2 OFFLINE, 1 UNKNOWN — which doesn't match the desired realistic distribution. The application is branded "Dell Device Manager" but should be "Dell Connectivity Manager".

## Goals / Non-Goals

**Goals:**
- Clean, minimal dashboard showing only: Total Devices, Online, Offline, Active Alerts + Telemetry Health cards
- Mock data aligned: 7 online (5 green telemetry, 2 orange), 5 offline (all red telemetry)
- Dell light brand theme (blue #0076CE primary, white bg, light gray borders)
- Rename to "Dell Connectivity Manager" across all UI

**Non-Goals:**
- Redesigning the Reports, Alerts, or Sessions pages layout (only retheme colors)
- Adding new features or API endpoints
- Changing backend logic beyond optional stats cleanup

## Decisions

### D1: Dell Light Theme via TailwindCSS Utilities

Replace dark classes (bg-slate-900, bg-slate-800, text-white, border-slate-700) with light equivalents (bg-white, bg-gray-50, text-gray-900, border-gray-200). Use Dell blue (#0076CE) as primary accent. No custom CSS file — all done via Tailwind utility swaps.

**Alternative**: Custom CSS theme file — rejected because the codebase already uses Tailwind utilities exclusively, and swapping classes is simpler and more maintainable.

### D2: Mock Data Realignment

Update `connectivity.json` to set DCM-003, DCM-005, DCM-008, DCM-010, DCM-011 as OFFLINE. Keep DCM-001, 002, 004, 006, 007, 009, 012 as ONLINE. Remove DEGRADED and UNKNOWN statuses entirely.

Update `telemetry.json` so that:
- DCM-001, 002, 004, 006, 012 → 12+ data points in last hour (GREEN)
- DCM-007, 009 → 3–11 data points in last hour (ORANGE)
- DCM-003, 005, 008, 010, 011 → 0 data points / stale (RED, matches offline)

### D3: Dashboard Card Removal Strategy

Remove cards by editing `DashboardPage.jsx` only:
- Drop "Degraded" and "Active Sessions" from `statCards` array
- Remove the `FleetHealthCard` grid section entirely
- Remove the "Recent Devices" list section entirely
- Keep the existing telemetry health cards row

### D4: Global Rename

Search-and-replace "DCM Device Manager" → "Dell Connectivity Manager" and "Dell Device Manager" → "Dell Connectivity Manager" across all frontend files. The nav bar title in `App.jsx` is the primary location.

## Risks / Trade-offs

- **[Theme scope]** → Light theme requires touching every page component. Mitigated by doing systematic class swaps using a consistent mapping table.
- **[Mock data coherence]** → Changing connectivity statuses may affect other pages (DeviceList, DeviceDetail). Mitigated by keeping `devices.json` unchanged (only connectivity statuses change).
- **[Degraded removal]** → StatusBadge component still supports DEGRADED for device detail views. Keeping it for compatibility — only removing the dashboard summary card.
