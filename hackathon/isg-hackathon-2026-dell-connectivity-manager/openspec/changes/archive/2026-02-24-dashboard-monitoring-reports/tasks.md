# Dashboard Monitoring & Reports – Tasks

## 1. Mock Data

- [x] 1.1 Create `mock-data/trends.json` with 30 fleet-level daily snapshots containing `date`, `onlineCount`, `offlineCount`, `degradedCount`, `telemetryGreen`, `telemetryOrange`, `telemetryRed` fields (all counts summing to 12 per entry)
- [x] 1.2 Update `backend/database.py` to load `trends.json` on startup and expose `get_trends()` accessor function

## 2. Backend – Telemetry Health Classification

- [x] 2.1 Add `get_telemetry_health_breakdown()` function in `backend/database.py` that classifies each device as Green (≥12 points/hr), Orange (3–11 points/hr), or Red (0–2 points/hr) based on telemetry timestamps
- [x] 2.2 Update `/api/dashboard/stats` endpoint in `backend/main.py` to include `telemetryBreakdown: { green, orange, red }` in the response

## 3. Backend – Reports Trend Endpoint

- [x] 3.1 Create `backend/routers/reports.py` with `GET /api/reports/trends` endpoint accepting `range` query param (`daily`, `monthly`, `yearly`)
- [x] 3.2 Implement daily handler: return last 30 snapshots from `trends.json` as-is
- [x] 3.3 Implement monthly handler: derive 12 monthly data points by averaging daily data with ±10–15% seeded variance
- [x] 3.4 Implement yearly handler: derive 3 yearly data points from monthly averages with ±20% seeded variance
- [x] 3.5 Register `reports.router` in `backend/main.py`

## 4. Backend – Log Preprocessor

- [x] 4.1 Create `backend/ai/log_preprocessor.py` with `format_fleet_logs()` function
- [x] 4.2 Implement chronological sorting within each device group
- [x] 4.3 Implement severity grouping (ERRORS first, then WARNINGS; omit INFO/DEBUG)
- [x] 4.4 Implement message deduplication with `[×N]` count prefix and timestamp list
- [x] 4.5 Implement frequency annotation (e.g., `~every 10min`) for regular-interval duplicates
- [x] 4.6 Implement telemetry/connectivity state cross-referencing inline per device header
- [x] 4.7 Implement healthy device compression (single summary line for devices with no errors/warnings)

## 5. Backend – Trend Analyzer

- [x] 5.1 Create `backend/ai/trend_analyzer.py` with `compute_trend_stats()` function
- [x] 5.2 Implement stat computation: avg, min, max, start-to-end delta, std deviation for each trend metric
- [x] 5.3 Implement anomaly flagging for data points deviating >2σ from mean
- [x] 5.4 Implement connectivity-telemetry correlation detection

## 6. Backend – AI Report Insights Endpoint

- [x] 6.1 Add `POST /api/ai/report-insights` endpoint in `backend/routers/ai.py`
- [x] 6.2 Wire endpoint to call `trend_analyzer.compute_trend_stats()` then `log_preprocessor.format_fleet_logs()`
- [x] 6.3 Construct structured LLM prompt with system role ("fleet operations analyst") and pre-computed context
- [x] 6.4 Parse LLM JSON response into 5 sections: `connectivityTrend`, `telemetryTrend`, `daily`, `monthly`, `yearly`
- [x] 6.5 Implement graceful fallback to rule-based insights when no LLM API key is configured or LLM call fails (use existing `reporter.py` logic, set `source: "rule-based"`)

## 7. Frontend – Dashboard Telemetry Health Cards

- [x] 7.1 Create `frontend/src/components/TelemetryHealthBadge.jsx` with Green/Orange/Red badge rendering
- [x] 7.2 Update `DashboardPage.jsx` to add three telemetry health summary cards (Healthy/Intermittent/No Data) using `telemetryBreakdown` from stats API

## 8. Frontend – Reports Page

- [x] 8.1 Create `frontend/src/pages/ReportsPage.jsx` with tab bar (Daily/Monthly/Yearly)
- [x] 8.2 Implement connectivity trend line chart (Online/Offline/Degraded series) using Recharts
- [x] 8.3 Implement telemetry health trend stacked bar chart (Green/Orange/Red segments) using Recharts
- [x] 8.4 Wire tab switching to fetch `GET /api/reports/trends?range=<selected>` and re-render charts

## 9. Frontend – AI Analysis Panel on Reports

- [x] 9.1 Add "AI Analysis" button to `ReportsPage.jsx` that calls `POST /api/ai/report-insights`
- [x] 9.2 Implement loading state while AI analysis is in progress
- [x] 9.3 Render AI results in three collapsible sections: Connectivity Insights, Telemetry Insights, Period Analysis

## 10. Frontend – Navigation & API Service

- [x] 10.1 Add "Reports" NavLink to `App.jsx` navigation bar (between Sessions and Alerts) with chart icon
- [x] 10.2 Add `/reports` route to `App.jsx` Routes pointing to `ReportsPage`
- [x] 10.3 Add `getTrends(range)` and `getReportInsights(range)` functions to `frontend/src/services/api.js`
