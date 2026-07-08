# Dashboard Cleanup & Light Theme – Tasks

## 1. Mock Data Realignment

- [x] 1.1 Update `mock-data/connectivity.json`: set DCM-003, DCM-005, DCM-008, DCM-010, DCM-011 to `OFFLINE` (remove DEGRADED/UNKNOWN statuses), keep DCM-001, 002, 004, 006, 007, 009, 012 as `ONLINE`
- [x] 1.2 Update `mock-data/telemetry.json`: ensure DCM-001, 002, 004, 006, 012 have ≥12 data points in the last hour (GREEN); DCM-007, 009 have 3–11 points (ORANGE); DCM-003, 005, 008, 010, 011 have 0 recent points (RED)
- [x] 1.3 Update `mock-data/trends.json`: adjust daily snapshots to reflect 7 online / 5 offline / 0 degraded distribution

## 2. Dashboard Card Cleanup

- [x] 2.1 Remove "Degraded" card from `statCards` array in `DashboardPage.jsx`
- [x] 2.2 Remove "Active Sessions" card from `statCards` array in `DashboardPage.jsx`
- [x] 2.3 Remove the Fleet Avg CPU/Memory/Disk `FleetHealthCard` grid section and `FleetHealthCard` component from `DashboardPage.jsx`
- [x] 2.4 Remove the "Recent Devices" list section from `DashboardPage.jsx`
- [x] 2.5 Remove the Active Sessions panel section from `DashboardPage.jsx`
- [x] 2.6 Clean up unused imports in `DashboardPage.jsx` (Cpu, MemoryStick, HardDrive, Headphones, Monitor, StatusBadge, useNavigate, etc.)

## 3. Application Rename

- [x] 3.1 Update `App.jsx` nav bar title from "DCM Device Manager" to "Dell Connectivity Manager"
- [x] 3.2 Update `frontend/index.html` page title to "Dell Connectivity Manager"
- [x] 3.3 Update `DashboardPage.jsx` subtitle from "Overview of all DCM-managed devices" to "Manage and monitor Dell iDRAC-enabled devices across the enterprise"

## 4. Light Theme – App Shell & Navigation

- [x] 4.1 Update `App.jsx`: change `min-h-screen bg-slate-900` to `min-h-screen bg-gray-50`
- [x] 4.2 Update `App.jsx` nav bar: `bg-slate-800 border-b border-slate-700` → `bg-white border-b border-gray-200 shadow-sm`
- [x] 4.3 Update `App.jsx` nav title text: `text-white` → `text-gray-900`
- [x] 4.4 Update `App.jsx` nav links: active `bg-blue-600 text-white` → `bg-[#0076CE] text-white`; inactive `text-slate-300 hover:bg-slate-700` → `text-gray-600 hover:bg-gray-100 hover:text-gray-900`

## 5. Light Theme – Dashboard Page

- [x] 5.1 Update `DashboardPage.jsx` header text colors: `text-white` → `text-gray-900`, `text-slate-400` → `text-gray-500`
- [x] 5.2 Update `DashboardPage.jsx` refresh button: dark classes → `bg-gray-100 hover:bg-gray-200 text-gray-600 border border-gray-200`
- [x] 5.3 Update `DashboardPage.jsx` stat cards: replace dark tinted backgrounds with white + colored left border or light tinted backgrounds with gray-200 border
- [x] 5.4 Update `DashboardPage.jsx` telemetry cards: same light treatment as stat cards
- [x] 5.5 Update `DashboardPage.jsx` loading spinner: `text-blue-400` → `text-[#0076CE]`

## 6. Light Theme – Reports Page

- [x] 6.1 Update `ReportsPage.jsx` header and tab bar: dark backgrounds → white/gray-50 with gray-200 borders
- [x] 6.2 Update `ReportsPage.jsx` chart containers: `bg-slate-800 border-slate-700` → `bg-white border-gray-200`
- [x] 6.3 Update `ReportsPage.jsx` chart grid/axis colors: `#334155` → `#e5e7eb` (gray-200), `#64748b` → `#6b7280` (gray-500)
- [x] 6.4 Update `ReportsPage.jsx` tooltip styles: dark → white background with gray-200 border
- [x] 6.5 Update `ReportsPage.jsx` AI Analysis panel: dark backgrounds → white/gray-50 with gray-200 borders
- [x] 6.6 Update `ReportsPage.jsx` text colors: `text-white` → `text-gray-900`, `text-slate-400/500` → `text-gray-500`

## 7. Light Theme – Other Pages

- [x] 7.1 Update `DeviceList.jsx`: dark backgrounds → white, dark text → gray-900, borders → gray-200
- [x] 7.2 Update `DeviceDetail.jsx`: dark backgrounds → white, dark text → gray-900, borders → gray-200
- [x] 7.3 Update `AlertsPage.jsx`: dark backgrounds → white, dark text → gray-900, borders → gray-200
- [x] 7.4 Update `SessionsPage.jsx`: dark backgrounds → white, dark text → gray-900, borders → gray-200
- [x] 7.5 Update `StatusBadge.jsx` component: adjust badge colors for light background contrast if needed
- [x] 7.6 Update `TelemetryHealthBadge.jsx` component: adjust badge colors for light background contrast if needed
