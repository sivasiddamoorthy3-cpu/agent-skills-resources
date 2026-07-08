# Dashboard Monitoring & Reports – Design

## Context

The DCM Device Manager prototype already has a working dashboard (`DashboardPage.jsx`) showing device counts by connectivity state (Online/Offline/Degraded/Unknown), fleet-average resource metrics (CPU/Memory/Disk), active sessions, and a recent devices list. The backend serves data from in-memory JSON fixtures via `database.py`, and the AI layer (`backend/ai/`) uses rule-based pattern matching with no LLM dependency.

This change extends the dashboard with telemetry health indicators, adds a Reports tab with trend charts, and introduces a single consolidated AI analysis endpoint with a log pre-processor — all while keeping mock data minimal and LLM calls to exactly one per user-initiated analysis.

## Goals / Non-Goals

**Goals:**

- Add telemetry health classification (Green/Orange/Red) to the dashboard summary cards.
- Build a Reports page with connectivity and telemetry trend charts (daily/monthly/yearly).
- Implement a single AI analysis endpoint that covers all five insight dimensions in one LLM call.
- Create a deterministic log pre-processor that formats logs for optimal LLM comprehension.
- Keep mock data compact: 30 fleet-level daily snapshots for trends (~2KB).

**Non-Goals:**

- Per-device trend history in mock data (fleet-level aggregates only).
- Multiple LLM calls per report view.
- Real-time streaming or WebSocket-based updates.
- Configurable telemetry health thresholds.

## Decisions

### Decision 1: Telemetry Health Classification — Pure Deterministic Logic

**Choice:** Compute telemetry health (Green/Orange/Red) in the backend using timestamp analysis, not LLM.

**Rationale:** This is a simple time-based classification:
- **Green**: ≥12 data points in the last hour (every 5 min)
- **Orange**: 3–4 data points in the last hour (intermittent)
- **Red**: 0 data points in the last hour (no telemetry)

No AI needed — it's a threshold check against `telemetry.json` timestamps. The classification runs in `database.py` (or a new helper) and is returned via the existing `/api/dashboard/stats` endpoint with an added `telemetryBreakdown` field.

**Alternatives considered:**
- LLM-based classification → Overkill, adds latency and cost for a simple threshold check.
- Frontend-only classification → Pushes logic to the client; better to centralize in backend.

### Decision 2: Trend Data — Compact Snapshots + Algorithmic Derivation

**Choice:** Store 30 daily fleet-level snapshots in `mock-data/trends.json`. Backend derives monthly/yearly views algorithmically.

**Data shape per entry:**
```json
{
  "date": "2026-01-25",
  "onlineCount": 9,
  "offlineCount": 2,
  "degradedCount": 1,
  "telemetryGreen": 8,
  "telemetryOrange": 2,
  "telemetryRed": 2
}
```

**Derivation logic in `backend/routers/reports.py`:**
- `GET /api/reports/trends?range=daily` → Return last 30 snapshots as-is.
- `GET /api/reports/trends?range=monthly` → Generate 12 monthly data points by averaging the 30-day data with controlled per-month variance (±10–15%).
- `GET /api/reports/trends?range=yearly` → Generate 3 yearly data points by averaging monthly data with wider variance (±20%).

**Rationale:** Keeps `trends.json` under 2KB while providing realistic chart data across all three time ranges. The variance algorithm uses a seeded random to ensure consistent results across requests.

**Alternatives considered:**
- Full 365-day mock data → Bloated file (~15KB), tedious to hand-craft, no real benefit.
- Frontend-generated fake data → Breaks the architecture pattern (backend serves all data).

### Decision 3: Single Consolidated AI Report Analysis — One LLM Call

**Choice:** One backend endpoint `POST /api/ai/report-insights` that:
1. Deterministically pre-processes trend data (stats, deltas, anomaly flags).
2. Deterministically pre-processes logs via the log pre-processor.
3. Makes **one** LLM call with a structured prompt requesting insights across 5 dimensions.
4. Returns structured JSON with sections: `connectivityTrend`, `telemetryTrend`, `daily`, `monthly`, `yearly`.

**Architecture:**

