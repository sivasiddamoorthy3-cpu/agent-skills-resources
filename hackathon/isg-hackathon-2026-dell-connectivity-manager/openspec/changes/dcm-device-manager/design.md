# Dell Connectivity Manager – Design

## Context

This is a greenfield hackathon prototype for the Dell Connectivity Manager. The goal is to demonstrate a working end-to-end system that monitors Dell iDRAC-enabled devices (identified by service tags), enables management actions, and showcases AI-powered intelligence—all using mock data.

## Goals

- Deliver a functional prototype with a modern UI dashboard, REST API backend, and AI agent layer.
- Use mock data throughout to enable parallel development and reliable demos.
- Showcase agentic AI capabilities (log analysis, summarization, reporting, suggestions, alerts).
- Keep the architecture clean and extensible so real integrations can replace mocks later.

## Non-Goals

- Production-grade security, authentication, or RBAC.
- Real iDRAC integration or live device data.
- Synapse integration (deferred, role TBD).
- High-availability or scalability concerns.
- CI/CD pipeline or deployment automation.

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                     Frontend (React 18)                       │
│  Dashboard (auto-refresh) │ Device List │ Device Detail       │
│  Telemetry State Timeline │ AI Panel │ Alerts View           │
│  SAC/Remote Support │ Fleet Health │ Session Monitor          │
│  Styling: TailwindCSS │ Icons: Lucide React                  │
└──────────────────────────┬───────────────────────────────────┘
                           │ HTTP (REST) via Vite proxy
