from datetime import datetime, timezone


def generate_report(device_id, device, logs_data, telemetry_data, connectivity_data):
    sections = []

    sections.append("# Device Health Report")
    sections.append(f"**Generated:** {datetime.now(timezone.utc).isoformat()}")
    sections.append(f"**Device:** {device_id} ({device.get('hostname', 'Unknown')})")
    sections.append("")

    sections.append("## Device Information")
    sections.append(f"- **Hostname:** {device.get('hostname', 'N/A')}")
    sections.append(f"- **Product:** {device.get('product', 'N/A')}")
    sections.append(f"- **Model:** {device.get('model', 'N/A')}")
    sections.append(f"- **OS:** {device.get('os', 'N/A')}")
    sections.append(f"- **DCM Version:** {device.get('dcmVersion', 'N/A')}")
    sections.append(f"- **Location:** {device.get('location', 'N/A')}")
    sections.append(f"- **Tags:** {', '.join(device.get('tags', []))}")
    sections.append("")

    sections.append("## Connectivity Status")
    if connectivity_data:
        sections.append(f"- **Status:** {connectivity_data.get('status', 'UNKNOWN')}")
        sections.append(f"- **Last Seen:** {connectivity_data.get('lastSeen', 'N/A')}")
        sections.append(f"- **Uptime:** {connectivity_data.get('uptimeHours', 0)} hours")
    else:
        sections.append("- No connectivity data available.")
    sections.append("")

    sections.append("## Telemetry Summary")
    if telemetry_data and telemetry_data.get("metrics"):
        for metric in telemetry_data["metrics"]:
            values = metric.get("values", [])
            if values:
                avg_val = sum(values) / len(values)
                max_val = max(values)
                min_val = min(values)
                sections.append(f"### {metric['metric']}")
                sections.append(f"- **Status:** {metric.get('status', 'N/A')}")
                sections.append(f"- **Average:** {avg_val:.1f}")
                sections.append(f"- **Max:** {max_val:.1f}")
                sections.append(f"- **Min:** {min_val:.1f}")
                sections.append(f"- **Data Points:** {len(values)}")
                sections.append("")
    else:
        sections.append("- No telemetry data available.")
        sections.append("")

    sections.append("## Recent Log Activity")
    if logs_data and logs_data.get("logs"):
        logs = logs_data["logs"]
        error_count = sum(1 for l in logs if l["level"] == "ERROR")
        warn_count = sum(1 for l in logs if l["level"] == "WARN")
        sections.append(f"- **Total Entries:** {len(logs)}")
        sections.append(f"- **Errors:** {error_count}")
        sections.append(f"- **Warnings:** {warn_count}")
        sections.append("")

        if error_count > 0:
            sections.append("### Recent Errors")
            for log in logs:
                if log["level"] == "ERROR":
                    sections.append(f"- [{log['timestamp']}] {log['message']}")
            sections.append("")
    else:
        sections.append("- No log data available.")
        sections.append("")

    sections.append("## Recommendations")
    recommendations = _generate_recommendations(device, connectivity_data, telemetry_data, logs_data)
    if recommendations:
        for rec in recommendations:
            sections.append(f"- {rec}")
    else:
        sections.append("- No immediate actions required. System is healthy.")

    report_text = "\n".join(sections)

    return {
        "deviceId": device_id,
        "report": report_text,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
    }


def _generate_recommendations(device, connectivity_data, telemetry_data, logs_data):
    recs = []

    if connectivity_data:
        status = connectivity_data.get("status", "")
        if status == "OFFLINE":
            recs.append("CRITICAL: Device is offline. Investigate network connectivity and agent status immediately.")

    if telemetry_data:
        tel_status = telemetry_data.get("telemetryStatus", "RED")
        if tel_status == "RED":
            recs.append("CRITICAL: Telemetry state is RED — device has not sent telemetry data in the last hour. Investigate agent health.")
        elif tel_status == "ORANGE":
            recs.append("WARNING: Telemetry state is ORANGE — device is sending data intermittently. Check agent connectivity.")

    if logs_data and logs_data.get("logs"):
        error_count = sum(1 for l in logs_data["logs"] if l["level"] == "ERROR")
        if error_count >= 5:
            recs.append(f"High error rate ({error_count} errors). Immediate investigation recommended.")
        elif error_count >= 2:
            recs.append(f"Multiple errors detected ({error_count}). Review error logs for patterns.")

    version = device.get("dcmVersion", "")
    if version and version < "4.2.0":
        recs.append(f"DCM client version {version} is outdated. Consider upgrading to the latest version.")

    return recs
