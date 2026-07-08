"""Email notification API routes (Feature 004).

Endpoints added incrementally:
  Phase 2: Router scaffold
  Phase 3/US1: GET/POST /api/approvals/{request_id}/action (T020)
  Phase 6/US4: GET/POST /api/email/preferences, POST /api/email/unsubscribe (T037, T038)
  Phase 7: GET /api/email/metrics (T041)
"""
from __future__ import annotations

import html as html_mod
import os
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse

from src.api.deps import (
    get_approval_manager,
    get_approval_repo,
    get_email_repo,
    get_email_service,
    get_notification_pref_repo,
)
from src.approval.manager import ApprovalManager
from src.db.repository import ApprovalRepository, EmailRepository, NotificationPreferenceRepository
from src.email.tokens import TokenExpiredError, TokenInvalidError

router = APIRouter(tags=["email"])


# ── US1: One-Click Email Action Links ────────────────────────────


@router.get("/approvals/{request_id}/action")
async def email_action_get(
    request_id: uuid.UUID,
    token: str = Query(...),
    action: str = Query(...),
    approval_repo: ApprovalRepository = Depends(get_approval_repo),
    approval_manager: ApprovalManager = Depends(get_approval_manager),
):
    """Process a one-click approval/rejection from an email action link (GET).

    The signed token (24h expiry) encodes approver identity and request context.
    No JWT authentication required — the token serves as proof of identity.
    """
    email_service = get_email_service()
    token_manager = email_service._token_manager

    # Validate action
    if action not in ("approve", "reject"):
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {"code": "INVALID_ACTION", "message": "action must be 'approve' or 'reject'"},
        })

    # Verify signed token
    try:
        payload = token_manager.verify_token(token)
    except TokenExpiredError:
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {
                "code": "TOKEN_EXPIRED",
                "message": "This action link has expired. Please log in to the portal to complete this action.",
            },
        })
    except TokenInvalidError:
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {"code": "TOKEN_INVALID", "message": "This action link is invalid."},
        })

    # Check approval request exists and is still pending
    approval = await approval_repo.get_by_id(request_id)
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found")

    if approval.status != "pending":
        return JSONResponse(status_code=409, content={
            "status": "error",
            "error": {
                "code": "ALREADY_DECIDED",
                "message": "This approval request has already been resolved.",
                "details": {
                    "current_status": approval.status,
                    "decided_at": approval.decided_at.isoformat() if approval.decided_at else None,
                },
            },
        })

    approver_email = payload.get("approver_email", "")

    if action == "approve":
        # Process approve immediately
        session_id = approval.session_id or uuid.uuid4()
        correlation_id = uuid.uuid4()
        await approval_manager.approve(
            request_id=request_id,
            session_id=session_id,
            correlation_id=correlation_id,
            actor=approver_email,
        )
        # Return HTML confirmation
        return HTMLResponse(content=_render_confirmation_html(
            action="approved",
            request_id=str(request_id),
            resource=f"{approval.resource_type} / {approval.resource_id}",
        ))

    # action == "reject" → render rejection form
    return HTMLResponse(content=_render_rejection_form_html(
        request_id=str(request_id),
        token=token,
        resource=f"{approval.resource_type} / {approval.resource_id}",
        approver=approver_email,
    ))


@router.post("/approvals/{request_id}/action")
async def email_action_post(
    request_id: uuid.UUID,
    token: str = Form(None),
    action: str = Form(None),
    rejection_reason: str = Form(None),
    approval_repo: ApprovalRepository = Depends(get_approval_repo),
    approval_manager: ApprovalManager = Depends(get_approval_manager),
):
    """Submit a rejection with a reason (from the rejection form rendered by GET)."""
    email_service = get_email_service()
    token_manager = email_service._token_manager

    if not token:
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {"code": "TOKEN_INVALID", "message": "Missing token."},
        })

    # Verify signed token
    try:
        payload = token_manager.verify_token(token)
    except TokenExpiredError:
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {
                "code": "TOKEN_EXPIRED",
                "message": "This action link has expired. Please log in to the portal to complete this action.",
            },
        })
    except TokenInvalidError:
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {"code": "TOKEN_INVALID", "message": "This action link is invalid."},
        })

    if action != "reject":
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {"code": "INVALID_ACTION", "message": "POST action must be 'reject'."},
        })

    if not rejection_reason or not rejection_reason.strip():
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {"code": "MISSING_REASON", "message": "rejection_reason is required."},
        })

    if len(rejection_reason) > 2000:
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {"code": "MISSING_REASON", "message": "rejection_reason must be 2000 characters or less."},
        })

    # Check approval still pending
    approval = await approval_repo.get_by_id(request_id)
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found")

    if approval.status != "pending":
        return JSONResponse(status_code=409, content={
            "status": "error",
            "error": {
                "code": "ALREADY_DECIDED",
                "message": "This approval request has already been resolved.",
                "details": {"current_status": approval.status},
            },
        })

    approver_email = payload.get("approver_email", "")
    session_id = approval.session_id or uuid.uuid4()
    correlation_id = uuid.uuid4()

    await approval_manager.reject(
        request_id=request_id,
        session_id=session_id,
        correlation_id=correlation_id,
        actor=approver_email,
        note=rejection_reason.strip(),
    )

    return JSONResponse(content={
        "status": "success",
        "data": {
            "request_id": str(request_id),
            "action": "reject",
            "rejection_reason": rejection_reason.strip(),
            "decided_at": approval.decided_at.isoformat() if approval.decided_at else None,
        },
    })


