def generate_suggestions(device_id, logs_data, telemetry_data, connectivity_data):
    suggestions = []
    logs = logs_data.get("logs", []) if logs_data else []
    error_messages = [l["message"].lower() for l in logs if l["level"] == "ERROR"]
    warn_messages = [l["message"].lower() for l in logs if l["level"] == "WARN"]

    if any("oom" in m or ("memory" in m and "critical" in m) for m in error_messages):
        suggestions.append({
            "action": "Increase memory allocation or investigate memory leak in the telemetry collector module. Consider restarting the agent with memory limits configured.",
            "expectedImpact": "Prevents OOM kills and agent crashes. Restores stable telemetry collection.",
            "confidence": 0.9,
        })

    if any("connection timeout" in m or "connection reset" in m for m in error_messages):
        suggestions.append({
            "action": "Check network connectivity between the device and the management server. Verify firewall rules, DNS resolution, and proxy settings.",
            "expectedImpact": "Resolves telemetry push failures and restores reliable data collection.",
            "confidence": 0.8,
        })

    if any("dns resolution" in m for m in error_messages):
        suggestions.append({
            "action": "Verify DNS configuration on the device. Check /etc/resolv.conf or DNS server settings. Consider adding a fallback DNS server.",
            "expectedImpact": "Restores name resolution for telemetry and management endpoints.",
            "confidence": 0.85,
        })

    if any("certificate" in m or "tls" in m for m in error_messages):
        suggestions.append({
            "action": "Renew or update the TLS certificate on the device. Verify the certificate chain and ensure the CA is trusted.",
            "expectedImpact": "Restores secure communication with the management server.",
            "confidence": 0.85,
        })

    if any("disk full" in m or "disk" in m and "full" in m for m in error_messages):
        suggestions.append({
            "action": "Free up disk space by removing old logs, temporary files, or expanding the disk. Configure log rotation to prevent recurrence.",
            "expectedImpact": "Restores local caching and prevents data loss.",
            "confidence": 0.9,
        })

    if any("configuration" in m and ("corrupt" in m or "invalid" in m) for m in error_messages):
        suggestions.append({
            "action": "Restore the configuration file from the last known good backup. Validate YAML syntax before applying. Check for recursive includes.",
            "expectedImpact": "Restores agent functionality and prevents crash loops.",
            "confidence": 0.85,
        })

    if any("cpu" in m and ("90%" in m or "throttl" in m) for m in warn_messages):
        suggestions.append({
            "action": "Identify high-CPU processes on the device. Consider adjusting telemetry collection intervals or offloading processing.",
            "expectedImpact": "Reduces CPU pressure and improves overall device responsiveness.",
            "confidence": 0.7,
        })

    if any("memory" in m and "threshold" in m for m in warn_messages):
        suggestions.append({
            "action": "Monitor memory trends. If usage continues to climb, schedule a maintenance window for agent restart.",
            "expectedImpact": "Prevents potential OOM condition before it becomes critical.",
            "confidence": 0.7,
        })

    if connectivity_data and connectivity_data.get("status") == "OFFLINE":
        suggestions.append({
            "action": "Initiate a remote support session or SAC session to diagnose the offline device. Check if the agent process is running.",
            "expectedImpact": "Restores device visibility and management capability.",
            "confidence": 0.75,
        })

    if telemetry_data:
        for metric in telemetry_data.get("metrics", []):
            if metric.get("status") == "RED":
                suggestions.append({
                    "action": f"Investigate telemetry collection failure for {metric['metric']}. Restart the telemetry collector or check agent configuration.",
                    "expectedImpact": f"Restores {metric['metric']} telemetry data collection.",
                    "confidence": 0.75,
                })

    if not suggestions:
        suggestions.append({
            "action": "No immediate actions required. Continue monitoring device health.",
            "expectedImpact": "Maintain current healthy state.",
            "confidence": 1.0,
        })

    suggestions.sort(key=lambda x: x["confidence"], reverse=True)

    return {
        "deviceId": device_id,
        "suggestions": suggestions[:5],
    }