```
User clicks "AI Analysis" on Reports page
        │
        ▼
┌─────────────────────────────────────────────────────┐
│  POST /api/ai/report-insights                       │
│  { range: "daily"|"monthly"|"yearly" }              │
└───────────────────────┬─────────────────────────────┘
                        │
        ┌───────────────▼───────────────┐
        │  trend_analyzer.py            │
        │  (deterministic)              │
        │                               │
        │  • Load trend data for range  │
        │  • Compute: avg, min, max,    │
        │    delta (start→end),         │
        │    std deviation              │
        │  • Flag anomalies (>2σ)       │
        │  • Compute correlations       │
        │    (conn↔telemetry)           │
        └───────────────┬───────────────┘
                        │
        ┌───────────────▼───────────────┐
        │  log_preprocessor.py          │
        │  (deterministic)              │
        │                               │
        │  • Sort logs chronologically  │
        │  • Group by severity          │
        │  • Deduplicate (show ×count)  │
        │  • Annotate frequency         │
        │  • Inline telemetry/conn      │
        │    state per device           │
        │  • Output: compact text block │
        └───────────────┬───────────────┘
                        │
                        ▼
        ┌───────────────────────────────┐
        │  ONE LLM CALL                 │
        │                               │
        │  System: "You are a fleet     │
        │  operations analyst..."       │
        │                               │
        │  User: structured context     │
        │  block with pre-computed      │
        │  stats + formatted logs       │
        │                               │
        │  Response format: JSON with   │
        │  5 insight sections           │
        └───────────────┬───────────────┘
                        │
                        ▼
        Return to frontend as structured JSON
```

**Rationale:** 5 separate LLM calls for 5 dimensions = 5× latency, 5× cost, and redundant context. A single call with structured prompt achieves the same output quality. The pre-processing reduces token count ~60% vs sending raw JSON.

**Alternatives considered:**
- 5 separate agent endpoints → 5× latency and cost, redundant context in each call.
- Fully rule-based (no LLM) → Possible but loses the natural-language insight value that makes the demo compelling.
- Streaming LLM response → Adds complexity for a POC; batch response is sufficient.

### Decision 4: Log Pre-Processor Output Format

**Choice:** Transform raw log JSON into a compact diagnostic text block before LLM ingestion.

**Example transformation:**

Input (raw JSON — 8 log entries for DCM-003):
```json
[
  {"timestamp": "...", "level": "ERROR", "message": "Failed to push telemetry: connection timeout after 30s"},
  {"timestamp": "...", "level": "ERROR", "message": "Failed to push telemetry: connection timeout after 30s"},
  ...
]
```

Output (formatted diagnostic block):
```
=== FLEET LOG DIGEST (last 24h) ===

DEVICE DCM-003 [DEGRADED | latency:250ms]
  ERRORS (4, 2 patterns):
    [×3] "Failed to push telemetry: connection timeout" (05:00,05:15,05:20 ~every 10min)
    [×1] "DNS resolution failed for telemetry-ingest.contoso.com" (05:10)
  WARNINGS (4):
    05:18 CPU sustained >90% for 10min
    05:17 Memory at 88.1% approaching threshold
    05:05 Heartbeat response elevated: 1200ms
    04:55 Disk I/O latency spike: 450ms
  TELEMETRY: cpu=92.3%↑ mem=88.4%↑ disk=79.0%↑

DEVICE DCM-005 [OFFLINE | last seen 2026-02-19T22:15]
  ERRORS (3):
    22:15 CRITICAL: Agent OOM killed (exit 137)
    22:14 Memory allocation failed: 512MB
    22:14 System memory critical: 98.5%
  WARNINGS (2):
    22:10 Memory leak in telemetry collector
    22:05 Telemetry buffer 256MB (limit 512MB)
  TELEMETRY: STALE (no data since 22:00)

HEALTHY DEVICES (8): DCM-001,002,004,006,007,009,012 — no errors
DCM-011: UNKNOWN — no log data
```

**Rationale:** Deduplication with counts (`×3`) tells the LLM it's a recurring pattern. Inline telemetry context avoids the LLM having to correlate across separate data blocks. Healthy devices are summarized in one line to save tokens. ~60% fewer tokens than raw JSON.

### Decision 5: Frontend Reports Page — Tab-Based Layout with On-Demand AI

**Choice:** New `ReportsPage.jsx` with:
- **Tab bar**: Daily | Monthly | Yearly (controls chart time range)
- **Two chart panels**: Connectivity trend (line chart) + Telemetry health trend (stacked bar chart)
- **"AI Analysis" button**: Triggers the single LLM call, shows results in a collapsible panel below charts
- **Chart library**: Recharts (already in use for telemetry charts in `DeviceDetail.jsx`)