# ── US4: Email Preferences & Unsubscribe ─────────────────────────

VALID_EVENT_TYPE_KEYS = {
    "approval_request", "escalation", "approval_decision",
    "status_update", "onboarding_summary",
}


@router.get("/email/preferences")
async def get_email_preferences(
    user_id: str = Query(..., description="User email address"),
    pref_repo: NotificationPreferenceRepository = Depends(get_notification_pref_repo),
):
    """Get email notification preferences for a user."""
    pref = await pref_repo.get_or_create(user_id)
    return JSONResponse(content={
        "status": "success",
        "data": {
            "user_id": pref.user_id,
            "email_enabled": pref.email_enabled,
            "email_declined": pref.email_declined,
            "email_event_types": pref.email_event_types,
            "digest_enabled": pref.email_digest_enabled,
            "digest_interval_minutes": pref.email_digest_interval_minutes,
            "updated_at": pref.updated_at.isoformat() if pref.updated_at else None,
        },
    })


@router.post("/email/preferences")
async def update_email_preferences(
    request: Request,
    pref_repo: NotificationPreferenceRepository = Depends(get_notification_pref_repo),
):
    """Update email notification preferences."""
    body = await request.json()

    user_id = body.get("user_id")
    if not user_id:
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {"code": "MISSING_USER_ID", "message": "user_id is required."},
        })

    # Validate event types
    event_types = body.get("email_event_types")
    if event_types is not None:
        invalid_keys = set(event_types.keys()) - VALID_EVENT_TYPE_KEYS
        if invalid_keys:
            return JSONResponse(status_code=400, content={
                "status": "error",
                "error": {
                    "code": "INVALID_EVENT_TYPE",
                    "message": f"Unrecognized event types: {', '.join(sorted(invalid_keys))}",
                },
            })

    # Validate digest interval
    digest_interval = body.get("digest_interval_minutes")
    if digest_interval is not None and (digest_interval < 15 or digest_interval > 1440):
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {
                "code": "INVALID_DIGEST_INTERVAL",
                "message": "digest_interval_minutes must be between 15 and 1440.",
            },
        })

    pref = await pref_repo.update(
        user_id=user_id,
        email_enabled=body.get("email_enabled"),
        email_event_types=event_types,
        email_digest_enabled=body.get("digest_enabled"),
        email_digest_interval_minutes=digest_interval,
    )

    return JSONResponse(content={
        "status": "success",
        "data": {
            "user_id": pref.user_id,
            "email_enabled": pref.email_enabled,
            "email_event_types": pref.email_event_types,
            "digest_enabled": pref.email_digest_enabled,
            "digest_interval_minutes": pref.email_digest_interval_minutes,
            "updated_at": pref.updated_at.isoformat() if pref.updated_at else None,
        },
    })


@router.post("/email/unsubscribe")
async def email_unsubscribe(
    token: str = Query(...),
    pref_repo: NotificationPreferenceRepository = Depends(get_notification_pref_repo),
):
    """Unsubscribe from email notifications via signed token link."""
    email_service = get_email_service()
    token_manager = email_service._token_manager

    try:
        payload = token_manager.verify_token(token)
    except TokenExpiredError:
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {"code": "TOKEN_EXPIRED", "message": "The unsubscribe link has expired."},
        })
    except TokenInvalidError:
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {"code": "TOKEN_INVALID", "message": "The unsubscribe link is invalid."},
        })

    email = payload.get("email", "")
    if not email:
        return JSONResponse(status_code=400, content={
            "status": "error",
            "error": {"code": "TOKEN_INVALID", "message": "Token missing email."},
        })

    await pref_repo.update(
        user_id=email,
        email_enabled=False,
        email_declined=True,
    )

    return JSONResponse(content={
        "status": "success",
        "data": {
            "email_enabled": False,
            "message": "You have been unsubscribed from email notifications.",
        },
    })


# ── Phase 7: Admin Metrics ───────────────────────────────────────


def _decode_jwt(token: str) -> dict:
    """Decode JWT claims. Returns dict with at least 'sub' and 'role'.

    Returns empty dict on failure so callers reject the request.
    """
    try:
        from jose import jwt as jose_jwt
        import logging as _logging

        secret = os.getenv("APP_SECRET_KEY", "")
        if not secret:
            _logging.getLogger(__name__).warning("APP_SECRET_KEY not set; JWT decode skipped")
            return {}
        return jose_jwt.decode(token, secret, algorithms=["HS256"])
    except Exception:
        return {}


