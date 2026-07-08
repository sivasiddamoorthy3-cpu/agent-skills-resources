# Dell Connectivity Manager
Manage and monitor Dell iDRAC-enabled devices across the enterprise.

## Quick Links

- **[Project Specification](./SPEC.md)** – Full requirements, architecture, task breakdown, and open questions.
- **[OpenSpec Tasks](./openspec/changes/dcm-device-manager/tasks.md)** – Implementation task checklist.
- **[Confluence Page](./CONFLUENCE-PAGE.md)** – Full AI-powered development journey with prompts, steps, and models used.

## Features

- **Dashboard** – Fleet health overview with status breakdown, proactive alert scanning on load (detects OFFLINE/RED/ORANGE devices immediately), active sessions, and auto-refresh
- **Monitor** – Connectivity state (ONLINE/OFFLINE) & Telemetry state (GREEN/ORANGE/RED) with timeline charts
- **Manage** – SAC on-demand & Remote support assist with SSH session provisioning, embedded web terminal (xterm.js), duplicate session prevention, randomized mock usernames, session state sync across pages, and auto-expiry with live countdown timer
- **Reports** – Fleet connectivity & telemetry trends (daily/monthly/yearly) with AI-powered insights (rule-based or LLM)
- **AI Intelligence** – Log analysis, summarization, reporting, suggestions, anomaly detection, multi-agent analysis (RCA, cluster diagnostics)
- **Alerts** – AI-powered anomaly scanning across all devices with deduplication

## Tech Stack

| Layer | Technology |
|---|---|
| **Backend** | Python 3.10+, FastAPI, Uvicorn, Pydantic v2 |
| **Frontend** | React 18, Vite, TailwindCSS, Recharts, Lucide Icons, React Router, xterm.js (embedded terminal) |
| **Data** | JSON mock data fixtures (SQLite-ready interfaces) |
| **AI (Current)** | Rule-based engine: pattern matching, heuristic scoring, threshold-based anomaly detection |
| **AI (Future)** | Azure OpenAI (GPT-4o / GPT-4o-mini), text-embedding-3-small |
| **AI Frameworks** | LangChain / Semantic Kernel / AutoGen (planned for agentic workflows) |
| **AI Techniques** | RAG (FAISS / Azure AI Search), ReAct agents, tool-calling, chain-of-thought |

### AI Modules

| Module | What It Does | Technique |
|---|---|---|
| `analyzer.py` | Root cause detection from logs | Keyword pattern matching, error clustering, frequency analysis |
| `summarizer.py` | Natural-language log summaries | Log level counting, key event extraction, time-range detection |
| `reporter.py` | Device health reports | Multi-source aggregation, threshold-based health scoring |
| `suggester.py` | Actionable recommendations | Pattern-to-action mapping, confidence scoring, impact estimation |
| `alerter.py` | Anomaly detection & alerts | Telemetry state (RED/ORANGE) detection, connectivity OFFLINE, error spike analysis |
| `multi_agent.py` | Multi-agent analysis orchestrator | Coordinates cluster + analysis agents, aggregates results into tabbed view |
| `trend_analyzer.py` | Trend statistics & anomaly detection | Z-score anomaly detection, delta calculation, cross-metric correlation |
| `log_preprocessor.py` | Fleet log digest formatting | Aggregates all device logs into structured digest for LLM/rule-based analysis |
| `agents/cluster_agents.py` | Domain-specific data collection | Kubernetes, Dynatrace, Database, Kafka cluster agents |
| `agents/analysis_agents.py` | Cross-domain analysis | RCA Agent, Analyst Agent, Summary Agent, Suggest Agent |

> **Architecture Note:** Each AI module exposes a clean function interface (e.g., `analyze_logs()`, `summarize_logs()`) that returns structured JSON. These interfaces are **LLM-ready** — swap the function body to call Azure OpenAI / LangChain without changing the API contract. See [`design.md`](./openspec/changes/dcm-device-manager/design.md) for the full AI architecture, LLM integration path, candidate models, and agentic vision.

## Project Structure