```
┌─────────────────────────────────────────────────────────┐
│  Reports                            [Daily|Monthly|Yearly] │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  ┌─────────────────────┐  ┌─────────────────────────┐  │
│  │ Connectivity Trend   │  │ Telemetry Health Trend  │  │
│  │  ───Online           │  │  ■ Green  ■ Orange      │  │
│  │  ───Offline          │  │  ■ Red                  │  │
│  │  ───Degraded         │  │                         │  │
│  │  (line chart)        │  │  (stacked bar chart)    │  │
│  └─────────────────────┘  └─────────────────────────┘  │
│                                                         │
│  [🤖 AI Analysis]                                      │
│  ┌─────────────────────────────────────────────────┐   │
│  │ ▸ Connectivity Insights                          │   │
│  │ ▸ Telemetry Insights                             │   │
│  │ ▸ Period Analysis (Daily/Monthly/Yearly)         │   │
│  └─────────────────────────────────────────────────┘   │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

**Rationale:** Charts load instantly (deterministic data). AI analysis is triggered only when the user wants it — zero LLM calls on page load. Collapsible sections keep the UI clean.

### Decision 6: Dashboard Telemetry Health Cards — Extend Existing Stats Endpoint

**Choice:** Add `telemetryBreakdown: { green: N, orange: N, red: N }` to the existing `/api/dashboard/stats` response. Add three new summary cards to `DashboardPage.jsx` using the traffic-light color scheme.

**Rationale:** Avoids a new endpoint. The telemetry classification logic runs server-side in `database.py` alongside existing `get_fleet_health()`. Frontend just renders three new cards.

## New API Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/api/reports/trends` | GET | Trend data. Query param: `range=daily\|monthly\|yearly`. Returns array of daily snapshots or derived aggregates. |
| `/api/ai/report-insights` | POST | Consolidated AI analysis. Body: `{ range }`. Returns 5 insight sections from single LLM call. |

## Modified Endpoints

| Endpoint | Change |
|---|---|
| `/api/dashboard/stats` | Add `telemetryBreakdown: { green, orange, red }` to response |

## New Files

| File | Purpose |
|---|---|
| `mock-data/trends.json` | 30 fleet-level daily snapshots |
| `backend/routers/reports.py` | Trend data router with algorithmic derivation |
| `backend/ai/log_preprocessor.py` | Deterministic log formatter for LLM context |
| `backend/ai/trend_analyzer.py` | Deterministic trend stats computation |
| `frontend/src/pages/ReportsPage.jsx` | Reports page with trend charts + AI panel |
| `frontend/src/components/TelemetryHealthBadge.jsx` | Green/Orange/Red badge component |

## Modified Files

| File | Change |
|---|---|
| `backend/main.py` | Register `reports` router |
| `backend/database.py` | Add `get_trends()`, `get_telemetry_health_breakdown()` |
| `backend/routers/ai.py` | Add `/report-insights` endpoint |
| `frontend/src/App.jsx` | Add Reports nav link and route |
| `frontend/src/services/api.js` | Add `getTrends()`, `getReportInsights()` API calls |
| `frontend/src/pages/DashboardPage.jsx` | Add telemetry health summary cards |

## Risks / Trade-offs

- **[Seeded random for trend derivation]** → Consistent across requests but may produce unrealistic patterns. Mitigation: Tune variance bounds and visually inspect chart output.
- **[Single LLM call may hit token limits]** → If fleet grows beyond 12 devices, the pre-processed context could exceed model context window. Mitigation: Log pre-processor already compresses aggressively; for 12 devices this is well within limits.
- **[LLM dependency for AI analysis]** → If no API key is configured, the AI analysis button should gracefully degrade to rule-based insights. Mitigation: Add fallback to rule-based report generator (already exists in `reporter.py`).
- **[Recharts bundle size]** → Already a dependency, no incremental cost. Stacked bar chart is a built-in Recharts component.

## Open Questions

- Which LLM provider/model to use for the single report-insights call? (Azure OpenAI GPT-4o-mini is the likely candidate for cost efficiency.)
- Should the AI analysis response be cached to avoid repeated LLM calls for the same time range?