@router.get("/email/metrics")
async def get_email_metrics(
    request: Request,
    email_repo: EmailRepository = Depends(get_email_repo),
):
    """Admin-only endpoint: aggregate email delivery metrics (last 24h)."""
    # JWT auth + admin role check
    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        return JSONResponse(status_code=401, content={
            "status": "error",
            "error": {"code": "UNAUTHORIZED", "message": "Missing or invalid authorization header."},
        })

    claims = _decode_jwt(auth_header.removeprefix("Bearer ").strip())
    if not claims:
        return JSONResponse(status_code=401, content={
            "status": "error",
            "error": {"code": "UNAUTHORIZED", "message": "Invalid or expired JWT."},
        })
    if claims.get("role") != "admin":
        return JSONResponse(status_code=403, content={
            "status": "error",
            "error": {"code": "FORBIDDEN", "message": "Admin role required."},
        })

    # Gather metrics
    status_counts = await email_repo.count_by_status_24h()
    total_sent = status_counts.get("sent", 0)
    total_failed = status_counts.get("failed", 0)
    total_bounced = status_counts.get("bounced", 0)
    total_queued = await email_repo.count_queued()
    total_digest_pending = await email_repo.count_digest_pending()
    total_suppressed = await email_repo.count_suppressed_24h()
    avg_delivery_ms = await email_repo.avg_delivery_time_24h()

    denominator = total_sent + total_failed + total_bounced
    delivery_rate = round(total_sent / denominator * 100, 1) if denominator > 0 else 100.0

    # Circuit breaker status
    try:
        email_service = get_email_service()
        cb_status = email_service._sender.circuit_breaker_state
    except Exception:
        cb_status = "unknown"

    return JSONResponse(content={
        "status": "success",
        "data": {
            "total_sent_24h": total_sent,
            "total_failed_24h": total_failed,
            "total_bounced_24h": total_bounced,
            "total_suppressed_24h": total_suppressed,
            "total_queued": total_queued,
            "total_digest_pending": total_digest_pending,
            "delivery_rate_percent": delivery_rate,
            "avg_delivery_time_ms": avg_delivery_ms,
            "circuit_breaker_status": cb_status,
        },
    })


# ── HTML Helpers ─────────────────────────────────────────────────


def _render_confirmation_html(action: str, request_id: str, resource: str) -> str:
    color = "#28a745" if action == "approved" else "#dc3545"
    label = "Approved" if action == "approved" else "Rejected"
    safe_request_id = html_mod.escape(request_id)
    safe_resource = html_mod.escape(resource)
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Action Confirmed - LaunchPad</title></head>
<body style="margin:0;padding:40px;background:#f4f4f7;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;text-align:center;">
<div style="max-width:500px;margin:0 auto;background:#fff;border-radius:8px;padding:40px;box-shadow:0 2px 4px rgba(0,0,0,0.1);">
  <div style="width:64px;height:64px;border-radius:50%;background:{color};margin:0 auto 20px;line-height:64px;color:#fff;font-size:28px;">&#10003;</div>
  <h1 style="color:#333;margin:0 0 12px;">Request {label}</h1>
  <p style="color:#666;margin:0 0 8px;">Request ID: <code>{safe_request_id}</code></p>
  <p style="color:#666;margin:0 0 24px;">Resource: {safe_resource}</p>
  <p style="color:#999;font-size:13px;">You may close this window.</p>
</div>
</body>
</html>"""


def _render_rejection_form_html(request_id: str, token: str, resource: str, approver: str) -> str:
    safe_request_id = html_mod.escape(request_id)
    safe_token = html_mod.escape(token)
    safe_resource = html_mod.escape(resource)
    safe_approver = html_mod.escape(approver)
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Reject Request - LaunchPad</title></head>
<body style="margin:0;padding:40px;background:#f4f4f7;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
<div style="max-width:500px;margin:0 auto;background:#fff;border-radius:8px;padding:40px;box-shadow:0 2px 4px rgba(0,0,0,0.1);">
  <h1 style="color:#333;margin:0 0 8px;">Reject Request</h1>
  <p style="color:#666;margin:0 0 4px;">Resource: <strong>{safe_resource}</strong></p>
  <p style="color:#666;margin:0 0 20px;">Request ID: <code>{safe_request_id}</code></p>
  <form method="post" action="/api/approvals/{safe_request_id}/action">
    <input type="hidden" name="token" value="{safe_token}">
    <input type="hidden" name="action" value="reject">
    <label for="rejection_reason" style="display:block;font-weight:600;margin-bottom:8px;color:#333;">Rejection Reason</label>
    <textarea id="rejection_reason" name="rejection_reason" rows="4" maxlength="2000" required
      style="width:100%;padding:12px;border:1px solid #ddd;border-radius:4px;font-size:14px;resize:vertical;box-sizing:border-box;"
      placeholder="Please provide a reason for rejecting this request..."></textarea>
    <button type="submit"
      style="margin-top:16px;width:100%;padding:12px;background:#dc3545;color:#fff;border:none;border-radius:4px;font-size:16px;font-weight:600;cursor:pointer;">
      Submit Rejection
    </button>
  </form>
</div>
</body>
</html>"""
