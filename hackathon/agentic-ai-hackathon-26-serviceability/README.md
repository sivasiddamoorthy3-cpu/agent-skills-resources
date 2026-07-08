# CrewAI Observability Project — Logs & Metrics via Kubernetes/Dynatrace MCP

> **Purpose:** A CrewAI project that orchestrates **two specialized agents**—a **Log Analysis Agent** and a **Metric Analysis Agent**—to perform **10‑minute pod log analysis** (via a **Kubernetes MCP Server**) and **30‑minute CPU/memory metrics analysis** (via a **Dynatrace MCP Server**).

---

## Table of Contents

1. [Overview](#overview)  
2. [Architecture](#architecture)  
3. [Agents](#agents)  
   - [Log Analysis Agent](#log-analysis-agent)  
   - [Metric Analysis Agent](#metric-analysis-agent)  
4. [Tasks](#tasks)  
   - [`log_analysis_task_k8s_mcp`](#log_analysis_task_k8s_mcp)  
   - [`metric_analysis_task_dynatrace_mcp`](#metric_analysis_task_dynatrace_mcp)  
5. [Outputs](#outputs)  
6. [Installation & Setup](#installation--setup)  
   - [Prerequisites](#prerequisites)  
   - [Kubernetes MCP Server](#kubernetes-mcp-server)  
   - [Dynatrace MCP Server](#dynatrace-mcp-server)  
   - [CrewAI Agent Wiring](#crewai-agent-wiring)  
7. [Usage](#usage)  
8. [Operational Notes & Best Practices](#operational-notes--best-practices)  
9. [References](#references)  
10. [License](#license)

---

## Overview

This repository provides:

- A **CrewAI orchestration** with two agents:
  - **Log Analysis Agent** — fetches pod logs from Kubernetes via MCP tools and produces normalized CSVs and a Markdown report for the **last 10 minutes**.
  - **Metric Analysis Agent** — runs DQL queries against **Dynatrace Grail** via the Dynatrace MCP `execute_dql` tool to compute **min/avg/p95/max** for pod CPU cores and memory working set over the **last 30 minutes** and outputs a Markdown report + CSVs.

---

## Architecture

- **CrewAI core**: coordinates agent reasoning and tool calls.  
- **Kubernetes MCP Server**: exposes **log tools** to agents (native Go or kubectl-backed).  
- **Dynatrace MCP Server**: exposes **`execute_dql`** to run **DQL `timeseries`** queries and fetch time-series metrics from Grail.  
- **Outputs**: Both agents persist structured CSVs and a Markdown report per run.

---


## Agents

### Log Analysis Agent

**Goal:** Retrieve and analyze **pod logs (last 10 minutes)**.  
**Tooling:** Uses Kubernetes MCP server tool(s): `pods_log`.  
**Outputs:** Markdown report + CSVs.

### Metric Analysis Agent

**Goal:** Analyze **CPU cores** and **memory working set** for a pod **over the last 30 minutes**.  
**Tooling:** Uses Dynatrace MCP `execute_dql` to run DQL queries.  
**Outputs:** Markdown report + CSVs.

---

## Tasks

### `log_analysis_task_k8s_mcp`
- Fetch logs for last 10 minutes.
- Normalize, classify severity, aggregate timeline.
- Generate Markdown + CSVs.

### `metric_analysis_task_dynatrace_mcp`
- Query CPU & memory metrics for last 30 minutes.
- Compute min/avg/max.
- Generate Markdown + CSVs.

---

## Outputs

**Log Analysis:**
- Markdown: `pod_logs_<NAMESPACE>_<POD>_<YYYYMMDD-HHMM>.md`
- CSVs: `logs_raw.csv`, `summary.csv`, `top_messages.csv`, `timeline.csv`

**Metric Analysis:**
- Markdown: `pod_metrics_<NAMESPACE>_<POD>_<YYYYMMDD-HHMM>.md`
- CSVs: `cpu_timeseries.csv`, `mem_timeseries.csv`, `summary.csv`

---

## Installation & Setup

### Prerequisites
- Python 3.11+
- Kubernetes access (kubeconfig)
- Dynatrace tenant (apps URL) + OAuth credentials
- MCP servers for Kubernetes & Dynatrace

### Setup
#### Clone repository
```bash
git clone https://eos2git.cec.lab.emc.com/relanh/ai_product_serviceability.git
cd ai_product_serviceability
```
#### Create virtual environment
```bash
python3 -m venv .venv
source .venv/bin/activate  # On Windows: venv\\Scripts\\activate
```
#### Install dependencies
```bash
pip install crewai
```
 
#### Kubernetes MCP Server
- Options: Native Go server, Docker MCP Catalog, Glama server, Azure mcp-kubernetes.
- To run the K8s mcp server locally need to run the below commands
```bash
export KUBECONFIG=~/.kube/config/<k8s_cluster_config>.yaml
npx -y kubernetes-mcp-server@latest --port 8081
```
 
#### Dynatrace MCP Server
To run the dynatrace mcp server locally first you need to have access to dynatrace server.
If you don't have access, please submit ticket.
https://dell.service-now.com/esc?id=sc_cat_item&sys_id=96660f3d8746b050c3c6cbf6cebb35c9
 
Run via stdio:
```bash
export DT_ENVIRONMENT=https://puj58475.apps.dynatrace.com/
npx -y @dynatrace-oss/dynatrace-mcp-server@latest --server -p 8084
```
 
#### Confluence MCP Server
You need the confluence mcp docker image in your locally.
Pull the docker image from this path harbor.dell.com/dcm/mcp-confluence:latest
```bash
docker pull harbor.dell.com/dcm/mcp-confluence:latest
```
 
Start the bridge (choose any port)
```bash
export CONFLUENCE_URL=https://confluence.cec.lab.emc.com/
export CONFLUENCE_PERSONAL_TOKEN=<enter your confluence personal token>
uvx mcp-http-bridge --command "docker run --rm -i --init \
  -e CONFLUENCE_URL=$CONFLUENCE_URL \
  -e CONFLUENCE_PERSONAL_TOKEN=$CONFLUENCE_PERSONAL_TOKEN \
  -e CONFLUENCE_SSL_VERIFY=false \
  harbor.dell.com/dcm/mcp-confluence" \
  --port 8000
```
 
### Start Crew AI
```bash
crewai run
```

### CrewAI Agent Wiring
Attach MCP servers to agents using `MCPServerStdio`.

---

## Usage
- Configure MCP servers.
- Set inputs (namespace, pod, etc.).
- Run tasks.
- Inspect Markdown reports and CSVs.

---

## Operational Notes & Best Practices
- Prefer server-side `--since` for logs.
- Compute p95 client-side for metrics.
- Confirm Grail metric keys.

---

## References
- CrewAI MCP integration docs.
- Dynatrace MCP Server & DQL docs.
- Kubernetes MCP servers (Docker, Glama, Azure).
