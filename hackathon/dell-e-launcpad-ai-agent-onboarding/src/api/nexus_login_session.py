"""Nexus Okta SSO login session manager.

Drives a headless Playwright browser through the Dell Okta SSO flow
to obtain a Backstage bearer token for the Cloudify API.

Flow:
  1. Navigate to Nexus portal → click Sign In
  2. Okta Hop 1 (dell-ee.okta.com): enter email → Next
  3. Okta Hop 2 (myaccess.dell.com): email pre-filled → Next → password → Verify
  4. MFA: Microsoft Authenticator number-matching (user approves on phone)
  5. Redirect back to Nexus → intercept bearer token from /api/cloudify/ requests
  6. Save token to .env and os.environ
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

SCREENSHOT_DIR = os.getenv(
    "NEXUS_SCREENSHOT_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tmp"),
)


def _check_playwright_chromium() -> None:
    """Raise a clear error if the Playwright Chromium binary is missing."""
    import glob

    cache_dir = os.path.expanduser("~/.cache/ms-playwright")
    chromium_dirs = glob.glob(os.path.join(cache_dir, "chromium-*"))
    for d in chromium_dirs:
        chrome_bin = os.path.join(d, "chrome-linux64", "chrome")
        if os.path.isfile(chrome_bin):
            return  # Found — all good
    raise RuntimeError(
        "Playwright Chromium browser is not installed. "
        "Run 'playwright install chromium' (or 'npx playwright install chromium') "
        "and restart the server."
    )


# ── Login session state ─────────────────────────────────────────── #


@dataclass
class LoginSession:
    """Tracks a single SSO login attempt."""

    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    username: str = ""
    status: str = "starting"  # starting | okta_hop1 | okta_hop2 | password | mfa_required | redirecting | extracting | success | error
    mfa_number: str = ""  # 2-digit Authenticator number to display
    mfa_type: str = ""  # "authenticator" | "totp" | ""
    token: str = ""
    error_message: str = ""
    created_at: float = field(default_factory=time.time)
    _task: asyncio.Task | None = field(default=None, repr=False)


# In-memory store of active login sessions (keyed by session_id)
_sessions: dict[str, LoginSession] = {}


def get_session(session_id: str) -> LoginSession | None:
    return _sessions.get(session_id)


def cleanup_old_sessions(max_age: int = 600) -> None:
    """Remove sessions older than max_age seconds."""
    cutoff = time.time() - max_age
    stale = [sid for sid, s in _sessions.items() if s.created_at < cutoff]
    for sid in stale:
        _sessions.pop(sid, None)


# ── Xvfb helper ─────────────────────────────────────────────────── #


class _Xvfb:
    """Manage a virtual X display for Playwright headed mode."""

    def __init__(self, display: int = 98, size: str = "1280x720x24"):
        self.display = display
        self.size = size
        self._proc: subprocess.Popen | None = None

    def start(self):
        env_display = f":{self.display}"
        self._proc = subprocess.Popen(
            ["Xvfb", env_display, "-screen", "0", self.size, "-ac"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        os.environ["DISPLAY"] = env_display
        time.sleep(0.5)
        logger.info("Xvfb started on %s", env_display)

    def stop(self):
        if self._proc:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except Exception:
                self._proc.kill()
            logger.info("Xvfb stopped")


# ── Screenshot helper ────────────────────────────────────────────── #


async def _screenshot(page, label: str) -> None:
    """Save a debug screenshot."""
    try:
        os.makedirs(SCREENSHOT_DIR, exist_ok=True)
        path = os.path.join(SCREENSHOT_DIR, f"login_{label}.png")
        await page.screenshot(path=path, full_page=True)
        logger.debug("Screenshot: %s", path)
    except Exception as exc:
        logger.debug("Screenshot failed (%s): %s", label, exc)


# ── Core login flow ──────────────────────────────────────────────── #


async def start_login(username: str, password: str) -> LoginSession:
    """Start a new SSO login session in the background.

    Returns the LoginSession immediately; the caller polls via
    ``get_session(session_id)`` to track progress.
    """
    cleanup_old_sessions()

    session = LoginSession(username=username)
    _sessions[session.session_id] = session

    session._task = asyncio.create_task(
        _run_login(session, username, password)
    )
    return session


async def _run_login(session: LoginSession, username: str, password: str) -> None:
    """Execute the full browser-based Okta SSO login flow."""
    xvfb = _Xvfb(display=98)
    browser = None
    try:
        from playwright.async_api import async_playwright

        # Defensive check: ensure Chromium binary actually exists
        _check_playwright_chromium()

        xvfb.start()
        session.status = "starting"

        pw_ctx = async_playwright()
        pw = await pw_ctx.start()

        browser = await pw.chromium.launch(
            headless=False,
            args=[
                "--no-sandbox",
                "--ignore-certificate-errors",
                "--disable-gpu",
                "--disable-dev-shm-usage",
            ],
        )
        context = await browser.new_context(
            ignore_https_errors=True,
            viewport={"width": 1280, "height": 720},
        )

        # ── Intercept bearer token from network requests ──────────── #
        captured_token = ""

        async def _on_request(request):
            nonlocal captured_token
            if captured_token:
                return
            auth = request.headers.get("authorization", "")
            url = request.url
            # The Backstage SPA sends the same bearer token to all
            # /api/* endpoints (authorization-backend, announcements,
            # cookie, cloudify, etc.).  Capture from any nexus API call.
            if (
                auth.startswith("Bearer eyJ")
                and "nexus.cec.delllabs.net/api/" in url
            ):
                captured_token = auth[7:]  # strip "Bearer "
                logger.info("Captured bearer token (%d chars) from %s", len(captured_token), url[:80])

        context.on("request", _on_request)

        page = await context.new_page()

        nexus_url = os.getenv(
            "NEXUS_API_URL",
            "https://nexus.cec.delllabs.net/infrastructure/infrastructure-management",
        )

        # ── Navigate to Nexus ─────────────────────────────────────── #
        logger.info("Navigating to %s", nexus_url)
        await page.goto(nexus_url, wait_until="domcontentloaded", timeout=30_000)

        # Wait for SPA to render
        for _ in range(15):
            if (await page.inner_text("body")).strip():
                break
            await asyncio.sleep(1)

        await _screenshot(page, "01_landing")

        # Check if already authenticated
        body = await page.inner_text("body")
        if "Catalog" in body and "Sign In" not in body:
            logger.info("Already authenticated — extracting token")
            session.status = "extracting"
            # Navigate to trigger an API call
            await page.goto(nexus_url, wait_until="domcontentloaded")
            await asyncio.sleep(5)
            if captured_token:
                await _save_and_finish(session, captured_token)
                return
            # Fallback: try to extract from cookies/storage
            session.status = "error"
            session.error_message = "Already logged in but could not extract bearer token."
            return

        # ── Click Sign In ─────────────────────────────────────────── #
        sign_in = page.locator('button.MuiButton-containedPrimary:has-text("Sign In")')
        try:
            await sign_in.wait_for(state="visible", timeout=8_000)
            await sign_in.click()
            logger.info("Clicked Sign In")
        except Exception:
            fallback = page.locator('button:has-text("Sign In")').first
            if await fallback.count() > 0:
                await fallback.click()
            else:
                session.status = "error"
                session.error_message = "Sign In button not found on Nexus portal."
                return

        # ── Hop 1: dell-ee.okta.com ──────────────────────────────── #
        session.status = "okta_hop1"
        await page.wait_for_load_state("domcontentloaded", timeout=20_000)
        await _screenshot(page, "02_okta_hop1")
        logger.info("Hop-1 URL: %s", page.url[:120])

        # Fill email
        if not await _fill_email(page, username):
            session.status = "error"
            session.error_message = "Could not find email field on Okta login page."
            return

        # Click Next
        if not await _click_next(page):
            session.status = "error"
            session.error_message = "Could not click Next on Okta login page."
            return

        # ── Hop 2: myaccess.dell.com ─────────────────────────────── #
        session.status = "okta_hop2"
        await asyncio.sleep(3)
        await page.wait_for_load_state("domcontentloaded", timeout=20_000)
        await _screenshot(page, "03_okta_hop2")
        logger.info("Hop-2 URL: %s", page.url[:120])

        # Wait for the second Okta widget
        await _wait_for_spa(page, 10)

        # Check for Next button (myaccess.dell.com)
        has_next = False
        for sel in ['input[type="submit"][value="Next"]', 'button:has-text("Next")']:
            loc = page.locator(sel).first
            try:
                if await loc.count() > 0 and await loc.is_visible():
                    has_next = True
                    break
            except Exception:
                continue

        if has_next:
            # Email may be pre-filled; ensure it's correct
            for sel in ['input[name="identifier"]', 'input[name="username"]', 'input[type="email"]']:
                loc = page.locator(sel).first
                try:
                    if await loc.count() > 0 and await loc.is_visible():
                        current_val = await loc.input_value()
                        if not current_val:
                            await loc.fill(username)
                        break
                except Exception:
                    continue

            if not await _click_next(page):
                session.status = "error"
                session.error_message = "Could not click Next on second Okta page."
                return

            await asyncio.sleep(3)
            await page.wait_for_load_state("domcontentloaded", timeout=15_000)

        # ── Password entry ────────────────────────────────────────── #
        session.status = "password"
        pass_filled = False
        for attempt in range(20):
            for sel in [
                'input[type="password"]',
                'input[name="credentials.passcode"]',
                'input[name="password"]',
                'input[name="passwd"]',
            ]:
                loc = page.locator(sel).first
                try:
                    if await loc.count() > 0 and await loc.is_visible():
                        await loc.fill(password)
                        pass_filled = True
                        logger.info("Filled password (attempt %d)", attempt + 1)
                        break
                except Exception:
                    continue
            if pass_filled:
                break
            await asyncio.sleep(1)

        if not pass_filled:
            await _screenshot(page, "04_no_password_field")
            session.status = "error"
            session.error_message = "Password field not found. Check the screenshots in tmp/."
            return

        await _screenshot(page, "04_password_filled")

        # ── Submit (Verify / Sign in) ─────────────────────────────── #
        for sel in [
            'input[type="submit"][value="Verify"]',
            'input[type="submit"][value="Sign in"]',
            'button:has-text("Verify")',
            'button:has-text("Sign in")',
            'input[type="submit"]',
        ]:
            loc = page.locator(sel).first
            if await loc.count() > 0 and await loc.is_visible():
                await loc.click()
                logger.info("Clicked submit/verify")
                break

        await asyncio.sleep(5)
        await _screenshot(page, "05_after_submit")

        # ── Check for error messages (wrong password, etc.) ───────── #
        body = await page.inner_text("body")
        error_indicators = [
            "Unable to sign in",
            "Authentication failed",
            "incorrect password",
            "Invalid credentials",
            "locked out",
            "account is locked",
        ]
        for indicator in error_indicators:
            if indicator.lower() in body.lower():
                session.status = "error"
                session.error_message = f"Authentication failed: {indicator}. Please check your credentials."
                await _screenshot(page, "05_auth_error")
                return

        # ── MFA handling ──────────────────────────────────────────── #
        body = await page.inner_text("body")

        # Check if MFA verification page with multiple options
        if "Verify your identity" in body:
            logger.info("MFA: identity verification page with options")
            await _screenshot(page, "06_mfa_options")

            # Click Authenticator option
            for sel in [
                'div:has-text("Approve a request on my Microsoft Authenticator")',
                'div:has-text("Microsoft Authenticator")',
            ]:
                loc = page.locator(sel).first
                try:
                    if await loc.count() > 0 and await loc.is_visible():
                        await loc.click()
                        logger.info("Clicked Authenticator option")
                        await asyncio.sleep(5)
                        body = await page.inner_text("body")
                        break
                except Exception:
                    continue

        # Detect "Approve sign in" with Authenticator number
        if "Approve sign in" in body or "Authenticator" in body:
            session.status = "mfa_required"
            session.mfa_type = "authenticator"
            await _screenshot(page, "07_mfa_number")

            # Extract the MFA number
            mfa_number = ""
            try:
                mfa_number = await page.evaluate('''() => {
                    const walk = document.createTreeWalker(
                        document.body, NodeFilter.SHOW_TEXT, null, false
                    );
                    let node;
                    while (node = walk.nextNode()) {
                        const text = node.nodeValue.trim();
                        if (/^\\d{1,3}$/.test(text)) {
                            if (node.parentElement &&
                                node.parentElement.innerText.trim() === text) {
                                return text;
                            }
                        }
                    }
                    return "";
                }''')
            except Exception:
                pass

            if not mfa_number:
                for line in body.split("\n"):
                    stripped = line.strip()
                    if stripped.isdigit() and 1 <= len(stripped) <= 3:
                        mfa_number = stripped
                        break

            session.mfa_number = mfa_number
            logger.info("MFA number: %s — waiting for approval", mfa_number or "?")

            # Wait for redirect (up to 5 minutes for user to approve)
            try:
                await page.wait_for_url("**/infrastructure/**", timeout=300_000)
                logger.info("MFA approval detected — redirected to Nexus")
            except Exception:
                # Check if we actually made it anyway
                if "infrastructure" not in page.url and "nexus" not in page.url:
                    session.status = "error"
                    session.error_message = "MFA approval timed out (5 minutes). Please try again."
                    return

        # ── Wait for page to settle and API calls to fire ─────────── #
        session.status = "extracting"
        await asyncio.sleep(3)
        await _wait_for_spa(page, 15)
        await _screenshot(page, "08_post_login")

        # If we haven't captured a token yet, try navigating to trigger API calls
        if not captured_token:
            logger.info("No token captured yet, reloading to trigger API calls...")
            await page.goto(nexus_url, wait_until="domcontentloaded", timeout=30_000)
            await asyncio.sleep(8)
            await _wait_for_spa(page, 10)

        # ── Fallback 1: extract from the Backstage "token" cookie ── #
        if not captured_token:
            logger.info("Trying to extract token from cookies...")
            try:
                cookies = await context.cookies()
                for c in cookies:
                    if (
                        c.get("name") == "token"
                        and "nexus" in c.get("domain", "")
                        and str(c.get("value", "")).startswith("eyJ")
                    ):
                        captured_token = c["value"]
                        logger.info(
                            "Token extracted from 'token' cookie (%d chars)",
                            len(captured_token),
                        )
                        break
            except Exception as exc:
                logger.debug("Cookie extraction failed: %s", exc)

        # ── Fallback 2: read the document.cookie via JS ────────────── #
        if not captured_token:
            try:
                token_from_js = await page.evaluate('''() => {
                    // Backstage stores the session token in a cookie named "token"
                    const cookies = document.cookie.split(";");
                    for (const c of cookies) {
                        const [name, ...rest] = c.trim().split("=");
                        if (name === "token") {
                            const val = rest.join("=");
                            if (val.startsWith("eyJ") && val.length > 100) return val;
                        }
                    }
                    return "";
                }''')
                if token_from_js:
                    captured_token = token_from_js
                    logger.info("Token extracted via document.cookie JS (%d chars)", len(captured_token))
            except Exception as exc:
                logger.debug("JS cookie extraction failed: %s", exc)

        # ── Fallback 3: localStorage / sessionStorage ──────────────── #
        if not captured_token:
            try:
                token_from_storage = await page.evaluate('''() => {
                    for (const store of [localStorage, sessionStorage]) {
                        for (let i = 0; i < store.length; i++) {
                            const key = store.key(i);
                            const val = store.getItem(key);
                            if (val && val.startsWith("eyJ") && val.length > 100) {
                                return val;
                            }
                        }
                    }
                    return "";
                }''')
                if token_from_storage:
                    captured_token = token_from_storage
                    logger.info("Token extracted from browser storage (%d chars)", len(captured_token))
            except Exception as exc:
                logger.debug("Storage extraction failed: %s", exc)

        if captured_token:
            # Save browser cookies so NexusBrowserTool can reuse the
            # session for provisioning (skipping SSO + MFA).
            await _save_browser_cookies(context)
            await _save_and_finish(session, captured_token)
        else:
            url = page.url
            if "infrastructure" in url or "nexus" in url:
                session.status = "error"
                session.error_message = (
                    "Login appears successful (redirected to Nexus) but could not "
                    "capture the bearer token. Please try again or use the "
                    "manual token extraction method from DevTools."
                )
            else:
                session.status = "error"
                session.error_message = f"Login did not complete. Final URL: {url[:100]}"

        await _screenshot(page, "09_final")

    except Exception as exc:
        logger.error("Login session error: %s", exc, exc_info=True)
        session.status = "error"
        session.error_message = str(exc)[:500]
    finally:
        if browser:
            try:
                await browser.close()
            except Exception:
                pass
        try:
            xvfb.stop()
        except Exception:
            pass


# ── Helpers ──────────────────────────────────────────────────────── #


async def _save_browser_cookies(context) -> None:
    """Save browser cookies to NexusBrowserTool's COOKIE_FILE.

    This allows the browser automation tool to reuse the authenticated
    session for VM provisioning without needing to redo Okta SSO + MFA.
    """
    try:
        import json
        cookies = await context.cookies()
        if not cookies:
            return
        # Use the same cookie file path as NexusBrowserTool
        cookie_file = os.path.join(
            os.path.dirname(__file__), "..", "tools", ".nexus_cookies.json"
        )
        with open(cookie_file, "w") as f:
            json.dump(cookies, f)
        logger.info(
            "Saved %d browser cookies to %s for provisioning reuse",
            len(cookies), cookie_file,
        )
    except Exception as exc:
        logger.warning("Failed to save browser cookies: %s", exc)


async def _save_and_finish(session: LoginSession, token: str) -> None:
    """Save the captured token to .env and mark session as successful."""
    os.environ["NEXUS_BEARER_TOKEN"] = token
    session.token = token
    session.status = "success"

    # Persist to .env
    env_path = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
    try:
        lines = []
        if os.path.exists(env_path):
            with open(env_path) as f:
                lines = f.readlines()

        updated = False
        for i, line in enumerate(lines):
            if line.startswith("NEXUS_BEARER_TOKEN="):
                lines[i] = f"NEXUS_BEARER_TOKEN={token}\n"
                updated = True
                break
        if not updated:
            lines.append(f"NEXUS_BEARER_TOKEN={token}\n")

        with open(env_path, "w") as f:
            f.writelines(lines)
        logger.info("Bearer token saved to .env (%d chars)", len(token))
    except Exception as exc:
        logger.warning("Failed to persist token to .env: %s", exc)


async def _fill_email(page, email: str) -> bool:
    """Poll for an email/username field and fill it."""
    for attempt in range(20):
        for sel in [
            'input[name="identifier"]',
            'input[name="username"]',
            'input[type="email"]',
        ]:
            loc = page.locator(sel).first
            try:
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.fill(email)
                    logger.info("Filled email (attempt %d)", attempt + 1)
                    return True
            except Exception:
                continue
        await asyncio.sleep(1)
    return False


async def _click_next(page) -> bool:
    """Click the Next / Continue button."""
    for sel in [
        'input[type="submit"][value="Next"]',
        'button:has-text("Next")',
        'input[type="submit"]',
    ]:
        loc = page.locator(sel).first
        try:
            if await loc.count() > 0 and await loc.is_visible():
                await loc.click()
                logger.info("Clicked Next")
                return True
        except Exception:
            continue
    return False


async def _wait_for_spa(page, max_seconds: int = 10) -> None:
    """Wait for SPA content to render."""
    for _ in range(max_seconds):
        body = (await page.inner_text("body")).strip()
        if len(body) > 50:
            return
        await asyncio.sleep(1)
