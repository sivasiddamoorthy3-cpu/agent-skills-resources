import json
import os
from datetime import datetime, timezone
from pathlib import Path

MOCK_DATA_DIR = Path(__file__).parent.parent / "mock-data"

_devices = []
_connectivity = []
_telemetry = []
_logs = []
_trends = []
_sac_sessions = {}
_support_sessions = {}
_alerts = []


def load_mock_data():
    global _devices, _connectivity, _telemetry, _logs, _trends

    with open(MOCK_DATA_DIR / "devices.json") as f:
        _devices = json.load(f)

    with open(MOCK_DATA_DIR / "connectivity.json") as f:
        _connectivity = json.load(f)

    with open(MOCK_DATA_DIR / "telemetry.json") as f:
        _telemetry = json.load(f)

    with open(MOCK_DATA_DIR / "logs.json") as f:
        _logs = json.load(f)

    with open(MOCK_DATA_DIR / "trends.json") as f:
        _trends = json.load(f)


def get_all_devices():
    result = []
    conn_map = {c["deviceId"]: c for c in _connectivity}
    tel_map = {t["deviceId"]: t for t in _telemetry}
    for d in _devices:
        conn = conn_map.get(d["deviceId"], {})
        tel = tel_map.get(d["deviceId"], {})
        conn_status = conn.get("status", "OFFLINE")
        tel_status = tel.get("telemetryStatus", "RED")
        if conn_status == "OFFLINE":
            tel_status = "RED"
        result.append({
            **d,
            "status": conn_status,
            "lastSeen": conn.get("lastSeen"),
            "telemetryStatus": tel_status,
            "uptimeHours": conn.get("uptimeHours", 0),
        })
    return result


def get_device(device_id: str):
    for d in _devices:
        if d["deviceId"] == device_id:
            conn_map = {c["deviceId"]: c for c in _connectivity}
            tel_map = {t["deviceId"]: t for t in _telemetry}
            conn = conn_map.get(device_id, {})
            tel = tel_map.get(device_id, {})
            conn_status = conn.get("status", "OFFLINE")
            tel_status = tel.get("telemetryStatus", "RED")
            if conn_status == "OFFLINE":
                tel_status = "RED"
            return {
                **d,
                "status": conn_status,
                "lastSeen": conn.get("lastSeen"),
                "telemetryStatus": tel_status,
                "uptimeHours": conn.get("uptimeHours", 0),
            }
    return None


def get_connectivity(device_id: str):
    for c in _connectivity:
        if c["deviceId"] == device_id:
            return c
    return None


def get_telemetry(device_id: str):
    for t in _telemetry:
        if t["deviceId"] == device_id:
            return t
    return None


def get_logs(device_id: str):
    for l in _logs:
        if l["deviceId"] == device_id:
            return l
    return None


def get_sac_sessions():
    return list(_sac_sessions.values())


def create_sac_session(session: dict):
    _sac_sessions[session["sessionId"]] = session
    return session


def delete_sac_session(device_id: str):
    to_remove = [k for k, v in _sac_sessions.items() if v["deviceId"] == device_id]
    for k in to_remove:
        _sac_sessions[k]["status"] = "Terminated"
        removed = _sac_sessions.pop(k)
        return removed
    return None


def get_support_sessions():
    return list(_support_sessions.values())


def get_support_session_by_device(device_id: str):
    for k, v in list(_support_sessions.items()):
        if v["deviceId"] == device_id:
            expires_at = v.get("connection", {}).get("expiresAt")
            if expires_at:
                try:
                    exp = datetime.fromisoformat(expires_at)
                    if exp <= datetime.now(timezone.utc):
                        v["status"] = "Expired"
                        _support_sessions.pop(k, None)
                        return None
                except (ValueError, TypeError):
                    pass
            return v
    return None


def create_support_session(session: dict):
    _support_sessions[session["sessionId"]] = session
    return session


def delete_support_session(device_id: str):
    to_remove = [k for k, v in _support_sessions.items() if v["deviceId"] == device_id]
    for k in to_remove:
        _support_sessions[k]["status"] = "Ended"
        removed = _support_sessions.pop(k)
        return removed
    return None


def get_fleet_health():
    green = 0
    orange = 0
    red = 0
    for t in _telemetry:
        status = t.get("telemetryStatus", "RED")
        if status == "GREEN":
            green += 1
        elif status == "ORANGE":
            orange += 1
        else:
            red += 1
    return {"green": green, "orange": orange, "red": red}


def get_active_sessions():
    return {
        "sac": list(_sac_sessions.values()),
        "support": list(_support_sessions.values()),
        "totalSac": len(_sac_sessions),
        "totalSupport": len(_support_sessions),
    }


def get_telemetry_health_breakdown():
    green = 0
    orange = 0
    red = 0
    device_ids_with_telemetry = set()
    for t in _telemetry:
        device_ids_with_telemetry.add(t["deviceId"])
        status = t.get("telemetryStatus", "RED")
        if status == "GREEN":
            green += 1
        elif status == "ORANGE":
            orange += 1
        else:
            red += 1
    for d in _devices:
        if d["deviceId"] not in device_ids_with_telemetry:
            red += 1
    return {"green": green, "orange": orange, "red": red}


def get_trends():
    return _trends


def get_all_logs():
    return _logs


def get_all_telemetry():
    return _telemetry


def get_all_connectivity():
    return _connectivity


def get_alerts():
    return _alerts


def add_alert(alert: dict):
    _alerts.append(alert)
    return alert


def add_alerts_dedup(alerts: list):
    added = []
    existing_keys = {(a["deviceId"], a["title"]) for a in _alerts if a.get("status") == "active"}
    for alert in alerts:
        key = (alert["deviceId"], alert["title"])
        if key not in existing_keys:
            _alerts.append(alert)
            added.append(alert)
            existing_keys.add(key)
    return added


def get_alerts_for_device(device_id: str):
    return [a for a in _alerts if a["deviceId"] == device_id]
