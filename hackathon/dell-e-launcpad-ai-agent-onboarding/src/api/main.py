from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager

_start_time = time.monotonic()
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

# Load environment variables from .env file
load_dotenv()

logger = logging.getLogger(__name__)

from src.api.routes import approvals, audit, checklist, entitlements, sessions
from src.api.routes.email import router as email_router
from src.api.routes.realtime import router as realtime_router
from src.api.routes.service_catalog import router as service_catalog_router
from src.api.routes.ssh_terminal import router as ssh_terminal_router
from src.api.schemas import HealthResponse


def _ensure_playwright_browsers() -> None:
    """Auto-install Playwright Chromium browser if not already present.

    ``pip install playwright`` only installs the Python bindings — the
    actual browser binaries require a separate ``playwright install``
    step.  This check runs once at server startup so users never hit
    the confusing "Executable doesn't exist" error at runtime.
    """
    try:
        import subprocess
        import shutil

        # Quick check: does the playwright CLI exist?
        pw_bin = shutil.which("playwright")
        if not pw_bin:
            logger.info("Playwright CLI not found on PATH — skipping browser check")
            return

        # Ask Playwright where Chromium should be
        try:
            from playwright._impl._driver import compute_driver_executable
            driver = compute_driver_executable()
        except Exception:
            driver = None

        # Check if the Chromium binary already exists
        import glob
        cache_dir = os.path.expanduser("~/.cache/ms-playwright")
        chromium_dirs = glob.glob(os.path.join(cache_dir, "chromium-*"))
        if chromium_dirs:
            # Verify the actual binary exists inside the dir
            for d in chromium_dirs:
                chrome_bin = os.path.join(d, "chrome-linux64", "chrome")
                if os.path.isfile(chrome_bin):
                    logger.info("Playwright Chromium found: %s", chrome_bin)
                    return

        # Browser not found — install it
        logger.warning("Playwright Chromium browser not found — installing automatically...")
        result = subprocess.run(
            ["playwright", "install", "chromium"],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if result.returncode == 0:
            logger.info("Playwright Chromium installed successfully")
        else:
            logger.error(
                "Playwright Chromium install failed (exit %d): %s",
                result.returncode, result.stderr[:500],
            )

        # Also try to install OS-level deps (may need root)
        result2 = subprocess.run(
            ["playwright", "install-deps", "chromium"],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if result2.returncode == 0:
            logger.info("Playwright OS dependencies installed")
        else:
            logger.debug(
                "Playwright install-deps returned %d (may need root): %s",
                result2.returncode, result2.stderr[:200],
            )

    except Exception as exc:
        logger.warning("Playwright browser auto-install check failed: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure Playwright Chromium browser is installed before any request
    _ensure_playwright_browsers()

    from src.api.deps import get_db, set_email_service, set_event_bus
    from src.events import ConnectionManager, ConnectionMetrics, EventBus, SubscriptionManager

    db = await get_db()

    # Initialize real-time event infrastructure
    event_bus = EventBus()
    app.state.event_bus = event_bus
    app.state.connection_manager = ConnectionManager()
    app.state.subscription_manager = SubscriptionManager()
    app.state.connection_metrics = ConnectionMetrics()

    # Make event bus available via dependency injection
    set_event_bus(event_bus)

    # Feature 004: Initialize email notification system
    from src.db.repository import (
        ApprovalRepository,
        AuditRepository,
        EmailRepository,
        NotificationPreferenceRepository,
    )
    from src.email.config import EmailSettings
    from src.email.queue import EmailQueue
    from src.email.sender import AsyncSMTPSender
    from src.email.service import EmailNotificationService
    from src.email.templates import EmailTemplateRenderer
    from src.email.tokens import SignedTokenManager

    email_settings = EmailSettings()
    email_repo = EmailRepository(db)
    pref_repo = NotificationPreferenceRepository(db)
    approval_repo = ApprovalRepository(db)
    audit_repo = AuditRepository(db)
    sender = AsyncSMTPSender(email_settings)
    renderer = EmailTemplateRenderer()
    token_manager = SignedTokenManager(
        secret=email_settings.email_action_token_secret,
        max_age=email_settings.email_action_token_max_age,
    )

    email_service = EmailNotificationService(
        settings=email_settings,
        email_repo=email_repo,
        pref_repo=pref_repo,
        approval_repo=approval_repo,
        audit_repo=audit_repo,
        sender=sender,
        queue=None,  # set after queue creation
        renderer=renderer,
        token_manager=token_manager,
        portal_url=os.getenv("PORTAL_URL", "http://localhost:3000"),
    )

    email_queue = EmailQueue(
        send_callback=email_service.process_queued_email,
        rate_limit=email_settings.email_rate_limit_per_second,
    )
    email_service._queue = email_queue

    await email_queue.start()
    set_email_service(email_service)
    app.state.email_service = email_service
    app.state.email_queue = email_queue

    # Subscribe email service to event bus
    event_bus.add_delivery_callback(email_service.handle_event)

    yield

    # Shutdown
    await email_queue.stop()
    await event_bus.cleanup()
    await db.disconnect()


app = FastAPI(
    title="LaunchPad AI Agent for Onboarding",
    description="AI-powered employee onboarding automation with multi-agent orchestration",
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_correlation_id(request: Request, call_next):
    import uuid
    correlation_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))
    start = time.time()
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = correlation_id
    response.headers["X-Response-Time"] = f"{(time.time() - start) * 1000:.2f}ms"
    return response


app.include_router(sessions.router, prefix="/api")
app.include_router(approvals.router, prefix="/api")
app.include_router(checklist.router, prefix="/api")
app.include_router(entitlements.router, prefix="/api")
app.include_router(audit.router, prefix="/api")
app.include_router(email_router, prefix="/api")
app.include_router(realtime_router)
app.include_router(service_catalog_router, prefix="/api")
app.include_router(ssh_terminal_router)


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    """Redirect to API documentation"""
    return RedirectResponse(url="/docs")


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        components={
            "api": "ok",
            "database": "ok",
        },
    )


@app.get("/ready", tags=["health"])
async def ready() -> dict[str, str]:
    try:
        from src.api.deps import get_db
        db = await get_db()
        await db.pool.fetchval("SELECT 1")
        return {"status": "ready"}
    except Exception as exc:
        return JSONResponse(status_code=503, content={"status": "not_ready", "error": str(exc)})


@app.get("/api/config", tags=["config"])
async def get_public_config() -> dict[str, Any]:
    """Return public-safe configuration for the frontend (URLs, org names)."""
    return {
        "github_url": os.getenv("GITHUB_API_URL", "https://github.com"),
        "github_org": os.getenv("GITHUB_ORG", "DCM"),
        "nexus_url": os.getenv("NEXUS_API_URL", "https://nexus.cec.delllabs.net").rsplit("/infrastructure", 1)[0],
        "nexus_backoffice_url": os.getenv("NEXUS_BACKOFFICE_URL", ""),
        "teams_webhook_url": os.getenv("TEAMS_WEBHOOK_URL", ""),
        "iam_url": os.getenv("IAM_API_URL", "https://sso.dell.com"),
        "jira_url": os.getenv("JIRA_URL", "https://jira.dell.com"),
        "confluence_url": os.getenv("CONFLUENCE_URL", "https://confluence.dell.com"),
        "servicenow_url": os.getenv("SERVICENOW_URL", "https://emcesm.service-now.com"),
        "app_env": os.getenv("APP_ENV", "development"),
    }


@app.get("/metrics", tags=["health"])
async def metrics() -> dict[str, Any]:
    return {
        "status": "ok",
        "uptime_seconds": round(time.monotonic() - _start_time, 2),
        "version": "1.0.0",
    }