┌──────────────────────────▼───────────────────────────────────┐
│                   Backend (FastAPI + Uvicorn)                  │
│                                                               │
│  /api/dashboard/stats    – Fleet health, status, sessions     │
│  /api/devices            – Device registry CRUD               │
│  /api/devices/{id}/connectivity – Connectivity state          │
│  /api/devices/{id}/telemetry    – Telemetry metrics           │
│  /api/devices/{id}/logs         – Log entries                 │
│  /api/devices/{id}/sac          – SAC session management      │
│  /api/devices/{id}/support      – Remote support sessions     │
│  /api/sessions           – Active session listing             │
│  /api/ai/*               – AI intelligence endpoints          │
│  /api/alerts             – Alert listing and management       │
│                                                               │
│  Data Layer: JSON fixtures loaded in-memory (SQLite-ready)    │
│  Models: Pydantic v2 for validation and serialization         │
└──────────────────────────┬───────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────┐
│                  AI Agent Layer (Python)                       │
│                                                               │
│  ┌─────────────┐  ┌─────────────┐  ┌──────────────────┐      │
│  │  Analyzer    │  │ Summarizer  │  │ Report Generator │      │
│  │ (Root Cause) │  │ (NL Summary)│  │ (Health Reports) │      │
│  └──────┬──────┘  └──────┬──────┘  └────────┬─────────┘      │
│         │                │                   │                │
│  ┌──────▼──────┐  ┌──────▼──────┐                             │
│  │  Suggester  │  │   Alerter   │                             │
│  │ (Actions)   │  │ (Anomalies) │                             │
│  └─────────────┘  └─────────────┘                             │
│                                                               │
│  Current: Rule-based pattern matching + heuristics            │
│  Future:  LLM-powered via pluggable provider interface        │
└──────────────────────────────────────────────────────────────┘
```

## AI Architecture – Deep Dive

### Current Implementation (Rule-Based)

The prototype uses a **rule-based AI engine** that operates without external dependencies. Each module implements deterministic pattern matching and heuristic scoring:

| Module | Input | Technique | Output |
|---|---|---|---|
| **Analyzer** (`analyzer.py`) | Device logs | Keyword pattern matching, error clustering, frequency analysis | Root cause, severity, confidence score, error list |
| **Summarizer** (`summarizer.py`) | Device logs | Log level counting, key event extraction, time-range detection | Natural-language summary, key events, stats |
| **Reporter** (`reporter.py`) | Device + logs + telemetry + connectivity | Multi-source aggregation, threshold-based health scoring | Formatted health report with recommendations |
| **Suggester** (`suggester.py`) | Logs + telemetry + connectivity | Pattern-to-action mapping, confidence scoring, impact estimation | Ranked actionable suggestions |
| **Alerter** (`alerter.py`) | Logs + telemetry + connectivity | Anomaly detection via telemetry state (RED = no data, ORANGE = intermittent), connectivity OFFLINE detection, error spike detection | Contextual alerts with severity and recommended actions |

### AI Processing Pipeline

```
Device Data (logs, telemetry, connectivity)
    │
    ▼
┌─────────────────────────────┐
│  1. Data Collection         │  Gather logs, metrics, connectivity for target device
│  2. Pattern Analysis        │  Scan for error keywords, threshold breaches, anomalies
│  3. Correlation             │  Cross-reference log errors with telemetry spikes
│  4. Scoring                 │  Assign severity (critical/high/warning/info) + confidence
│  5. Action Generation       │  Produce root cause, suggestions, alerts, or reports
└─────────────────────────────┘
    │
    ▼
API Response (structured JSON)
```

### LLM Integration Path (Future)

The AI modules are designed with **pluggable interfaces** so each can be swapped to an LLM-powered implementation:

| Aspect | Current (Prototype) | Future (Production) |
|---|---|---|
| **Model** | Rule-based heuristics | Azure OpenAI GPT-4o / GPT-4o-mini |
| **Framework** | Pure Python | LangChain or Semantic Kernel |
| **Orchestration** | Direct function calls | Agentic workflow (ReAct / tool-calling) |
| **Embeddings** | N/A | Azure OpenAI `text-embedding-3-small` for log similarity |
| **Vector Store** | N/A | FAISS or Azure AI Search for log retrieval (RAG) |
| **Guardrails** | Deterministic rules | Prompt engineering + output validation + human-in-the-loop |

### Agentic Architecture (Future Vision)

```
┌─────────────────────────────────────────────────────┐
│                   AI Agent (Orchestrator)             │
│                                                      │
│  LLM: Azure OpenAI GPT-4o                           │
│  Framework: LangChain / Semantic Kernel / AutoGen    │
│                                                      │
│  ┌──────────┐  ┌──────────┐  ┌──────────────────┐   │
│  │ Observe   │  │ Reason   │  │ Act              │   │
│  │ (ingest   │→ │ (chain-  │→ │ (trigger diag,   │   │
│  │  streams) │  │  of-     │  │  create alerts,  │   │
│  │           │  │  thought) │  │  suggest SAC)    │   │
│  └──────────┘  └──────────┘  └──────────────────┘   │
│                                                      │
│  Tools:                                              │
│  • get_device_logs(device_id)                        │
│  • get_telemetry(device_id)                          │
│  • create_alert(severity, title, description)        │
│  • start_sac_session(device_id)                      │
│  • generate_report(device_id)                        │
│                                                      │
│  Memory: Conversation history + device context       │
│  Guardrails: Action approval, scope limits, logging  │
└─────────────────────────────────────────────────────┘
```

### Candidate LLM Models

| Model | Provider | Use Case | Notes |
|---|---|---|---|
| **GPT-4o** | Azure OpenAI | Complex reasoning, report generation, root cause analysis | Best quality, higher cost |
| **GPT-4o-mini** | Azure OpenAI | Summarization, suggestions, alert descriptions | Cost-effective for high-volume |
| **text-embedding-3-small** | Azure OpenAI | Log similarity search, RAG retrieval | For vector-based log search |
| **Llama 3.1 70B** | Open-source (self-hosted) | On-prem alternative if Azure is unavailable | Requires GPU infrastructure |
| **Mistral 7B** | Open-source (self-hosted) | Lightweight on-prem option for summarization | Lower resource requirements |

### Candidate AI Frameworks

| Framework | Purpose | Why Consider |
|---|---|---|
| **LangChain** | Agent orchestration, tool calling, chains | Mature ecosystem, broad LLM support, built-in tools |
| **Semantic Kernel** | Microsoft-native AI orchestration | Deep Azure integration, C#/Python SDK, enterprise-ready |
| **AutoGen** | Multi-agent conversations | Good for complex multi-step reasoning workflows |
| **LlamaIndex** | Data indexing + RAG pipelines | Best for log/document retrieval and search |
| **Haystack** | End-to-end NLP pipelines | Strong for document processing and QA |

## Decisions

### Decision 1: Python + FastAPI for Backend

**Rationale:** FastAPI provides automatic OpenAPI docs, async support, and fast prototyping. Python aligns with the AI layer (same language for backend + AI = simpler integration).

### Decision 2: React + TailwindCSS for Frontend

**Rationale:** React is the most widely known frontend framework on the team. TailwindCSS enables rapid UI development with a modern look. Recharts for telemetry charts. Lucide React for consistent iconography.

### Decision 3: JSON Mock Data (SQLite-Ready)

**Rationale:** JSON fixtures in `mock-data/` are loaded in-memory on startup. This makes data easy to edit, version, and extend. The data access layer (`database.py`) uses function interfaces that can be swapped to SQLite or any real DB.

### Decision 4: Rule-Based AI with LLM-Ready Interfaces

**Rationale:** To avoid dependency on API keys or external services during demo, the AI layer uses rule-based pattern matching as the baseline. Each AI module exposes a clean function interface (`analyze_logs()`, `summarize_logs()`, etc.) that accepts device data and returns structured JSON. This interface is **LLM-ready**: swap the function body to call Azure OpenAI / LangChain without changing the API contract.

### Decision 5: Agentic-Ready Design

**Rationale:** The AI modules are structured as independent **tools** that an LLM agent can invoke. The function signatures match the tool-calling pattern used by LangChain/Semantic Kernel agents. This means the prototype can evolve into a full agentic system by adding an orchestrator layer on top.

## API Contract Summary

| Endpoint | Method | Description |
|---|---|---|
| `/api/health` | GET | Health check |
| `/api/dashboard/stats` | GET | Fleet health, status breakdown, alerts, sessions |
| `/api/devices` | GET | List all devices with status |
| `/api/devices/{id}` | GET | Device detail |
| `/api/devices/{id}/connectivity` | GET | Connectivity state |
| `/api/devices/{id}/telemetry` | GET | Telemetry metrics |
| `/api/devices/{id}/logs` | GET | Log entries (filterable by level) |
| `/api/devices/{id}/sac` | POST/DELETE | Start/End SAC session |
| `/api/devices/{id}/support` | POST/DELETE | Start/End remote support |
| `/api/sessions` | GET | List active SAC and support sessions |
| `/api/ai/analyze` | POST | AI log analysis (root cause, severity) |
| `/api/ai/summarize` | POST | AI log summarization (NL summary) |
| `/api/ai/report` | POST | AI health report generation |
| `/api/ai/suggest` | POST | AI actionable suggestions |
| `/api/ai/detect-anomalies` | POST | AI anomaly detection and alert creation |
| `/api/alerts` | GET/POST | List alerts / Create alert |

## File Structure

```
isg-hackathon-2026/
├── SPEC.md                   # Project specification
├── README.md                 # Setup guide, API reference, project overview
├── backend/
│   ├── requirements.txt      # fastapi, uvicorn, pydantic
│   ├── main.py               # FastAPI app + dashboard/session endpoints
│   ├── models.py             # Pydantic v2 models
│   ├── database.py           # Data access layer + fleet health + sessions
│   ├── routers/
│   │   ├── devices.py        # Device, connectivity, telemetry, logs, SAC, support
│   │   ├── ai.py             # AI analysis endpoints
│   │   └── alerts.py         # Alert CRUD
│   └── ai/
│       ├── analyzer.py       # Log analysis: pattern matching, root cause detection
│       ├── summarizer.py     # Log summarization: level stats, key events, NL summary
│       ├── reporter.py       # Report generation: multi-source health reports
│       ├── suggester.py      # Suggestion engine: pattern-to-action, confidence scoring
│       └── alerter.py        # Anomaly detection: threshold breach, error spike alerts
├── frontend/
│   ├── package.json          # react, react-router-dom, recharts, lucide-react, tailwindcss
│   ├── vite.config.js        # Vite config with API proxy to backend
│   ├── tailwind.config.js
│   ├── src/
│   │   ├── App.jsx           # Root component with routing and navigation
│   │   ├── main.jsx          # Entry point
│   │   ├── index.css         # TailwindCSS imports
│   │   ├── services/
│   │   │   └── api.js        # API service layer (19 endpoints)
│   │   ├── pages/
│   │   │   ├── DashboardPage.jsx   # Fleet overview, health bars, auto-refresh
│   │   │   ├── DeviceList.jsx      # Searchable/filterable device table
│   │   │   ├── DeviceDetail.jsx    # Telemetry State timeline, connectivity history, SAC/support, AI panel
│   │   │   └── AlertsPage.jsx      # Alert list, scan-all-devices
│   │   └── components/
│   │       ├── AIPanel.jsx         # 5-tab AI interface (analyze/summarize/suggest/report/anomalies)
│   │       ├── StatusBadge.jsx     # ONLINE/OFFLINE badges
│   │       └── SeverityBadge.jsx   # Alert severity badges
│   └── public/
├── mock-data/
│   ├── devices.json          # 12 device records across 4 locations
│   ├── connectivity.json     # Connectivity states per device
│   ├── telemetry.json        # Telemetry state: latency (min) vs message count per 5-min interval
│   └── logs.json             # Log entries with error clusters for AI analysis
└── openspec/
    └── changes/dcm-device-manager/
        ├── proposal.md
        ├── design.md          # This file
        ├── tasks.md
        └── specs/             # 4 spec files
```
