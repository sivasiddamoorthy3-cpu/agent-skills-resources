import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import asyncio
import random

from database import load_mock_data, get_all_devices, get_fleet_health, get_active_sessions, get_alerts, get_telemetry_health_breakdown, get_connectivity, get_telemetry, get_logs, add_alerts_dedup
from ai.alerter import detect_anomalies
from routers import devices, alerts, ai, reports

app = FastAPI(
    title="Dell Connectivity Manager API",
    description="Manage and monitor Dell iDRAC-enabled devices with AI-powered intelligence",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(devices.router)
app.include_router(alerts.router)
app.include_router(ai.router)
app.include_router(reports.router)


@app.on_event("startup")
def startup():
    load_mock_data()


@app.get("/")
def root():
    return {
        "name": "Dell Connectivity Manager API",
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.get("/api/health")
def health():
    return {"status": "healthy"}


@app.get("/api/dashboard/stats")
def dashboard_stats():
    all_devices = get_all_devices()
    # Proactive alert scan: run anomaly detection for all devices on every dashboard load
    for d in all_devices:
        did = d["deviceId"]
        conn = get_connectivity(did)
        telem = get_telemetry(did)
        logs_data = get_logs(did)
        result = detect_anomalies(did, logs_data, telem, conn)
        raw_alerts = result.get("rawAlerts", [])
        add_alerts_dedup(raw_alerts)
    fleet_health = get_fleet_health()
    sessions = get_active_sessions()
    alerts_list = get_alerts()
    active_alerts = [a for a in alerts_list if a.get("status") == "active"]
    status_counts = {}
    for d in all_devices:
        s = d.get("status", "OFFLINE")
        status_counts[s] = status_counts.get(s, 0) + 1
    return {
        "totalDevices": len(all_devices),
        "statusBreakdown": status_counts,
        "activeAlerts": len(active_alerts),
        "activeAlertsList": sorted(active_alerts, key=lambda a: a.get("createdAt", ""), reverse=True),
        "fleetHealth": fleet_health,
        "activeSessions": {
            "sac": sessions["totalSac"],
            "support": sessions["totalSupport"],
            "total": sessions["totalSac"] + sessions["totalSupport"],
        },
        "telemetryBreakdown": get_telemetry_health_breakdown(),
    }


@app.get("/api/sessions")
def list_sessions():
    return get_active_sessions()


MOCK_RESPONSES = {
    "help": "Available commands: help, whoami, uptime, hostname, ifconfig, dmesg, top, df, free, exit",
    "whoami": "support-engineer",
    "uptime": " 11:30:02 up 47 days, 3:22, 1 user, load average: 0.12, 0.08, 0.05",
    "hostname": "idrac-{device}",
    "ifconfig": "eth0: flags=4163<UP,BROADCAST,RUNNING,MULTICAST> mtu 1500\n        inet 10.0.0.{ip} netmask 255.255.255.0\n        ether 00:1a:2b:3c:4d:5e txqueuelen 1000",
    "dmesg": "[    0.000000] Linux version 5.15.0-dell-idrac\n[    0.102943] DMI: Dell Inc. PowerEdge R750/0WMK3J\n[   12.445102] iDRAC9 firmware v6.10.30.00",
    "top": "Tasks: 142 total, 1 running, 141 sleeping\n%Cpu(s): 2.3 us, 1.1 sy, 0.0 ni, 96.4 id\nMiB Mem: 32768.0 total, 28412.3 free, 2104.5 used\n  PID USER      PR  NI    VIRT    RES  COMMAND\n    1 root      20   0  168940  13280  systemd\n  412 root      20   0   72304   6144  idrac-agent",
    "df": "Filesystem     1K-blocks    Used Available Use% Mounted on\n/dev/sda1       41943040 8234112  33708928  20% /\ntmpfs            8388608       0   8388608   0% /dev/shm",
    "free": "              total        used        free      shared  buff/cache   available\nMem:       33554432     2155520    29097472      262144     2301440    30932992\nSwap:       2097152           0     2097152",
}


@app.websocket("/ws/terminal/{session_id}")
async def ws_terminal(websocket: WebSocket, session_id: str):
    await websocket.accept()
    device_num = random.randint(10, 250)
    await websocket.send_text(f"\r\nConnected to iDRAC remote session [{session_id}]\r\n")
    await websocket.send_text("Dell iDRAC9 Enterprise | PowerEdge R750\r\n")
    await websocket.send_text("Type 'help' for available commands.\r\n\r\n$ ")
    try:
        while True:
            data = await websocket.receive_text()
            cmd = data.strip()
            if not cmd:
                await websocket.send_text("\r\n$ ")
                continue
            if cmd == "exit":
                await websocket.send_text("\r\nSession terminated. Goodbye.\r\n")
                await websocket.close()
                break
            response = MOCK_RESPONSES.get(cmd)
            if response:
                out = response.replace("{device}", session_id[:8]).replace("{ip}", str(device_num))
                await websocket.send_text(f"\r\n{out}\r\n$ ")
            else:
                await websocket.send_text(f"\r\n-bash: {cmd}: command not found\r\n$ ")
    except WebSocketDisconnect:
        pass
