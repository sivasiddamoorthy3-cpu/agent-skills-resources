"""Push notification sender for browser Web Push (T044/T045).

Sends VAPID-authenticated push notifications to registered browser subscriptions.
Uses pywebpush library. Fire-and-forget: failures logged but never block core flow.
"""
from __future__ import annotations

import json
import logging
from typing import Optional

from src.events.config import get_realtime_settings
from src.events.models import EventType, OnboardingEvent

logger = logging.getLogger(__name__)

# Human-readable titles for event types
_EVENT_TITLES: dict[str, str] = {
    EventType.STATE_CHANGE.value: "Onboarding Update",
    EventType.TASK_COMPLETED.value: "Task Completed",
    EventType.TASK_FAILED.value: "Task Failed",
    EventType.APPROVAL_REQUEST.value: "Approval Needed",
    EventType.APPROVAL_DECISION.value: "Approval Decision",
    EventType.CHECKLIST_UPDATE.value: "Checklist Updated",
    EventType.AUDIT_ENTRY.value: "Audit Entry",
    EventType.HEALTH_CHANGE.value: "System Alert",
}


def _build_push_body(event: OnboardingEvent) -> dict:
    """Build the JSON payload for the push notification."""
    title = _EVENT_TITLES.get(event.type.value, "Onboarding Notification")
    body = _describe_event(event)
    return {
        "title": title,
        "body": body,
        "tag": f"{event.type.value}:{event.session_id}",
        "data": {
            "type": event.type.value,
            "session_id": str(event.session_id) if event.session_id else None,
            "url": f"/sessions/{event.session_id}" if event.session_id else "/",
        },
    }


def _describe_event(event: OnboardingEvent) -> str:
    """Generate human-readable description of an event."""
    payload = event.payload or {}

    if event.type == EventType.STATE_CHANGE:
        from_s = payload.get("from_state", "?")
        to_s = payload.get("to_state", "?")
        return f"Status changed from {from_s} to {to_s}"

    if event.type == EventType.TASK_COMPLETED:
        task_type = payload.get("task_type", "task")
        return f"Provisioning task completed: {task_type}"

    if event.type == EventType.TASK_FAILED:
        task_type = payload.get("task_type", "task")
        error = payload.get("error", "unknown error")
        return f"Task failed: {task_type} - {error}"

    if event.type == EventType.APPROVAL_REQUEST:
        resource = payload.get("resource_id", "resource")
        return f"Approval requested for {resource}"

    if event.type == EventType.APPROVAL_DECISION:
        decision = payload.get("decision", "?")
        return f"Approval {decision}"

    if event.type == EventType.CHECKLIST_UPDATE:
        item = payload.get("item_name", "item")
        status = payload.get("status", "updated")
        return f"Checklist: {item} - {status}"

    return "Onboarding status update"


async def send_push_notification(
    endpoint: str,
    p256dh_key: str,
    auth_key: str,
    event: OnboardingEvent,
) -> bool:
    """Send a single Web Push notification.

    Returns True on success, False on failure. Never raises.
    """
    settings = get_realtime_settings()
    if not settings.vapid_private_key or not settings.vapid_public_key:
        logger.debug("VAPID keys not configured; skipping push notification")
        return False

    try:
        from pywebpush import webpush, WebPushException

        subscription_info = {
            "endpoint": endpoint,
            "keys": {
                "p256dh": p256dh_key,
                "auth": auth_key,
            },
        }

        push_body = _build_push_body(event)

        webpush(
            subscription_info=subscription_info,
            data=json.dumps(push_body),
            vapid_private_key=settings.vapid_private_key,
            vapid_claims={
                "sub": f"mailto:{settings.vapid_contact_email}",
            },
        )
        logger.debug("Push notification sent to %s", endpoint[:50])
        return True

    except Exception as exc:
        # WebPushException with 410 means subscription expired
        status_code = getattr(exc, "response", None)
        if status_code and hasattr(status_code, "status_code") and status_code.status_code == 410:
            logger.info("Push subscription expired (410): %s", endpoint[:50])
        else:
            logger.warning("Failed to send push notification: %s", exc)
        return False


async def send_push_to_user(
    user_id: str,
    event: OnboardingEvent,
    push_repo: object,
    pref_repo: object,
) -> int:
    """Send push notification to all active subscriptions for a user.

    Checks user preferences first. Returns count of successful sends.
    """
    try:
        # Check user preferences
        pref = await pref_repo.get_or_create(user_id)
        if not pref.push_enabled or pref.push_declined:
            logger.debug("Push disabled for user %s", user_id)
            return 0

        # Get active subscriptions
        subscriptions = await push_repo.get_by_user(user_id, active_only=True)
        if not subscriptions:
            logger.debug("No active push subscriptions for user %s", user_id)
            return 0

        success_count = 0
        for sub in subscriptions:
            ok = await send_push_notification(
                endpoint=sub.endpoint,
                p256dh_key=sub.p256dh_key,
                auth_key=sub.auth_key,
                event=event,
            )
            if ok:
                success_count += 1
            else:
                # Deactivate expired subscriptions
                try:
                    await push_repo.deactivate(sub.endpoint)
                except Exception:
                    pass

        return success_count

    except Exception as exc:
        logger.warning("Failed to send push notifications for user %s: %s", user_id, exc)
        return 0
