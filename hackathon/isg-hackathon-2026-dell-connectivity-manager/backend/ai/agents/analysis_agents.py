"""
Analysis Agents — Tier 2 intelligence consumers.
Each agent consumes cluster agent payloads and produces insights.
"""

from datetime import datetime, timezone


def rca_agent(device_id, cluster_payloads, logs_data):
    """Root-Cause Analysis Agent — determines probable root cause with evidence chain."""
    logs = logs_data.get("logs", []) if logs_data else []
    error_messages = [l["message"].lower() for l in logs if l["level"] == "ERROR"]

    statuses = {p["agent"]: p["status"] for p in cluster_payloads}
    critical_agents = [name for name, s in statuses.items() if s == "critical"]
    warning_agents = [name for name, s in statuses.items() if s == "warning"]

    evidence_chain = []
    root_cause = None
    confidence = 0.0

    k8s = _get_agent(cluster_payloads, "Kubernetes Agent")
    dynatrace = _get_agent(cluster_payloads, "Dynatrace Agent")
    db = _get_agent(cluster_payloads, "Database Agent")
    kafka = _get_agent(cluster_payloads, "Kafka Agent")

    if len(critical_agents) >= 3:
        root_cause = "Cascading infrastructure failure — multiple systems are down simultaneously, indicating a broad infrastructure outage (network partition, data center issue, or orchestration failure)."
        confidence = 0.92
        evidence_chain.append(f"{len(critical_agents)} out of 4 cluster agents report critical status.")
        if k8s and k8s["metrics"].get("podStatus") == "CrashLoopBackOff":
            evidence_chain.append(f"Kubernetes: Pod in CrashLoopBackOff with {k8s['metrics']['podRestarts']} restarts.")
        if kafka and kafka["metrics"].get("brokerStatus") == "disconnected":
            evidence_chain.append(f"Kafka: Broker disconnected, consumer lag at {kafka['metrics']['consumerLag']:,} messages.")
        if db and db["metrics"].get("queryLatencyMs", 0) > 1000:
            evidence_chain.append(f"Database: Query latency at {db['metrics']['queryLatencyMs']}ms with connection pool exhaustion.")
        if dynatrace and dynatrace["metrics"].get("processHealth") == "Unavailable":
            evidence_chain.append(f"Dynatrace: Process group unavailable, error rate at {dynatrace['metrics']['errorRatePct']}%.")

    elif k8s and k8s["status"] == "critical":
        root_cause = f"Kubernetes pod failure — the DCM agent pod for {device_id} is in CrashLoopBackOff, preventing telemetry collection and heartbeat transmission."
        confidence = 0.88
        evidence_chain.append(f"Pod restarts: {k8s['metrics']['podRestarts']}.")
        evidence_chain.append(f"Node condition: {k8s['metrics']['nodeCondition']}.")
        if any("oom" in m or "memory" in m for m in error_messages):
            evidence_chain.append("Corroborated by OOM-related errors in device logs.")
            confidence = 0.93

    elif db and db["status"] == "critical":
        root_cause = "Database bottleneck — connection pool exhaustion and high query latency are blocking telemetry writes, causing upstream data loss."
        confidence = 0.85
        evidence_chain.append(f"Connection pool: {db['metrics']['connectionPoolActive']}/{db['metrics']['connectionPoolMax']}.")
        evidence_chain.append(f"Query latency: {db['metrics']['queryLatencyMs']}ms.")
        if db["metrics"].get("replicationLagSec", 0) > 10:
            evidence_chain.append(f"Replication lag: {db['metrics']['replicationLagSec']}s.")

    elif kafka and kafka["status"] == "critical":
        root_cause = "Kafka message pipeline failure — broker disconnection has stopped all message flow, causing telemetry data loss and stale device states."
        confidence = 0.86
        evidence_chain.append(f"Consumer lag: {kafka['metrics']['consumerLag']:,} messages.")
        evidence_chain.append(f"Broker status: {kafka['metrics']['brokerStatus']}.")

    elif warning_agents:
        root_cause = f"Performance degradation across {len(warning_agents)} system(s): {', '.join(warning_agents)}. No single point of failure identified, but combined pressure is impacting telemetry delivery."
        confidence = 0.72
        for agent_name in warning_agents:
            agent = _get_agent(cluster_payloads, agent_name)
            if agent:
                evidence_chain.append(f"{agent_name}: {agent['findings'][0]}")

    else:
        root_cause = "No infrastructure issues detected. Device health issue may be localized to the agent software or network path."
        confidence = 0.60
        evidence_chain.append("All cluster agents report healthy status.")
        if error_messages:
            evidence_chain.append(f"However, {len(error_messages)} error(s) found in device logs — may indicate application-level issue.")

    return {
        "agent": "RCA Agent",
        "rootCause": root_cause,
        "confidence": round(confidence, 2),
        "evidenceChain": evidence_chain,
        "criticalSystems": critical_agents,
        "warningSystems": warning_agents,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def analyst_agent(device_id, cluster_payloads):
    """Analyst Agent — cross-domain correlation and impact assessment."""
    insights = []
    impact_areas = []

    k8s = _get_agent(cluster_payloads, "Kubernetes Agent")
    dynatrace = _get_agent(cluster_payloads, "Dynatrace Agent")
    db = _get_agent(cluster_payloads, "Database Agent")
    kafka = _get_agent(cluster_payloads, "Kafka Agent")

    if k8s and dynatrace:
        if k8s["status"] in ("critical", "warning") and dynatrace["status"] in ("critical", "warning"):
            insights.append({
                "correlation": "Kubernetes ↔ Dynatrace",
                "detail": f"Pod instability ({k8s['metrics']['podRestarts']} restarts) correlates with service degradation (response time: {dynatrace['metrics']['responseTimeMs']}ms, error rate: {dynatrace['metrics']['errorRatePct']}%). The pod crashes are likely causing the service errors observed by Dynatrace.",
                "severity": "critical" if k8s["status"] == "critical" else "warning",
            })
            impact_areas.append("Service availability")

    if db and kafka:
        if db["status"] in ("critical", "warning") and kafka["status"] in ("critical", "warning"):
            insights.append({
                "correlation": "Database ↔ Kafka",
                "detail": f"Database latency ({db['metrics']['queryLatencyMs']}ms) combined with Kafka consumer lag ({kafka['metrics']['consumerLag']:,} messages) suggests the data pipeline is backed up. Slow writes are causing message accumulation.",
                "severity": "critical" if db["status"] == "critical" else "warning",
            })
            impact_areas.append("Data pipeline")

    if k8s and kafka:
        if k8s["status"] in ("critical", "warning") and kafka["status"] in ("critical", "warning"):
            insights.append({
                "correlation": "Kubernetes ↔ Kafka",
                "detail": f"Pod instability is preventing the Kafka consumer from processing messages, resulting in a growing backlog of {kafka['metrics']['consumerLag']:,} messages.",
                "severity": "critical" if k8s["status"] == "critical" else "warning",
            })
            impact_areas.append("Message processing")

    if dynatrace and db:
        if dynatrace["status"] in ("critical", "warning") and db["status"] in ("critical", "warning"):
            insights.append({
                "correlation": "Dynatrace ↔ Database",
                "detail": f"High service error rate ({dynatrace['metrics']['errorRatePct']}%) aligns with database connection pool pressure ({db['metrics']['connectionPoolActive']}/{db['metrics']['connectionPoolMax']}). Database is likely the bottleneck.",
                "severity": "warning",
            })
            impact_areas.append("Backend performance")

    healthy_agents = [p["agent"] for p in cluster_payloads if p["status"] == "healthy"]
    if healthy_agents and not insights:
        insights.append({
            "correlation": "No cross-domain issues",
            "detail": f"All monitored systems ({', '.join(healthy_agents)}) are operating within normal parameters. No correlations detected.",
            "severity": "healthy",
        })

    if not insights:
        degraded = [p["agent"] for p in cluster_payloads if p["status"] != "healthy"]
        if degraded:
            insights.append({
                "correlation": "Isolated degradation",
                "detail": f"Degradation detected in {', '.join(degraded)} but no cross-domain correlation identified. Issues may be independent.",
                "severity": "warning",
            })

    return {
        "agent": "Analyst Agent",
        "insights": insights,
        "impactAreas": impact_areas,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def summary_agent(device_id, rca_result, analyst_result, cluster_payloads):
    """Summary Agent — executive summary with severity, timeline, and recommended actions."""
    statuses = {p["agent"]: p["status"] for p in cluster_payloads}
    critical_count = sum(1 for s in statuses.values() if s == "critical")
    warning_count = sum(1 for s in statuses.values() if s == "warning")
    healthy_count = sum(1 for s in statuses.values() if s == "healthy")

    if critical_count >= 3:
        overall_severity = "critical"
    elif critical_count >= 1:
        overall_severity = "high"
    elif warning_count >= 2:
        overall_severity = "warning"
    elif warning_count >= 1:
        overall_severity = "low"
    else:
        overall_severity = "healthy"

    summary_parts = [f"Multi-agent analysis for device {device_id}:"]
    summary_parts.append(f"Overall severity: {overall_severity.upper()}.")
    summary_parts.append(f"Systems assessed: {critical_count} critical, {warning_count} warning, {healthy_count} healthy out of {len(cluster_payloads)} agents.")

    if rca_result.get("rootCause"):
        summary_parts.append(f"Root cause (confidence {int(rca_result['confidence'] * 100)}%): {rca_result['rootCause']}")

    if analyst_result.get("impactAreas"):
        summary_parts.append(f"Impact areas: {', '.join(analyst_result['impactAreas'])}.")

    actions = []
    if critical_count > 0:
        if any(p["agent"] == "Kubernetes Agent" and p["status"] == "critical" for p in cluster_payloads):
            actions.append("Restart the CrashLoopBackOff pod and investigate OOM conditions.")
        if any(p["agent"] == "Database Agent" and p["status"] == "critical" for p in cluster_payloads):
            actions.append("Investigate database connection pool exhaustion and consider scaling.")
        if any(p["agent"] == "Kafka Agent" and p["status"] == "critical" for p in cluster_payloads):
            actions.append("Restore Kafka broker connectivity and monitor consumer lag recovery.")
        if any(p["agent"] == "Dynatrace Agent" and p["status"] == "critical" for p in cluster_payloads):
            actions.append("Investigate service unavailability and process group health.")
    elif warning_count > 0:
        actions.append("Monitor degraded systems closely. Consider preemptive scaling or maintenance.")
    else:
        actions.append("No immediate action required. Continue routine monitoring.")

    return {
        "agent": "Summary Agent",
        "executiveSummary": " ".join(summary_parts),
        "overallSeverity": overall_severity,
        "recommendedActions": actions,
        "systemBreakdown": {
            "critical": critical_count,
            "warning": warning_count,
            "healthy": healthy_count,
            "total": len(cluster_payloads),
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def suggest_agent(device_id, rca_result, analyst_result, cluster_payloads):
    """Suggest Agent — produces prioritized remediation suggestions based on all analysis data."""
    suggestions = []

    k8s = _get_agent(cluster_payloads, "Kubernetes Agent")
    dynatrace = _get_agent(cluster_payloads, "Dynatrace Agent")
    db = _get_agent(cluster_payloads, "Database Agent")
    kafka = _get_agent(cluster_payloads, "Kafka Agent")

    # Kubernetes-specific suggestions
    if k8s and k8s["status"] == "critical":
        suggestions.append({
            "action": f"Restart the CrashLoopBackOff pod for device {device_id} and increase memory limits to prevent OOM kills.",
            "expectedImpact": "Restores telemetry collection and heartbeat transmission within 2-5 minutes.",
            "confidence": 0.91,
            "priority": "critical",
            "source": "Kubernetes Agent",
        })
        if k8s["metrics"].get("podRestarts", 0) > 10:
            suggestions.append({
                "action": "Investigate root cause of repeated pod crashes — check application logs for memory leaks or configuration errors.",
                "expectedImpact": "Prevents recurring CrashLoopBackOff cycles and stabilizes the agent long-term.",
                "confidence": 0.85,
                "priority": "high",
                "source": "Kubernetes Agent",
            })
    elif k8s and k8s["status"] == "warning":
        suggestions.append({
            "action": "Scale up resource limits for the DCM agent pod — CPU and memory are approaching thresholds.",
            "expectedImpact": "Prevents potential pod eviction and maintains stable telemetry collection.",
            "confidence": 0.78,
            "priority": "medium",
            "source": "Kubernetes Agent",
        })

    # Database-specific suggestions
    if db and db["status"] == "critical":
        suggestions.append({
            "action": "Increase database connection pool size and investigate long-running queries causing pool exhaustion.",
            "expectedImpact": "Reduces query latency and unblocks telemetry write pipeline.",
            "confidence": 0.88,
            "priority": "critical",
            "source": "Database Agent",
        })
        if db["metrics"].get("replicationLagSec", 0) > 10:
            suggestions.append({
                "action": f"Address replication lag ({db['metrics']['replicationLagSec']}s) — check network bandwidth and replica health.",
                "expectedImpact": "Ensures data consistency across replicas and prevents read staleness.",
                "confidence": 0.82,
                "priority": "high",
                "source": "Database Agent",
            })
    elif db and db["status"] == "warning":
        suggestions.append({
            "action": "Monitor connection pool utilization and consider preemptive scaling before peak load.",
            "expectedImpact": "Avoids connection pool exhaustion during traffic spikes.",
            "confidence": 0.75,
            "priority": "medium",
            "source": "Database Agent",
        })

    # Kafka-specific suggestions
    if kafka and kafka["status"] == "critical":
        suggestions.append({
            "action": "Restore Kafka broker connectivity and verify cluster health — check network partitions and broker logs.",
            "expectedImpact": "Resumes message flow and begins draining consumer lag backlog.",
            "confidence": 0.89,
            "priority": "critical",
            "source": "Kafka Agent",
        })
        if kafka["metrics"].get("consumerLag", 0) > 50000:
            suggestions.append({
                "action": f"Scale up consumer instances to drain the {kafka['metrics']['consumerLag']:,} message backlog faster.",
                "expectedImpact": "Reduces consumer lag recovery time from hours to minutes.",
                "confidence": 0.80,
                "priority": "high",
                "source": "Kafka Agent",
            })
    elif kafka and kafka["status"] == "warning":
        suggestions.append({
            "action": "Increase consumer throughput or add partitions to handle growing message volume.",
            "expectedImpact": "Prevents consumer lag from reaching critical thresholds.",
            "confidence": 0.73,
            "priority": "medium",
            "source": "Kafka Agent",
        })

    # Dynatrace-specific suggestions
    if dynatrace and dynatrace["status"] == "critical":
        suggestions.append({
            "action": "Investigate service unavailability — check process group health and restart affected services.",
            "expectedImpact": "Restores service availability and reduces error rate to normal levels.",
            "confidence": 0.87,
            "priority": "critical",
            "source": "Dynatrace Agent",
        })
    elif dynatrace and dynatrace["status"] == "warning":
        suggestions.append({
            "action": "Optimize service response times — review recent deployments and check for performance regressions.",
            "expectedImpact": "Improves service response times and reduces error rate.",
            "confidence": 0.74,
            "priority": "medium",
            "source": "Dynatrace Agent",
        })

    # Cross-domain suggestions from analyst correlations
    impact_areas = analyst_result.get("impactAreas", [])
    if "Data pipeline" in impact_areas:
        suggestions.append({
            "action": "Implement circuit breaker between database writes and Kafka consumers to prevent cascading failures.",
            "expectedImpact": "Isolates failures and prevents database pressure from blocking message processing.",
            "confidence": 0.70,
            "priority": "high",
            "source": "Analyst Agent correlation",
        })

    # Healthy state suggestion
    if not suggestions:
        suggestions.append({
            "action": "No remediation needed — continue routine monitoring and review alerting thresholds.",
            "expectedImpact": "Maintains current healthy state with proactive monitoring.",
            "confidence": 0.95,
            "priority": "low",
            "source": "General",
        })

    # Sort by priority
    priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    suggestions.sort(key=lambda s: priority_order.get(s["priority"], 4))

    return {
        "agent": "Suggest Agent",
        "suggestions": suggestions,
        "totalSuggestions": len(suggestions),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def _get_agent(payloads, agent_name):
    for p in payloads:
        if p["agent"] == agent_name:
            return p
    return None
