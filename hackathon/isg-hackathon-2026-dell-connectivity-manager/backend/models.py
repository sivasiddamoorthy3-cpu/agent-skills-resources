from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class Device(BaseModel):
    deviceId: str
    hostname: str
    product: str
    model: str
    os: str
    dcmVersion: str
    location: str
    tags: list[str]


class ConnectivityHistoryEntry(BaseModel):
    timestamp: str
    status: str


class ConnectivityState(BaseModel):
    deviceId: str
    status: str  # ONLINE, OFFLINE
    lastSeen: Optional[str] = None
    uptimeHours: int
    connectivityHistory: list[ConnectivityHistoryEntry] = []


class TelemetryMetric(BaseModel):
    metric: str
    values: list
    timestamps: list[str]
    collectionInterval: str
    status: str  # GREEN, ORANGE, RED


class DeviceTelemetry(BaseModel):
    deviceId: str
    metrics: list[TelemetryMetric]


class LogEntry(BaseModel):
    timestamp: str
    level: str  # INFO, WARN, ERROR, DEBUG
    source: str
    message: str
    traceId: str


class DeviceLogs(BaseModel):
    deviceId: str
    logs: list[LogEntry]


class DeviceWithStatus(BaseModel):
    deviceId: str
    hostname: str
    product: str
    model: str
    os: str
    dcmVersion: str
    location: str
    tags: list[str]
    status: str
    lastSeen: Optional[str] = None
    telemetryStatus: Optional[str] = None
    uptimeHours: Optional[int] = None


class SACSession(BaseModel):
    sessionId: str
    deviceId: str
    status: str  # Starting, Active, Terminated
    startedAt: str
    operator: str
    timeoutMinutes: int = 15


class SupportSession(BaseModel):
    sessionId: str
    deviceId: str
    status: str  # Active, Ended
    startedAt: str
    engineer: str
    actions: list[str] = []


class AIAnalysisRequest(BaseModel):
    deviceId: str


class AIAnalysisResponse(BaseModel):
    deviceId: str
    summary: str
    errors: list[dict]
    rootCause: Optional[str] = None
    severity: str
    confidence: float


class AISummarizeResponse(BaseModel):
    deviceId: str
    summary: str
    keyEvents: list[str]
    timeRange: str


class AIReportResponse(BaseModel):
    deviceId: str
    report: str
    generatedAt: str


class AISuggestion(BaseModel):
    action: str
    expectedImpact: str
    confidence: float


class AISuggestResponse(BaseModel):
    deviceId: str
    suggestions: list[AISuggestion]


class Alert(BaseModel):
    alertId: str
    deviceId: str
    severity: str  # critical, warning, info
    title: str
    description: str
    createdAt: str
    status: str  # active, acknowledged, resolved
    recommendedAction: Optional[str] = None
