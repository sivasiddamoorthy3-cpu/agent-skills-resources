import re


def analyze_logs(device_id, logs_data, telemetry_data, connectivity_data):
    logs = logs_data.get("logs", []) if logs_data else []
    errors = []
    warnings = []
    patterns = {}

    for log in logs:
        if log["level"] == "ERROR":
            errors.append({
                "timestamp": log["timestamp"],
                "message": log["message"],
                "traceId": log["traceId"],
            })
            pattern = _extract_pattern(log["message"])
            patterns[pattern] = patterns.get(pattern, 0) + 1

        elif log["level"] == "WARN":
            warnings.append({
                "timestamp": log["timestamp"],
                "message": log["message"],
                "traceId": log["traceId"],
            })

    root_cause = _determine_root_cause(errors, warnings, telemetry_data, connectivity_data)
    severity = _assess_severity(errors, warnings, connectivity_data)
    confidence = _calculate_confidence(errors, patterns)

    summary = _build_summary(device_id, errors, warnings, root_cause, severity)

    return {
        "deviceId": device_id,
        "summary": summary,
        "errors": errors,
        "warnings": warnings,
        "patterns": patterns,
        "rootCause": root_cause,
        "severity": severity,
        "confidence": confidence,
    }


def _extract_pattern(message):
    message = re.sub(r'\d+', 'N', message)
    message = re.sub(r'[0-9a-f]{8}', 'ID', message)
    return message[:80]


def _determine_root_cause(errors, warnings, telemetry_data, connectivity_data):
    error_messages = [e["message"].lower() for e in errors]
    warning_messages = [w["message"].lower() for w in warnings]

    if any("oom" in m or "memory" in m and "critical" in m for m in error_messages):
        return "Memory exhaustion (OOM) - The device ran out of memory, causing the agent process to be killed."

    if any("connection timeout" in m or "connection reset" in m for m in error_messages):
        if any("packet loss" in m or "dns resolution" in m for m in error_messages):
            return "Network connectivity issues - Multiple network-related failures indicate underlying network problems (DNS, packet loss, timeouts)."
        return "Connection failures - The device is experiencing intermittent connectivity issues to the management server."

    if any("configuration" in m and ("corrupt" in m or "invalid" in m) for m in error_messages):
        return "Configuration corruption - A malformed configuration file caused the agent to crash."

    if any("tls" in m or "certificate" in m for m in error_messages):
        return "TLS/Certificate issues - Certificate verification failures are preventing secure communication."

    if any("disk full" in m or "disk" in m for m in error_messages):
        return "Disk space exhaustion - The device has run out of disk space, preventing local caching and operations."

    if any("terminated" in m or "fatal" in m or "shutting down" in m for m in error_messages):
        return "Agent crash - The DCM agent terminated unexpectedly. Check error logs for the specific cause."

    if errors:
        return "Multiple errors detected - Review the error list for specific failure details."

    return None


def _assess_severity(errors, warnings, connectivity_data):
    if connectivity_data and connectivity_data.get("status") == "OFFLINE":
        return "critical"

    error_messages = [e["message"].lower() for e in errors]
    if any("fatal" in m or "critical" in m or "oom" in m for m in error_messages):
        return "critical"

    if len(errors) >= 3:
        return "high"

    if errors:
        return "medium"

    if warnings:
        return "low"

    return "healthy"


def _calculate_confidence(errors, patterns):
    if not errors:
        return 0.0

    repeated = sum(1 for count in patterns.values() if count > 1)
    if repeated > 0:
        return min(0.95, 0.7 + (repeated * 0.1))

    if len(errors) >= 3:
        return 0.75

    return 0.5


def _build_summary(device_id, errors, warnings, root_cause, severity):
    parts = [f"Analysis for device {device_id}:"]

    if not errors and not warnings:
        return f"Device {device_id} is healthy. No errors or warnings detected in recent logs."

    parts.append(f"Found {len(errors)} error(s) and {len(warnings)} warning(s).")
    parts.append(f"Severity: {severity}.")

    if root_cause:
        parts.append(f"Probable root cause: {root_cause}")

    return " ".join(parts)
