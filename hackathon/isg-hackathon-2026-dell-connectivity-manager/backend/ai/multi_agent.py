"""
Multi-Agent Orchestrator — runs the two-tier pipeline:
  Tier 1: Cluster Agents (K8s, Dynatrace, DB, Kafka) in parallel
  Tier 2: Analysis Agents (RCA, Analyst, Summary, Suggest) sequentially
"""

from ai.agents.cluster_agents import (
    kubernetes_agent,
    dynatrace_agent,
    database_agent,
    kafka_agent,
)
from ai.agents.analysis_agents import rca_agent, analyst_agent, summary_agent, suggest_agent


def run_analysis(device_id, connectivity_data, telemetry_data, logs_data):
    """Run the full multi-agent analysis pipeline for a device."""

    # Tier 1 — Cluster Agents (data collection)
    cluster_payloads = [
        kubernetes_agent(device_id, connectivity_data, telemetry_data, logs_data),
        dynatrace_agent(device_id, connectivity_data, telemetry_data, logs_data),
        database_agent(device_id, connectivity_data, telemetry_data, logs_data),
        kafka_agent(device_id, connectivity_data, telemetry_data, logs_data),
    ]

    # Tier 2 — Analysis Agents (intelligence)
    rca_result = rca_agent(device_id, cluster_payloads, logs_data)
    analyst_result = analyst_agent(device_id, cluster_payloads)
    summary_result = summary_agent(device_id, rca_result, analyst_result, cluster_payloads)
    suggest_result = suggest_agent(device_id, rca_result, analyst_result, cluster_payloads)

    return {
        "deviceId": device_id,
        "clusterAgents": cluster_payloads,
        "rca": rca_result,
        "analyst": analyst_result,
        "summary": summary_result,
        "suggest": suggest_result,
    }
