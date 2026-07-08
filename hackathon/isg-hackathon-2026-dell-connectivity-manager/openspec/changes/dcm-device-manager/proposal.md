# Dell Connectivity Manager – Proposal

## Why

The Dell Connectivity Manager ecosystem lacks a unified platform to monitor and manage Dell iDRAC-enabled devices. Teams (SRE, Dev, QA, System Test, Leadership) currently rely on fragmented tools and manual processes to check device connectivity, review telemetry, trigger SAC sessions, and troubleshoot issues via logs. This results in high MTTR, duplicated effort, and limited visibility for leadership.

## What Changes

- **New monitoring dashboard** showing real-time connectivity state and telemetry state for all Dell iDRAC-managed devices identified by service tags.
- **Management actions** enabling SAC on-demand and remote support assist directly from the UI.
- **Mock data infrastructure** with iDRAC-oriented device data (service tags, product PowerEdge / model PowerEdge R750, telemetry state tracking) to enable parallel development across UI, backend, and AI workstreams.

## Capabilities

### New Capabilities

- `device-monitoring`: Real-time connectivity and telemetry state tracking for Dell iDRAC devices with connectivity status (ONLINE/OFFLINE) and latency-based telemetry status (GREEN <15m / ORANGE >45m / RED >60m). OFFLINE devices are always RED.
- `device-management`: SAC on-demand triggering and remote support assist sessions with audit logging.
- `ai-alerting`: Anomaly detection based on telemetry state (RED/ORANGE), contextual alert creation, auto-alert on metric read with strict `(deviceId, title)` deduplication on raw alerts (no duplicates on re-navigation), and dashboard active alerts list showing all active alerts for degraded devices.
- `ai-reporting`: Automated trend reports with telemetry state analysis (GREEN/ORANGE/RED) on the reports page.
- `ai-multi-agent`: Multi-agent analysis pipeline with two tiers — Cluster Agents (Kubernetes, Dynatrace, Database, Kafka) collect domain-specific diagnostics, then Analysis Agents (RCA, Analyst, Summary, Suggest) produce root-cause analysis, cross-domain correlation, executive summaries, and prioritized remediation suggestions. Auto-triggered on degraded devices; on-demand for healthy devices. Replaces the standalone AI Intelligence panel.
- `mock-data`: Device registry (iDRAC service tags, product PowerEdge, model PowerEdge R750), connectivity events (ONLINE/OFFLINE with history), telemetry events (latency + message count per 5-min interval, state derived from latency thresholds), and log entry fixtures for prototype development.

### Modified Capabilities

_None – this is a greenfield project._

## Impact

- `backend/` – FastAPI application with REST endpoints for devices (filterable by product, model, dcmVersion, telemetryStatus), telemetry, connectivity, logs, management actions, and AI analysis.
- `frontend/` – React dashboard with donut charts (connectivity first, telemetry second), collapsible active alerts list below charts, device list with columns ordered connectivity-first (filterable by ONLINE/OFFLINE and GREEN/ORANGE/RED), detail views (connectivity history graph first, then telemetry latency vs message count chart), management panel, and tabbed multi-agent AI analysis panel (Summary, RCA, Analyst, Suggest, Cluster tabs). All alert lists (dashboard and device detail) use collapsible/dropdown layout. Logs section and standalone AI Intelligence panel removed from UI.
- `ai/` – Python-based AI layer for multi-agent analysis (cluster + analysis agents including Suggest Agent), alerting (RED/ORANGE state detection, auto-alert on metric read), and trend reporting.
- `mock-data/` – JSON fixtures with iDRAC service tags, product PowerEdge, model PowerEdge R750, and telemetry_state metrics.

## Non-Goals

- Production-grade authentication/RBAC (prototype uses simple role simulation).
- Real iDRAC integration (all data is mocked).
- Synapse integration (role TBD, deferred).
- Production deployment infrastructure.

## References

- See `SPEC.md` for full functional requirements, architecture diagram, mock data schemas, and task ownership breakdown.
