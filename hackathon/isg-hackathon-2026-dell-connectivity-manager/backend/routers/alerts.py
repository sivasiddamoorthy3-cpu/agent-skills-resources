from fastapi import APIRouter
from datetime import datetime, timezone
import uuid

from database import get_alerts, add_alert

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("")
def list_alerts(severity: str = None, status: str = None):
    alerts = get_alerts()
    if severity:
        alerts = [a for a in alerts if a["severity"] == severity.lower()]
    if status:
        alerts = [a for a in alerts if a["status"] == status.lower()]
    return {"alerts": alerts, "total": len(alerts)}


@router.post("")
def create_alert(alert_data: dict):
    alert = {
        "alertId": f"alert-{uuid.uuid4().hex[:8]}",
        "deviceId": alert_data.get("deviceId", "unknown"),
        "severity": alert_data.get("severity", "warning"),
        "title": alert_data.get("title", "Untitled Alert"),
        "description": alert_data.get("description", ""),
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "status": "active",
        "recommendedAction": alert_data.get("recommendedAction"),
    }
    return add_alert(alert)
