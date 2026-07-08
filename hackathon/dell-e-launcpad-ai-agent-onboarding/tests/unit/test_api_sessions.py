import uuid
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api import deps
from src.api.routes import sessions
from src.api.schemas import HealthResponse
from src.db.models import OnboardingSession
from src.session.state_machine import SessionState


def _build_test_app() -> FastAPI:
    """Build a FastAPI app without the database lifespan for unit testing."""
    test_app = FastAPI()
    test_app.include_router(sessions.router, prefix="/api")

    @test_app.get("/health", response_model=HealthResponse)
    async def health():
        return HealthResponse(status="ok", components={"api": "ok", "database": "ok"})

    @test_app.get("/metrics")
    async def metrics():
        import time
        return {"status": "ok", "uptime_seconds": time.time(), "version": "1.0.0"}

    @test_app.get("/", include_in_schema=False)
    async def root():
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/docs")

    @test_app.middleware("http")
    async def add_correlation_id(request, call_next):
        import time as _time
        correlation_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))
        start = _time.time()
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["X-Response-Time"] = f"{(_time.time() - start) * 1000:.2f}ms"
        return response

    return test_app


def _make_session(**overrides) -> OnboardingSession:
    defaults = {
        "id": uuid.uuid4(),
        "employee_id": "EMP001",
        "email": "alice@example.com",
        "role": "engineer",
        "business_unit": "cloud",
        "team": "platform",
        "status": SessionState.INITIATED.value,
        "dry_run": False,
        "correlation_id": uuid.uuid4(),
        "started_at": datetime.utcnow(),
        "completed_at": None,
        "created_by": "admin",
    }
    defaults.update(overrides)
    return OnboardingSession(**defaults)


@pytest.fixture
def mock_session_manager():
    mgr = MagicMock()
    mgr.create_or_resume = AsyncMock()
    mgr.get = AsyncMock(return_value=None)
    return mgr


@pytest.fixture
def client(mock_session_manager):
    test_app = _build_test_app()
    test_app.dependency_overrides[deps.get_session_manager] = lambda: mock_session_manager
    with TestClient(test_app, raise_server_exceptions=False) as c:
        yield c
    test_app.dependency_overrides.clear()


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"


def test_metrics_endpoint(client):
    resp = client.get("/metrics")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "version" in data


def test_create_session(client, mock_session_manager):
    session = _make_session()
    mock_session_manager.create_or_resume = AsyncMock(return_value=session)

    resp = client.post("/api/sessions", json={
        "employee_id": "EMP001",
        "email": "alice@example.com",
        "role": "engineer",
        "business_unit": "cloud",
        "team": "platform",
        "created_by": "admin",
    })

    assert resp.status_code == 201
    data = resp.json()
    assert data["employee_id"] == "EMP001"
    assert data["status"] == "INITIATED"
    assert data["id"] == str(session.id)
    mock_session_manager.create_or_resume.assert_called_once()


def test_create_session_with_dry_run(client, mock_session_manager):
    session = _make_session(dry_run=True)
    mock_session_manager.create_or_resume = AsyncMock(return_value=session)

    resp = client.post("/api/sessions", json={
        "employee_id": "EMP001",
        "email": "alice@example.com",
        "role": "engineer",
        "business_unit": "cloud",
        "created_by": "admin",
        "dry_run": True,
    })

    assert resp.status_code == 201
    data = resp.json()
    assert data["dry_run"] is True


def test_get_session(client, mock_session_manager):
    session = _make_session()
    mock_session_manager.get = AsyncMock(return_value=session)

    resp = client.get(f"/api/sessions/{session.id}")

    assert resp.status_code == 200
    data = resp.json()
    assert data["employee_id"] == "EMP001"
    assert data["id"] == str(session.id)


def test_get_session_not_found(client, mock_session_manager):
    mock_session_manager.get = AsyncMock(return_value=None)
    fake_id = uuid.uuid4()

    resp = client.get(f"/api/sessions/{fake_id}")

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Session not found"


def test_create_session_missing_required_fields(client):
    resp = client.post("/api/sessions", json={
        "employee_id": "EMP001",
    })
    assert resp.status_code == 422


def test_correlation_id_header_returned(client):
    resp = client.get("/health")
    assert "x-correlation-id" in resp.headers
    assert "x-response-time" in resp.headers


def test_root_redirects_to_docs(client):
    resp = client.get("/", follow_redirects=False)
    assert resp.status_code == 307
    assert "/docs" in resp.headers["location"]
