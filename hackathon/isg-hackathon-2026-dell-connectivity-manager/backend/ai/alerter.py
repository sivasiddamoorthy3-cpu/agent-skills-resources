import uuid
from datetime import datetime, timezone


def detect_anomalies(device_id, logs_data, telemetry_data, connectivity_data):
    alerts = []
    logs = logs_data.get("logs", []) if logs_data else []

    error_count = sum(1 for l in logs if l["level"] == "ERROR")
    if error_count >= 3:
        alerts.append(_create_alert(
            device_id,
            severity="critical",
            title=f"High error rate on {device_id}",
            description=f"Detected {error_count} errors in recent logs. Multiple failures indicate a systemic issue requiring immediate attention.",
            action="Review error logs, check agent status, and consider initiating a remote support session.",
        ))

    if connectivity_data and connectivity_data.get("status") == "OFFLINE":
        alerts.append(_create_alert(
            device_id,
            severity="critical",
            title=f"Device {device_id} is offline",
            description=f"Device has been offline since {connectivity_data.get('lastSeen', 'unknown')}. No heartbeat received.",
            action="Check physical connectivity, network configuration, and agent process status.",
        ))

    if telemetry_data:
        for metric in telemetry_data.get("metrics", []):
            if metric.get("status") == "RED":
                alerts.append(_create_alert(
                    device_id,
                    severity="critical",
                    title=f"Telemetry state RED on {device_id}",
                    description="Device has not sent telemetry data in the last hour.",
                    action="Investigate agent health and restart telemetry collector.",
                ))
            elif metric.get("status") == "ORANGE":
                alerts.append(_create_alert(
                    device_id,
                    severity="warning",
                    title=f"Telemetry state ORANGE on {device_id}",
                    description="Device is sending telemetry data intermittently.",
                    action="Check agent connectivity and telemetry pipeline.",
                ))

    error_messages = [l["message"].lower() for l in logs if l["level"] == "ERROR"]
    if any("oom" in m or "fatal" in m or "terminated" in m for m in error_messages):
        alerts.append(_create_alert(
            device_id,
            severity="critical",
            title=f"Agent crash detected on {device_id}",
            description="The Dell Connectivity Manager agent appears to have crashed or been terminated. Immediate investigation required.",
            action="Check system logs, restart the agent, and investigate the root cause.",
        ))

    grouped = _group_alerts(alerts)

    return {
        "deviceId": device_id,
        "alerts": grouped,
        "rawAlerts": alerts,
        "totalAlerts": len(grouped),
    }


def _group_alerts(alerts):
    if len(alerts) <= 1:
        return alerts
    severity_order = {"critical": 0, "warning": 1, "info": 2}
    grouped_by_severity = {}
    for a in alerts:
        sev = a["severity"]
        grouped_by_severity.setdefault(sev, []).append(a)
    result = []
    for sev in sorted(grouped_by_severity, key=lambda s: severity_order.get(s, 9)):
        group = grouped_by_severity[sev]
        if len(group) > 2:
            combined = _create_alert(
                device_id=group[0]["deviceId"],
                severity=sev,
                title=f"{len(group)} {sev} issues on {group[0]['deviceId']}",
                description="; ".join(a["title"] for a in group),
                action=group[0]["recommendedAction"],
            )
            combined["groupedAlertIds"] = [a["alertId"] for a in group]
            combined["groupSize"] = len(group)
            result.append(combined)
        else:
            result.extend(group)
    return result


def _create_alert(device_id, severity, title, description, action):
    return {
        "alertId": f"alert-{uuid.uuid4().hex[:8]}",
        "deviceId": device_id,
        "severity": severity,
        "title": title,
        "description": description,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "status": "active",
        "recommendedAction": action,
    }
