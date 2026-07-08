def summarize_logs(device_id, logs_data):
    logs = logs_data.get("logs", []) if logs_data else []

    if not logs:
        return {
            "deviceId": device_id,
            "summary": f"No log entries available for device {device_id}.",
            "keyEvents": [],
            "timeRange": "N/A",
        }

    sorted_logs = sorted(logs, key=lambda x: x["timestamp"])
    time_range = f"{sorted_logs[0]['timestamp']} to {sorted_logs[-1]['timestamp']}"

    error_count = sum(1 for l in logs if l["level"] == "ERROR")
    warn_count = sum(1 for l in logs if l["level"] == "WARN")
    info_count = sum(1 for l in logs if l["level"] == "INFO")
    debug_count = sum(1 for l in logs if l["level"] == "DEBUG")

    key_events = []
    for log in sorted_logs:
        if log["level"] in ("ERROR", "WARN"):
            key_events.append(f"[{log['timestamp']}] {log['level']}: {log['message']}")

    summary_parts = [
        f"Log summary for device {device_id} covering {time_range}.",
        f"Total entries: {len(logs)} ({error_count} errors, {warn_count} warnings, {info_count} info, {debug_count} debug).",
    ]

    if error_count > 0:
        error_msgs = [l["message"] for l in sorted_logs if l["level"] == "ERROR"]
        summary_parts.append(f"Critical issues detected: {error_msgs[0]}")
        if error_count > 1:
            summary_parts.append(f"Additional {error_count - 1} error(s) found in the same period.")

    if warn_count > 0 and error_count == 0:
        warn_msgs = [l["message"] for l in sorted_logs if l["level"] == "WARN"]
        summary_parts.append(f"Warnings present: {warn_msgs[0]}")

    if error_count == 0 and warn_count == 0:
        summary_parts.append("System operating normally with no issues detected.")

    return {
        "deviceId": device_id,
        "summary": " ".join(summary_parts),
        "keyEvents": key_events[:10],
        "timeRange": time_range,
        "stats": {
            "total": len(logs),
            "errors": error_count,
            "warnings": warn_count,
            "info": info_count,
            "debug": debug_count,
        },
    }
