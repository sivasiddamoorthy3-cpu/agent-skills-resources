
# tools/teams_alert_tool.py
#!/usr/bin/env python3
from __future__ import annotations

"""
CrewAI tool for sending alerts to a Microsoft Teams Incoming Webhook.

- Uses only Python stdlib
- Accepts explicit webhook_url or falls back to env var DCM_TEAMS_WEBHOOK
"""

import json
import os
import sys
import urllib.request
import urllib.error
from typing import Optional

try:
    # CrewAI tool decorator
    from crewai.tools import tool
except ImportError:
    # Fallback if crewai_tools isn't available during linting, etc.
    def tool(name=None):
        def _wrap(func):
            return func
        return _wrap


def _build_message(title: Optional[str], text: str, details: Optional[str]) -> dict:
    # Teams supports simple markdown in the 'text' field
    parts = []
    if title:
        parts.append(f"**{title}**")
    parts.append(text)
    if details:
        parts.append("---")
        parts.append("```")
        parts.append(details)
        parts.append("```")
    return {"text": "\n\n".join(parts)}


def send_teams_alert(
    webhook_url: Optional[str],
    text: str,
    title: Optional[str] = None,
    details: Optional[str] = None
) -> bool:
    """
    Send an alert to a Microsoft Teams incoming webhook.

    Returns:
        True on any HTTP 2xx response, False otherwise.
    """
    url = webhook_url or os.environ.get("DCM_TEAMS_WEBHOOK")
    if not url:
        raise ValueError("No Teams webhook URL configured. Set DCM_TEAMS_WEBHOOK or pass webhook_url.")

    payload = _build_message(title, text, details)
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            status = resp.getcode()
            return 200 <= status < 300
    except urllib.error.HTTPError as he:
        print(f"Teams webhook HTTPError: {he.code} - {he.reason}", file=sys.stderr)
        try:
            body = he.read().decode(errors="ignore")
            if body:
                print("Response body:", body, file=sys.stderr)
        except Exception:
            pass
        return False
    except Exception as exc:
        print(f"Failed to send Teams webhook: {exc}", file=sys.stderr)
        return False



class TeamsTools:
    @tool("teams_webhook_alert")
    def teams_webhook_alert(
        text: str,
        title: str = "",
        details: str = "",
        webhook_url: str = "",
    ) -> str:
        """
        Send an alert message to a Microsoft Teams channel via Incoming Webhook.

        Args:
            text: Short text describing the alert.
            title: Optional title.
            details: Optional longer details (e.g., traceback).
            webhook_url: Optional explicit webhook URL. If empty, uses env var DCM_TEAMS_WEBHOOK.

        Returns:
            "Sent" on success, otherwise "Failed: <reason>".
        """
        try:
            ok = send_teams_alert(
                webhook_url=os.environ.get("DCM_TEAMS_WEBHOOK"),
                text=text,
                title=title or None,
                details=details or None,
            )
            return "Sent" if ok else "Failed: non-2xx response from Teams webhook"
        except Exception as e:
            return f"Failed: {e}"

