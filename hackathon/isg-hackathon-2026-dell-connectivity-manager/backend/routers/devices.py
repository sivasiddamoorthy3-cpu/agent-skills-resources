from fastapi import APIRouter, HTTPException
from datetime import datetime, timezone, timedelta
import uuid
import random
import secrets

from database import (
    get_all_devices, get_device, get_connectivity, get_telemetry, get_logs,
    create_sac_session, delete_sac_session,
    create_support_session, delete_support_session, get_support_session_by_device,
    add_alerts_dedup, get_alerts_for_device,
)
from ai.alerter import detect_anomalies
from ai.multi_agent import run_analysis

router = APIRouter(prefix="/api/devices", tags=["devices"])

MOCK_ENGINEERS = [
    "alice.johnson", "bob.martinez", "carol.nguyen", "dave.patel",
    "emma.wilson", "frank.chen", "grace.lee", "henry.kumar",
    "iris.thompson", "jake.davis",
]


@router.get("")
def list_devices(
    status: str = None,
    location: str = None,
    product: str = None,
    model: str = None,
    dcmVersion: str = None,
    telemetryStatus: str = None,
):
    devices = get_all_devices()
    if status:
        devices = [d for d in devices if d["status"] == status.upper()]
    if location:
        devices = [d for d in devices if location.lower() in d["location"].lower()]
    if product:
        devices = [d for d in devices if product.lower() in d.get("product", "").lower()]
    if model:
        devices = [d for d in devices if model.lower() in d.get("model", "").lower()]
    if dcmVersion:
        devices = [d for d in devices if d.get("dcmVersion", "") == dcmVersion]
    if telemetryStatus:
        devices = [d for d in devices if d.get("telemetryStatus", "") == telemetryStatus.upper()]
    return {"devices": devices, "total": len(devices)}


@router.get("/{device_id}")
def device_detail(device_id: str):
    device = get_device(device_id)
    if not device:
        raise HTTPException(status_code=404, detail=f"Device {device_id} not found")
    return device


@router.get("/{device_id}/connectivity")
def device_connectivity(device_id: str):
    conn = get_connectivity(device_id)
    if not conn:
        raise HTTPException(status_code=404, detail=f"Connectivity data not found for {device_id}")
    return conn


@router.get("/{device_id}/telemetry")
def device_telemetry(device_id: str):
    telemetry = get_telemetry(device_id)
    if not telemetry:
        raise HTTPException(status_code=404, detail=f"Telemetry data not found for {device_id}")
    return telemetry


@router.get("/{device_id}/logs")
def device_logs(device_id: str, level: str = None, limit: int = 50):
    logs_data = get_logs(device_id)
    if not logs_data:
        raise HTTPException(status_code=404, detail=f"Logs not found for {device_id}")
    logs = logs_data["logs"]
    if level:
        logs = [l for l in logs if l["level"] == level.upper()]
    return {"deviceId": device_id, "logs": logs[:limit], "total": len(logs)}


@router.post("/{device_id}/sac")
def start_sac(device_id: str):
    device = get_device(device_id)
    if not device:
        raise HTTPException(status_code=404, detail=f"Device {device_id} not found")
    session = {
        "sessionId": f"sac-{uuid.uuid4().hex[:8]}",
        "deviceId": device_id,
        "status": "Active",
        "startedAt": datetime.now(timezone.utc).isoformat(),
        "operator": "demo-operator",
        "timeoutMinutes": 15,
    }
    return create_sac_session(session)


@router.delete("/{device_id}/sac")
def end_sac(device_id: str):
    removed = delete_sac_session(device_id)
    if not removed:
        raise HTTPException(status_code=404, detail=f"No active SAC session for {device_id}")
    return {"message": "SAC session terminated", "session": removed}


@router.get("/{device_id}/support")
def get_support(device_id: str):
    device = get_device(device_id)
    if not device:
        raise HTTPException(status_code=404, detail=f"Device {device_id} not found")
    session = get_support_session_by_device(device_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"No active support session for {device_id}")
    return session


@router.post("/{device_id}/support")
def start_support(device_id: str):
    device = get_device(device_id)
    if not device:
        raise HTTPException(status_code=404, detail=f"Device {device_id} not found")

    # Duplicate prevention: return existing session if one exists
    existing = get_support_session_by_device(device_id)
    if existing:
        return existing

    # Simulate RBAC authorization check
    current_user_role = "support-engineer"  # mock — always authorized
    if current_user_role != "support-engineer":
        raise HTTPException(status_code=403, detail="Forbidden: support-engineer role required")

    now = datetime.now(timezone.utc)
    port = random.randint(4400, 4499)
    engineer = random.choice(MOCK_ENGINEERS)
    otp = secrets.token_hex(6)
    session_id = f"sup-{uuid.uuid4().hex[:8]}"

    session = {
        "sessionId": session_id,
        "deviceId": device_id,
        "status": "Connected",
        "startedAt": now.isoformat(),
        "engineer": engineer,
        "actions": [],
        "rbac": {
            "role": current_user_role,
            "authorized": True,
            "checkedAt": now.isoformat(),
        },
        "connection": {
            "host": "localhost",
            "port": port,
            "username": engineer,
            "password": otp,
            "sshCommand": f"ssh {engineer}@localhost -p {port}",
            "protocol": "ssh",
            "expiresAt": (now + timedelta(minutes=20)).isoformat(),
            "wsTerminal": f"/ws/terminal/{session_id}",
        },
    }
    return create_support_session(session)


@router.delete("/{device_id}/support")
def end_support(device_id: str):
    removed = delete_support_session(device_id)
    if not removed:
        raise HTTPException(status_code=404, detail=f"No active support session for {device_id}")
    return {"message": "Support session ended", "session": removed}


@router.get("/{device_id}/ai-analysis")
def ai_analysis(device_id: str):
    device = get_device(device_id)
    if not device:
        raise HTTPException(status_code=404, detail=f"Device {device_id} not found")
    connectivity_data = get_connectivity(device_id)
    telemetry_data = get_telemetry(device_id)
    logs_data = get_logs(device_id)
    return run_analysis(device_id, connectivity_data, telemetry_data, logs_data)


@router.get("/{device_id}/auto-alerts")
def auto_alerts(device_id: str):
    device = get_device(device_id)
    if not device:
        raise HTTPException(status_code=404, detail=f"Device {device_id} not found")
    logs_data = get_logs(device_id)
    telemetry_data = get_telemetry(device_id)
    connectivity_data = get_connectivity(device_id)
    result = detect_anomalies(device_id, logs_data, telemetry_data, connectivity_data)
    raw_alerts = result.get("rawAlerts", [])
    added = add_alerts_dedup(raw_alerts)
    all_device_alerts = get_alerts_for_device(device_id)
    return {
        "deviceId": device_id,
        "alerts": all_device_alerts,
        "newAlerts": len(added),
        "totalAlerts": len(all_device_alerts),
    }