```
isg-hackathon-2026/
├── backend/                  # FastAPI backend
│   ├── main.py               # App entry point
│   ├── database.py           # Data access layer (mock data)
│   ├── models.py             # Pydantic models
│   ├── requirements.txt      # Python dependencies
│   ├── routers/              # API route handlers
│   │   ├── devices.py        # Device, connectivity, telemetry, logs, SAC, support, auto-alerts, ai-analysis
│   │   ├── alerts.py         # Alert CRUD
│   │   ├── ai.py             # AI report-insights endpoint
│   │   └── reports.py        # Trend data endpoint (daily/monthly/yearly)
│   └── ai/                   # AI modules
│       ├── analyzer.py       # Log analysis & root cause detection
│       ├── summarizer.py     # Log summarization
│       ├── reporter.py       # Report generation
│       ├── suggester.py      # Actionable suggestions
│       ├── alerter.py        # Anomaly detection & alert creation
│       ├── multi_agent.py    # Multi-agent analysis orchestrator
│       ├── trend_analyzer.py # Trend statistics & anomaly detection
│       ├── log_preprocessor.py # Fleet log digest formatting
│       └── agents/           # Agent implementations
│           ├── cluster_agents.py   # K8s, Dynatrace, DB, Kafka agents
│           └── analysis_agents.py  # RCA, Analyst, Summary, Suggest agents
├── frontend/                 # React frontend
│   ├── src/
│   │   ├── App.jsx           # Root component with routing
│   │   ├── main.jsx          # Entry point
│   │   ├── services/api.js   # API service layer
│   │   ├── pages/            # Page components
│   │   │   ├── DashboardPage.jsx
│   │   │   ├── DeviceList.jsx
│   │   │   ├── DeviceDetail.jsx
│   │   │   ├── SessionsPage.jsx
│   │   │   ├── ReportsPage.jsx
│   │   │   └── AlertsPage.jsx
│   │   └── components/       # Reusable components
│   │       ├── AIPanel.jsx
│   │       ├── StatusBadge.jsx
│   │       ├── SeverityBadge.jsx
│   │       └── TelemetryHealthBadge.jsx
│   ├── package.json
│   └── vite.config.js
├── mock-data/                # JSON fixtures
│   ├── devices.json          # 12 device records
│   ├── connectivity.json     # Connectivity states
│   ├── telemetry.json        # Telemetry state time-series (GREEN/ORANGE/RED)
│   ├── trends.json           # Daily connectivity & telemetry trend data
│   └── logs.json             # Log entries with error clusters
├── openspec/                 # OpenSpec artifacts
│   ├── specs/                               # Main feature specs
│   └── changes/                             # Change artifacts (SSH session, session fixes, etc.)
├── SPEC.md                   # Project specification
└── README.md                 # This file
```

## Getting Started

### Prerequisites

- **Python 3.10+** with `pip`
- **Node.js 18+** with `npm`

### 1. Clone the Repository

```bash
git clone https://eos2git.cec.lab.emc.com/DCM/dcm-ai.git
cd isg-hackathon-2026-dell-connectivity-manager
```

### 2. Start the Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8001
```

The API will be available at **http://localhost:8001**. Interactive docs at **http://localhost:8001/docs**.

### 3. Start the Frontend

```bash
cd frontend
npm install
npm run dev 

# If the frontend is not available at http://localhost:5173, try:
npm run dev -- --host 0.0.0.0 --port 3000
```

The UI will be available at **http://localhost:5173**.

> The frontend proxies `/api` requests to the backend automatically via Vite config.

### Quick Verification

```bash
# Check backend health
curl http://localhost:8001/api/health

# List all devices
curl http://localhost:8001/api/devices

# Get dashboard stats
curl http://localhost:8001/api/dashboard/stats

# Run AI analysis on a device
curl -X POST http://localhost:8001/api/ai/analyze \
  -H "Content-Type: application/json" \
  -d '{"deviceId": "BMQW5P1"}'
```

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Health check |
| `GET` | `/api/dashboard/stats` | Fleet stats, health, alerts, sessions |
| `GET` | `/api/devices` | List all devices (filter: `?status=ONLINE`) |
| `GET` | `/api/devices/{id}` | Device detail |
| `GET` | `/api/devices/{id}/connectivity` | Connectivity state |
| `GET` | `/api/devices/{id}/telemetry` | Telemetry metrics |
| `GET` | `/api/devices/{id}/logs` | Device logs (filter: `?level=ERROR`) |
| `POST` | `/api/devices/{id}/sac` | Start SAC session |
| `DELETE` | `/api/devices/{id}/sac` | End SAC session |
| `GET` | `/api/devices/{id}/support` | Get active support session |
| `POST` | `/api/devices/{id}/support` | Start support session (duplicate-safe) |
| `DELETE` | `/api/devices/{id}/support` | End support session |
| `WS` | `/ws/terminal/{session_id}` | WebSocket mock terminal for embedded shell |
| `GET` | `/api/devices/{id}/auto-alerts` | Auto-detect anomalies and create alerts for a device |
| `GET` | `/api/devices/{id}/ai-analysis` | Multi-agent AI analysis (RCA, cluster, summary, suggestions) |
| `GET` | `/api/sessions` | List active sessions |
| `GET` | `/api/alerts` | List alerts |
| `POST` | `/api/alerts` | Create alert |
| `GET` | `/api/reports/trends` | Trend data (query: `?range=daily\|monthly\|yearly`) |
| `POST` | `/api/ai/report-insights` | AI-powered report insights (rule-based or LLM) |

## Team

| Member(s) | Responsibility |
|---|---|
| Yatheesh / Alok | Business Value & Presentation |
| Siva / Surendra | Prototype Envision (Architecture, Infra, Mock Data) |
| Shiva / Himani | AI Use Cases & Agentic Approach |

---

*Hackathon 2026*

