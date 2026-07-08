# Dashboard Monitoring & Reports – Proposal

## Why

The current dashboard shows basic device counts (Online/Offline/Degraded) and fleet-average resource metrics but lacks visibility into **telemetry health state** per device and provides no **trend reporting** or **AI-driven analysis**. Operations teams need to quickly see which devices are failing to send telemetry, understand connectivity and telemetry trends over time, and get AI-generated insights to proactively address fleet issues.

## What Changes

- **Enhanced dashboard summary cards** showing connectivity state breakdown (Online/Offline) and telemetry health state per device using a traffic-light model (Green/Orange/Red based on telemetry recency).
- **New Reports tab** with connectivity trend charts, telemetry trend charts, and selectable time ranges (daily, monthly, yearly).
- **AI-powered report insights** — a single consolidated LLM call (triggered on-demand) with pre-digested context covering all five analysis dimensions (connectivity trends, telemetry trends, daily/monthly/yearly patterns), replacing per-agent LLM calls for efficiency.
- **Structured log pre-processor** — deterministic log formatter that deduplicates, annotates temporal patterns, and cross-references telemetry/connectivity state before LLM ingestion for higher-quality AI output.

## Capabilities

### New Capabilities

- `telemetry-health-indicators`: Per-device telemetry health classification — Green (sending every 5 min), Orange (3–4 reports in last hour), Red (no data in last hour) — displayed on the dashboard.
- `reports-trends`: New Reports tab with connectivity and telemetry trend charts supporting daily, monthly, and yearly time ranges, backed by historical mock data.
- `ai-report-insights`: Single consolidated AI analysis endpoint that pre-processes trend data deterministically (compute stats, detect anomalies via std-deviation), then makes one LLM call with structured context to generate insights across all five dimensions (connectivity trend, telemetry trend, daily, monthly, yearly). Zero LLM calls for dashboard rendering or chart data.
- `log-preprocessor`: Deterministic log formatting layer that sorts chronologically, groups by severity, deduplicates repeated messages (shows count + frequency), adds computed annotations (e.g., "recurring every ~10min"), and inlines correlated telemetry/connectivity state — reducing token usage ~60% and improving LLM comprehension.

### Modified Capabilities

- `device-monitoring`: Dashboard summary cards updated to include telemetry state breakdown (Green/Orange/Red counts) alongside existing connectivity state breakdown (Online/Offline).

## Impact

- `frontend/src/pages/DashboardPage.jsx` – Add telemetry health summary cards with traffic-light indicators.
- `frontend/src/pages/ReportsPage.jsx` – New page with connectivity and telemetry trend charts (daily/monthly/yearly).
- `frontend/src/components/TelemetryHealthBadge.jsx` – New component for Green/Orange/Red telemetry status.
- `frontend/src/App.jsx` – Add Reports route and nav entry.
- `frontend/src/services/api.js` – Add API calls for trend data and AI report analysis.
- `backend/routers/reports.py` – New router for trend data endpoints.
- `backend/routers/ai.py` – New endpoints for AI report agent analysis.
- `backend/main.py` – Register reports router.
- `mock-data/trends.json` – 30 fleet-level daily snapshots (~2KB) with onlineCount, offlineCount, telemetryGreen/Orange/Red. Monthly and yearly data derived algorithmically by the backend.
- `backend/ai/log_preprocessor.py` – New module: deterministic log formatter for AI context preparation.
- `backend/ai/trend_analyzer.py` – New module: deterministic trend stats computation (averages, deltas, anomaly flags) feeding into the single LLM call.

## Design Decisions

- **Mock data strategy**: Keep 12 devices (sufficient archetype variety). Trend data is 30 fleet-level daily snapshots; monthly/yearly views are derived algorithmically with controlled variance — no large hand-crafted fixtures.
- **AI call efficiency**: Telemetry health classification (Green/Orange/Red), trend computation, and anomaly detection are all deterministic (zero LLM calls). LLM is invoked only once when the user clicks "AI Analysis" on the reports page, with all five insight dimensions in a single structured prompt.
- **Log formatting for AI**: Logs are pre-processed into a compact diagnostic block before LLM ingestion — deduplicated with counts, chronologically sorted, annotated with frequency patterns, and cross-referenced with telemetry/connectivity state. This reduces token usage and improves result quality.

## Non-Goals

- Real-time streaming telemetry (polling-based refresh is sufficient for POC).
- Configurable alert thresholds for telemetry health (fixed thresholds for now).
- AI agent training or fine-tuning (agents use prompt-based analysis on mock data).
- Multiple LLM calls per report view (consolidated into one call by design).
- Per-device trend data in mock files (fleet-level aggregates only, derived per-device if needed).
