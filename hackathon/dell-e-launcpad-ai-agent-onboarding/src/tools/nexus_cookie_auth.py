"""
Nexus cookie-based authentication.

Dell's Okta SSO uses federated corporate identity (ADFS/Azure AD) which
cannot be automated headlessly. This module provides two workflows:

1. **Interactive login** — Opens a *real* (headed) Chromium window so
   the user can complete SSO manually. Cookies are saved to disk and
   reused for subsequent API calls.

2. **Cookie reuse** — Reads saved cookies, attaches them to httpx
   requests so the NexusBrowserTool can operate without re-login.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from pathlib import Path

logger = logging.getLogger(__name__)

COOKIE_FILE = Path(__file__).resolve().parent.parent.parent / ".nexus_cookies.json"
NEXUS_URL = os.getenv(
    "NEXUS_API_URL",
    "https://nexus.cec.delllabs.net/infrastructure/infrastructure-management",
)


async def interactive_login() -> list[dict]:
    """Open a real browser window for the user to complete SSO.
    
    Returns the cookies after successful login.
    Saves them to COOKIE_FILE for reuse.
    """
    from playwright.async_api import async_playwright

    print("=" * 60)
    print("🔑 Nexus Interactive Login")
    print("=" * 60)
    print()
    print("A browser window will open. Please:")
    print("  1. Complete the Dell Okta SSO login")
    print("  2. Wait until you see the Nexus dashboard")
    print("  3. The browser will close automatically")
    print()

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=False,  # HEADED — user sees the window
            args=["--no-sandbox", "--ignore-certificate-errors"],
        )
        context = await browser.new_context(ignore_https_errors=True)
        page = await context.new_page()

        await page.goto(NEXUS_URL, wait_until="domcontentloaded", timeout=30_000)

        # Wait for the user to complete SSO and land on the Nexus dashboard
        # Poll until the URL contains infrastructure-management AND the page
        # has real content (not just the login page)
        print("⏳ Waiting for you to complete login …")
        for i in range(120):  # up to 2 minutes
            url = page.url
            body = (await page.inner_text("body")).strip()
            # After SSO the SPA will show "Catalog" or similar nav items
            if "infrastructure-management" in url and "Catalog" in body:
                print("✅ Login successful!")
                break
            await asyncio.sleep(1)
        else:
            print("❌ Timed out waiting for login (2 minutes)")
            await browser.close()
            return []

        # Grab cookies
        cookies = await context.cookies()
        await browser.close()

        # Save to file
        _save_cookies(cookies)
        print(f"💾 Cookies saved to {COOKIE_FILE}")
        print(f"   ({len(cookies)} cookies captured)")
        return cookies


def _save_cookies(cookies: list[dict]) -> None:
    """Persist cookies to disk."""
    serializable = []
    for c in cookies:
        serializable.append({
            "name": c["name"],
            "value": c["value"],
            "domain": c["domain"],
            "path": c["path"],
            "secure": c.get("secure", False),
            "httpOnly": c.get("httpOnly", False),
            "sameSite": c.get("sameSite", "Lax"),
            "expires": c.get("expires", -1),
        })
    COOKIE_FILE.write_text(json.dumps(serializable, indent=2))


def load_cookies() -> list[dict]:
    """Load saved cookies from disk. Returns empty list if none."""
    if not COOKIE_FILE.exists():
        return []
    try:
        cookies = json.loads(COOKIE_FILE.read_text())
        # Check if cookies are expired
        now = time.time()
        valid = [c for c in cookies if c.get("expires", -1) == -1 or c["expires"] > now]
        if len(valid) < len(cookies):
            logger.info("Dropped %d expired cookies", len(cookies) - len(valid))
        return valid
    except Exception as exc:
        logger.warning("Failed to load cookies: %s", exc)
        return []


def cookies_available() -> bool:
    """Check if we have saved cookies."""
    return bool(load_cookies())


def cookies_as_header(cookies: list[dict]) -> str:
    """Convert cookie list to a Cookie header string."""
    return "; ".join(f"{c['name']}={c['value']}" for c in cookies)
