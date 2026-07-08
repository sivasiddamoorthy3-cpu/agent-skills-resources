"""
Cluster Agents — Tier 1 data collectors.
Each agent simulates domain-specific diagnostics and produces a standardized payload:
  { agent, status, findings[], metrics{}, timestamp }
"""

import random
from datetime import datetime, timezone

SEED = 42


def _base_payload(agent_name, status, findings, metrics):
    return {
        "agent": agent_name,
        "status": status,
        "findings": findings,
        "metrics": metrics,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def kubernetes_agent(device_id, connectivity_data, telemetry_data, logs_data):
    rng = random.Random(hash(device_id) + SEED)
    is_offline = connectivity_data and connectivity_data.get("status") == "OFFLINE"
    tel_status = telemetry_data.get("telemetryStatus", "GREEN") if telemetry_data else "RED"

    findings = []
    pod_restarts = rng.randint(0, 3)
    cpu_pct = rng.randint(20, 60)
    mem_pct = rng.randint(30, 70)

    if is_offline:
        pod_restarts = rng.randint(5, 15)
        cpu_pct = rng.randint(80, 98)
        mem_pct = rng.randint(85, 97)
        findings.append(f"Pod dcm-agent-{device_id.lower()} has {pod_restarts} restarts in the last hour — CrashLoopBackOff detected.")
        findings.append(f"Node resource pressure: CPU {cpu_pct}%, Memory {mem_pct}%.")
        findings.append("Liveness probe failing — container not responding to health checks.")
    elif tel_status in ("RED", "ORANGE"):
        pod_restarts = rng.randint(2, 5)
        cpu_pct = rng.randint(65, 85)
        findings.append(f"Pod dcm-agent-{device_id.lower()} has {pod_restarts} restarts — intermittent OOMKilled events.")
        findings.append(f"Elevated CPU usage: {cpu_pct}%. Telemetry collector thread may be throttled.")
    else:
        findings.append(f"Pod dcm-agent-{device_id.lower()} running stable. No restarts.")
        findings.append("All liveness and readiness probes passing.")

    status = "critical" if is_offline else ("warning" if tel_status in ("RED", "ORANGE") else "healthy")

    return _base_payload("Kubernetes Agent", status, findings, {
        "podRestarts": pod_restarts,
        "cpuUsagePct": cpu_pct,
        "memoryUsagePct": mem_pct,
        "nodeCondition": "NotReady" if is_offline else "Ready",
        "podStatus": "CrashLoopBackOff" if is_offline else ("Running" if tel_status == "GREEN" else "OOMKilled"),
    })


def dynatrace_agent(device_id, connectivity_data, telemetry_data, logs_data):
    rng = random.Random(hash(device_id) + SEED + 1)
    is_offline = connectivity_data and connectivity_data.get("status") == "OFFLINE"
    tel_status = telemetry_data.get("telemetryStatus", "GREEN") if telemetry_data else "RED"

    findings = []
    resp_time = rng.randint(50, 200)
    error_rate = round(rng.uniform(0, 2), 1)

    if is_offline:
        resp_time = rng.randint(5000, 15000)
        error_rate = round(rng.uniform(45, 80), 1)
        findings.append(f"Service dcm-telemetry-ingest response time spiked to {resp_time}ms (baseline: 150ms).")
        findings.append(f"Error rate at {error_rate}% — connection refused errors dominating.")
        findings.append("Process group dcm-agent marked as unavailable by Dynatrace.")
    elif tel_status in ("RED", "ORANGE"):
        resp_time = rng.randint(800, 3000)
        error_rate = round(rng.uniform(8, 25), 1)
        findings.append(f"Service response time elevated: {resp_time}ms (baseline: 150ms).")
        findings.append(f"Error rate: {error_rate}% — intermittent timeout errors.")
    else:
        findings.append(f"Service dcm-telemetry-ingest healthy. Response time: {resp_time}ms.")
        findings.append(f"Error rate nominal: {error_rate}%.")

    status = "critical" if is_offline else ("warning" if tel_status in ("RED", "ORANGE") else "healthy")

    return _base_payload("Dynatrace Agent", status, findings, {
        "responseTimeMs": resp_time,
        "errorRatePct": error_rate,
        "processHealth": "Unavailable" if is_offline else "Healthy",
        "activeRequests": rng.randint(0, 50) if not is_offline else 0,
    })


def database_agent(device_id, connectivity_data, telemetry_data, logs_data):
    rng = random.Random(hash(device_id) + SEED + 2)
    is_offline = connectivity_data and connectivity_data.get("status") == "OFFLINE"
    tel_status = telemetry_data.get("telemetryStatus", "GREEN") if telemetry_data else "RED"

    findings = []
    pool_active = rng.randint(5, 20)
    pool_max = 50
    query_latency = rng.randint(5, 30)
    repl_lag = round(rng.uniform(0, 1), 2)

    if is_offline:
        pool_active = rng.randint(45, 50)
        query_latency = rng.randint(2000, 8000)
        repl_lag = round(rng.uniform(15, 60), 1)
        findings.append(f"Connection pool exhaustion: {pool_active}/{pool_max} active connections.")
        findings.append(f"Query latency critical: {query_latency}ms (baseline: 15ms).")
        findings.append(f"Replication lag: {repl_lag}s — secondary node falling behind.")
        findings.append("Lock contention detected on device_telemetry table.")
    elif tel_status in ("RED", "ORANGE"):
        pool_active = rng.randint(25, 40)
        query_latency = rng.randint(100, 500)
        repl_lag = round(rng.uniform(3, 10), 1)
        findings.append(f"Elevated connection pool usage: {pool_active}/{pool_max}.")
        findings.append(f"Query latency above baseline: {query_latency}ms.")
        findings.append(f"Replication lag: {repl_lag}s — monitoring.")
    else:
        findings.append(f"Database healthy. Pool: {pool_active}/{pool_max}, latency: {query_latency}ms.")
        findings.append(f"Replication lag: {repl_lag}s — within normal range.")

    status = "critical" if is_offline else ("warning" if tel_status in ("RED", "ORANGE") else "healthy")

    return _base_payload("Database Agent", status, findings, {
        "connectionPoolActive": pool_active,
        "connectionPoolMax": pool_max,
        "queryLatencyMs": query_latency,
        "replicationLagSec": repl_lag,
    })


def kafka_agent(device_id, connectivity_data, telemetry_data, logs_data):
    rng = random.Random(hash(device_id) + SEED + 3)
    is_offline = connectivity_data and connectivity_data.get("status") == "OFFLINE"
    tel_status = telemetry_data.get("telemetryStatus", "GREEN") if telemetry_data else "RED"

    findings = []
    consumer_lag = rng.randint(0, 100)
    throughput = rng.randint(500, 2000)

    if is_offline:
        consumer_lag = rng.randint(50000, 200000)
        throughput = 0
        findings.append(f"Consumer group dcm-telemetry lag: {consumer_lag:,} messages — consumer stopped.")
        findings.append(f"Partition dcm-events-{rng.randint(0,5)} marked as under-replicated.")
        findings.append("Broker connection lost — no messages being produced or consumed.")
    elif tel_status in ("RED", "ORANGE"):
        consumer_lag = rng.randint(5000, 30000)
        throughput = rng.randint(100, 400)
        findings.append(f"Consumer lag elevated: {consumer_lag:,} messages. Processing backlog growing.")
        findings.append(f"Throughput degraded: {throughput} msg/s (baseline: 1500 msg/s).")
    else:
        findings.append(f"Consumer group dcm-telemetry healthy. Lag: {consumer_lag} messages.")
        findings.append(f"Throughput nominal: {throughput} msg/s.")

    status = "critical" if is_offline else ("warning" if tel_status in ("RED", "ORANGE") else "healthy")

    return _base_payload("Kafka Agent", status, findings, {
        "consumerLag": consumer_lag,
        "throughputMsgPerSec": throughput,
        "partitionHealth": "under-replicated" if is_offline else "healthy",
        "brokerStatus": "disconnected" if is_offline else "connected",
    })
