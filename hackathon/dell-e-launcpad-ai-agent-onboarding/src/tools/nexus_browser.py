"""
Nexus VM provisioning via browser automation (Playwright + Xvfb).

The Nexus Infrastructure Management portal is a web-only SPA protected
by Dell Okta SSO.  This module drives Chromium (via a virtual display)
to:
  1. Log in via Okta SSO  (username → Next → password → Verify)
  2. Navigate to Catalog → NextGen CEC → selected image
  3. Click "Start new reservation"
  4. Fill in reservation details and submit
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import select
import subprocess
import sys
import time
import re as _re
from dataclasses import dataclass, field
from typing import Any

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

SCREENSHOT_DIR = os.getenv(
    "NEXUS_SCREENSHOT_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tmp"),
)


def _ensure_screenshot_dir():
    """Create the screenshot directory if it does not exist."""
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)


_ensure_screenshot_dir()


# ─── Helpers for dynamic image defaults ────────────────────────────── #

def _default_vm_image() -> str:
    """Return the VM image name from the env, with an empty fallback."""
    return os.getenv("NEXUS_DEFAULT_VM_IMAGE", "")


def _extract_os_search_terms(image_name: str) -> list[str]:
    """Derive progressively relaxed search terms from an image name.

    Given e.g. ``"Q1 26 MAR PUB Ubuntu 24.04"`` returns:
        ["Q1 26 MAR PUB Ubuntu 24.04", "Ubuntu 24.04", "Ubuntu 24"]

    NOTE: The bare OS name (e.g. "Ubuntu") is intentionally excluded
    because it would match wrong versions (e.g. Ubuntu 22.04 instead of
    24.04).  Callers that need a bare-OS fallback should use it separately.
    """
    terms: list[str] = []
    normalized = " ".join((image_name or "").split())
    if normalized:
        terms.append(normalized)

    # Try to extract "<OS> <major>.<minor>" pattern (e.g. "Ubuntu 24.04", "RHEL 9.6")
    m = _re.search(r'([A-Za-z]+)\s+(\d+)\.(\d+)', normalized)
    if m:
        os_name, major, minor = m.group(1), m.group(2), m.group(3)
        full_ver = f"{os_name} {major}.{minor}"         # "Ubuntu 24.04"
        major_ver = f"{os_name} {major}"                 # "Ubuntu 24"
        for t in [full_ver, major_ver]:
            if t.lower() not in {x.lower() for x in terms}:
                terms.append(t)
    else:
        # Try "<OS> <major>" without minor (e.g. "Ubuntu 24")
        m2 = _re.search(r'([A-Za-z]+)\s+(\d+)', normalized)
        if m2:
            os_name, major = m2.group(1), m2.group(2)
            t = f"{os_name} {major}"
            if t.lower() not in {x.lower() for x in terms}:
                terms.append(t)

    return terms


# ─── Data classes ──────────────────────────────────────────────────── #

@dataclass
class NexusReservationRequest:
    reservation_name: str
    group_name: str
    location: str
    description: str = ""
    machine_name: str = ""
    image_name: str = field(default_factory=_default_vm_image)
    owner_email: str = ""


@dataclass
class NexusReservationResult:
    success: bool
    reservation_name: str = ""
    machine_name: str = ""
    image: str = ""
    location: str = ""
    ip_address: str = ""
    message: str = ""
    screenshot_path: str = ""
    details: dict = field(default_factory=dict)


# ─── Xvfb helper ──────────────────────────────────────────────────── #

class _Xvfb:
    """Manage a virtual X display so Playwright can run in headed mode."""

    def __init__(self, display: int = 99, size: str = "1280x720x24"):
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
            self._proc.wait(timeout=5)
            logger.info("Xvfb stopped")


# ─── Browser tool ──────────────────────────────────────────────────── #

class NexusBrowserTool:
    """Automate the Nexus web UI to create VM reservations."""

    NEXUS_URL = os.getenv(
        "NEXUS_API_URL",
        "https://nexus.cec.delllabs.net/infrastructure/infrastructure-management",
    )
    USERNAME = os.getenv("NEXUS_USERNAME", "")
    PASSWORD = os.getenv("NEXUS_PASSWORD", "")
    COOKIE_FILE = os.path.join(os.path.dirname(__file__), ".nexus_cookies.json")

    # Optional callback for progress tracking.  When set, called as
    # ``_status_hook({"status": "...", ...})`` at key automation steps.
    # Used by nexus_provision_session.py to update the ProvisionSession.
    _status_hook = None

    def _notify(self, status: str, **extra) -> None:
        """Call the status hook if one is configured."""
        if self._status_hook:
            try:
                self._status_hook({"status": status, **extra})
            except Exception:
                pass

    def _save_cookies(self, cookies: list):
        """Persist browser cookies to disk."""
        with open(self.COOKIE_FILE, "w") as f:
            json.dump(cookies, f)
        logger.info("Saved %d cookies to %s", len(cookies), self.COOKIE_FILE)

    def _load_cookies(self) -> list | None:
        """Load previously saved cookies, or None."""
        if os.path.exists(self.COOKIE_FILE):
            try:
                with open(self.COOKIE_FILE) as f:
                    cookies = json.load(f)
                logger.info("Loaded %d cookies from %s", len(cookies), self.COOKIE_FILE)
                return cookies
            except Exception as e:
                logger.warning("Failed to load cookies: %s", e)
        return None

    # ── public API ─────────────────────────────────────────────────── #

    async def create_reservation(
        self, req: NexusReservationRequest
    ) -> NexusReservationResult:
        """Full flow: login → catalog → reserve."""
        from playwright.async_api import async_playwright

        xvfb = _Xvfb()
        xvfb.start()

        try:
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(
                    headless=False,
                    args=["--no-sandbox", "--ignore-certificate-errors",
                          "--disable-gpu", "--disable-dev-shm-usage"],
                )
                context = await browser.new_context(
                    ignore_https_errors=True,
                    viewport={"width": 1280, "height": 720},
                )

                # Load saved cookies to skip SSO if possible
                saved_cookies = self._load_cookies()
                if saved_cookies:
                    await context.add_cookies(saved_cookies)
                    logger.info("Injected saved cookies into browser")

                page = await context.new_page()

                try:
                    # ── Step 1: Navigate to Nexus ──
                    self._notify("logging_in")
                    logger.info("Nexus: navigating to %s", self.NEXUS_URL)
                    await page.goto(self.NEXUS_URL,
                                    wait_until="domcontentloaded",
                                    timeout=30_000)
                    await self._wait_for_spa(page)
                    await self._screenshot(page, "01_landing")

                    # ── Step 2: Check if already logged in (cookies) or do SSO ──
                    body = await page.inner_text("body")
                    if saved_cookies and "Sign In" not in body:
                        logger.info("Cookies valid — already logged in!")
                    else:
                        if saved_cookies:
                            logger.info("Cookies expired — doing full SSO login")
                        login_ok = await self._handle_okta_login(page)
                        if not login_ok:
                            return NexusReservationResult(
                                success=False,
                                message="Okta SSO login failed — check credentials or screenshots",
                                screenshot_path=await self._screenshot(page, "login_failed"),
                            )
                        # Save cookies for next time
                        cookies = await context.cookies()
                        self._save_cookies(cookies)

                    await self._screenshot(page, "02_after_login")
                    self._notify("logged_in")

                    # ── Step 2b: Check for duplicate reservation ──
                    if await self._check_reservation_exists(page, req.reservation_name):
                        msg = (
                            f"Reservation '{req.reservation_name}' already exists. "
                            "Please choose a different name."
                        )
                        logger.warning(msg)
                        return NexusReservationResult(
                            success=False,
                            message=msg,
                            screenshot_path=await self._screenshot(page, "duplicate_reservation"),
                        )

                    # ── Step 3: Navigate to Catalog ──
                    self._notify("navigating_catalog")
                    catalog_ok = await self._navigate_to_catalog(page)
                    if not catalog_ok:
                        return NexusReservationResult(
                            success=False,
                            message="Could not navigate to Catalog",
                            screenshot_path=await self._screenshot(page, "no_catalog"),
                        )
                    await self._screenshot(page, "03_catalog")

                    # ── Step 4: Select image ──
                    self._notify("selecting_image", image=req.image_name)
                    image_ok = await self._select_image(page, req.image_name)
                    if not image_ok:
                        logger.warning("Image selection failed. Pausing browser so you can interact manually...")
                        print("\n  ==================================================")
                        print("  🛑 AUTOMATION PAUSED")
                        print("  The UI could not find the 'Start new reservation' button.")
                        print("  Please interact with the Chromium window manually to complete the reservation.")
                        print("  Once you are done, you can close the browser window or hit 'Resume' in the Playwright Inspector.")
                        print("  ==================================================\n")
                        await self._screenshot(page, "manual_intervention")
                        # Only pause if explicitly debugging with Playwright inspector.
                        if os.environ.get("PWDEBUG") == "1":
                            await page.pause()
                        
                        return NexusReservationResult(
                            success=False,
                            message=f"Image not found: {req.image_name}. Please complete manually.",
                            screenshot_path=await self._screenshot(page, "no_image"),
                        )
                    await self._screenshot(page, "04_image_selected")

                    # ── Step 5: Start new reservation ──
                    form_ok = await self._click_new_reservation(page)
                    if not form_ok:
                        logger.warning("Form open failed. Pausing browser so you can interact manually...")
                        print("\n  ==================================================")
                        print("  🛑 AUTOMATION PAUSED")
                        print("  The UI could not find the reservation form.")
                        print("  Please interact with the Chromium window manually to complete the reservation.")
                        print("  Once you are done, you can close the browser window or hit 'Resume' in the Playwright Inspector.")
                        print("  ==================================================\n")
                        await self._screenshot(page, "manual_intervention")
                        if os.environ.get("PWDEBUG") == "1":
                            await page.pause()
                        
                        return NexusReservationResult(
                            success=False,
                            message="Could not open reservation form. Please complete manually.",
                            screenshot_path=await self._screenshot(page, "no_form"),
                        )
                    await self._screenshot(page, "05_reservation_form")

                    # ── Step 6: Fill and submit ──
                    self._notify("filling_form")
                    submit_ok = await self._fill_and_submit(page, req)
                    ss = await self._screenshot(page, "06_after_submit")

                    if submit_ok:
                        # ── Step 7: Wait for provisioning + extract VM IP ──
                        self._notify("waiting_provisioning")
                        logger.info("Reservation submitted — waiting for provisioning to complete …")
                        # Dismiss the success toast if visible
                        await self._dismiss_toast(page)
                        vm_ip = await self._wait_for_provisioning(
                            page, req.reservation_name, timeout_minutes=10,
                        )
                        ss = await self._screenshot(page, "07_provisioning_done")
                        return NexusReservationResult(
                            success=True,
                            reservation_name=req.reservation_name,
                            machine_name=req.machine_name,
                            image=req.image_name,
                            location=req.location,
                            ip_address=vm_ip,
                            message="Reservation created successfully"
                                    + (f" — VM IP: {vm_ip}" if vm_ip else " — VM IP not yet available"),
                            screenshot_path=ss,
                        )
                    else:
                        logger.warning("Submit verification failed. Taking diagnostic screenshot...")
                        diag_ss = await self._screenshot(page, "submit_failed_diag")

                        # Gather any visible error text from the page
                        error_details = ""
                        try:
                            for err_ctx in [frame, page]:
                                for err_sel in ['mat-error', '.mat-error', '.error-message',
                                                'text=/error/i', 'text=/failed/i']:
                                    err_loc = err_ctx.locator(err_sel).first
                                    if await err_loc.count() > 0 and await err_loc.is_visible():
                                        err_text = (await err_loc.inner_text()).strip()
                                        if err_text:
                                            error_details = err_text
                                            break
                                if error_details:
                                    break
                        except Exception:
                            pass

                        msg = "Failed to submit reservation form"
                        if error_details:
                            msg += f" — {error_details}"

                        logger.warning("Submit failed. Waiting 30s for manual intervention...")
                        await self._screenshot(page, "manual_intervention")
                        await asyncio.sleep(30)
                        return NexusReservationResult(
                            success=False,
                            message=msg,
                            screenshot_path=diag_ss or ss,
                        )

                except Exception as exc:
                    logger.error("Browser automation error: %s", exc)
                    ss = await self._screenshot(page, "error")
                    return NexusReservationResult(
                        success=False,
                        message=f"Browser error: {exc}",
                        screenshot_path=ss,
                    )
                finally:
                    await browser.close()
        finally:
            xvfb.stop()

    # ── Okta SSO login ─────────────────────────────────────────────── #

    async def _handle_okta_login(self, page) -> bool:
        """Handle the two-hop Okta SSO flow.

        Flow:  Nexus Sign In → dell-ee.okta.com (email → Next)
               → myaccess.dell.com  (email pre-filled → Next → password → Verify)
               → redirect back to Nexus
        """
        try:
            # Check if already logged in
            body = await page.inner_text("body")
            if "Catalog" in body and "Sign In" not in body:
                logger.info("Already authenticated")
                return True

            # Click the MUI "Sign In" button on the Nexus SPA
            sign_in = page.locator(
                'button.MuiButton-containedPrimary:has-text("Sign In")'
            )
            try:
                await sign_in.wait_for(state="visible", timeout=8_000)
                logger.info("Clicking Sign In …")
                await sign_in.click()
            except Exception:
                fallback = page.locator('button:has-text("Sign In")').first
                if await fallback.count() > 0:
                    await fallback.click()
                else:
                    logger.warning("No Sign In button found")
                    return False

            # ── Hop 1: dell-ee.okta.com ────────────────────────────── #
            await page.wait_for_load_state("domcontentloaded", timeout=20_000)
            logger.info("Hop-1 URL: %s", page.url[:120])

            # Wait for the Okta widget to render and fill email
            if not await self._okta_fill_email(page, "hop1"):
                return False

            # Click Next on hop-1 (this triggers redirect to myaccess.dell.com)
            if not await self._okta_click_next(page, "hop1"):
                return False

            # Wait for the redirect to myaccess.dell.com
            await asyncio.sleep(3)
            await page.wait_for_load_state("domcontentloaded", timeout=20_000)
            logger.info("Hop-2 URL: %s", page.url[:120])
            await self._screenshot(page, "okta_hop2")

            # ── Hop 2: myaccess.dell.com ───────────────────────────── #
            # The email may be pre-filled via login_hint; if there's a
            # "Next" button visible, click it. Then look for password.

            # Wait for the second Okta widget to render
            await self._wait_for_spa(page, max_seconds=10)

            # Check: is there an email field + Next button (myaccess.dell.com)?
            has_next = False
            for sel in ['input[type="submit"][value="Next"]',
                        'button:has-text("Next")']:
                loc = page.locator(sel).first
                try:
                    if await loc.count() > 0 and await loc.is_visible():
                        has_next = True
                        break
                except Exception:
                    continue

            if has_next:
                logger.info("Hop-2: second Okta page detected, filling email + Next")
                # Email may already be filled via login_hint; ensure it's correct
                for sel in ['input[name="identifier"]',
                            'input[name="username"]',
                            'input[type="email"]']:
                    loc = page.locator(sel).first
                    try:
                        if await loc.count() > 0 and await loc.is_visible():
                            current_val = await loc.input_value()
                            if not current_val:
                                await loc.fill(self.USERNAME)
                                logger.info("Hop-2: filled email")
                            else:
                                logger.info("Hop-2: email already set → %s", current_val)
                            break
                    except Exception:
                        continue

                # Click Next on hop-2
                if not await self._okta_click_next(page, "hop2"):
                    return False

                # Wait for password page
                await asyncio.sleep(3)
                await page.wait_for_load_state("domcontentloaded", timeout=15_000)

            # ── Password entry ─────────────────────────────────────── #
            pass_filled = False
            for attempt in range(20):
                for sel in ['input[type="password"]',
                            'input[name="credentials.passcode"]',
                            'input[name="password"]',
                            'input[name="passwd"]']:
                    loc = page.locator(sel).first
                    try:
                        if await loc.count() > 0 and await loc.is_visible():
                            await loc.fill(self.PASSWORD)
                            pass_filled = True
                            logger.info("Okta: filled password (attempt %d)", attempt + 1)
                            break
                    except Exception:
                        continue
                if pass_filled:
                    break
                await asyncio.sleep(1)

            if not pass_filled:
                await self._screenshot(page, "okta_no_password")
                body_text = await page.inner_text("body")
                logger.warning("Okta: password field not found. URL: %s  Text: %s",
                               page.url[:100], body_text[:300])
                return False

            await self._screenshot(page, "okta_password_filled")

            # ── Submit (Verify / Sign in) ──────────────────────────── #
            for sel in ['input[type="submit"][value="Verify"]',
                        'input[type="submit"][value="Sign in"]',
                        'button:has-text("Verify")',
                        'button:has-text("Sign in")',
                        'input[type="submit"]']:
                loc = page.locator(sel).first
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.click()
                    logger.info("Okta: clicked submit/verify")
                    break

            # ── MFA: Microsoft Authenticator approval ─────────────── #
            await asyncio.sleep(5)
            await self._handle_mfa(page)

            # Wait for redirect back to Nexus (120s for MFA approval)
            logger.info("Waiting for redirect to Nexus (up to 120s) …")
            try:
                await page.wait_for_url("**/infrastructure/**", timeout=120_000)
            except Exception:
                pass
            await asyncio.sleep(3)
            await self._wait_for_spa(page, max_seconds=15)

            url = page.url
            logger.info("Post-login URL: %s", url)
            if "nexus" in url or "infrastructure" in url:
                logger.info("Login successful!")
                return True

            logger.warning("May not be logged in — URL: %s", url)
            await self._screenshot(page, "okta_redirect_issue")
            return False

        except Exception as exc:
            logger.error("Login error: %s", exc)
            return False

    async def _handle_mfa(self, page) -> None:
        """Handle Microsoft Azure AD MFA prompts.

        Strategy: we use Microsoft Authenticator app approval. The page will display
        a 2-digit number which we scrape and print for the user to enter on their phone.
        """
        body = await page.inner_text("body")

        # "Verify your identity" page with multiple MFA methods
        if "Verify your identity" in body:
            logger.info("MFA: on identity verification page with options")
            await self._screenshot(page, "mfa_verify_identity")

            # Click Authenticator option
            for sel in ['div:has-text("Approve a request on my Microsoft Authenticator")',
                        'div:has-text("Microsoft Authenticator")']:
                loc = page.locator(sel).first
                try:
                    if await loc.count() > 0 and await loc.is_visible():
                        await loc.click()
                        logger.info("MFA: clicked Authenticator option")
                        await asyncio.sleep(5)
                        body = await page.inner_text("body")
                        break
                except Exception:
                    continue

        # "Approve sign in request" with a number (Authenticator flow)
        if "Approve sign in" in body or "Authenticator" in body:
            await self._screenshot(page, "mfa_prompt")

            # Extract the MFA number using a more robust selector if possible
            mfa_number = ""
            try:
                # The number is usually in a div with a specific class or role, e.g., display: "17"
                # Let's try to find it by evaluating JS to look for standalone 1-3 digit numbers
                # that are prominently displayed
                mfa_number = await page.evaluate('''() => {
                    const textNodes = [];
                    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null, false);
                    let node;
                    while (node = walk.nextNode()) {
                        const text = node.nodeValue.trim();
                        if (/^\\d{1,3}$/.test(text)) {
                            // Only get prominently displayed numbers (usually inside a div or span)
                            if (node.parentElement && node.parentElement.innerText.trim() === text) {
                                return text;
                            }
                        }
                    }
                    return "";
                }''')
            except Exception:
                pass

            # Fallback to simple text split extraction if JS fails
            if not mfa_number:
                for line in body.split("\n"):
                    stripped = line.strip()
                    if stripped.isdigit() and 1 <= len(stripped) <= 3:
                        mfa_number = stripped
                        break

            print()
            print("  " + "=" * 50)
            print("  MFA APPROVAL REQUIRED (AUTHENTICATOR APP)")
            print("  " + "=" * 50)
            print("  Open Microsoft Authenticator on your phone")
            if mfa_number:
                print(f"  and enter number:  >>>  {mfa_number}  <<<")
            else:
                print("  and approve the sign-in request")
            print("  Waiting up to 5 minutes (300 seconds) ...")
            print("  " + "=" * 50)
            print(flush=True)
            self._notify("mfa_required", mfa_number=mfa_number)
            logger.info("MFA: waiting for Authenticator (number: %s)", mfa_number or "?")

            # Increase timeout specifically for MFA approval waiting loop
            # This allows user 5 minutes to approve
            try:
                await page.wait_for_url("**/infrastructure/**", timeout=300_000)
                logger.info("MFA approval detected (redirected to infrastructure)")
            except Exception:
                logger.info("MFA wait timed out or redirect did not match expected URL")

    async def _wait_for_mfa_code(self, timeout: int = 120) -> str:
        """Wait for MFA code written to /tmp/nexus_mfa_code.txt by user."""
        code_file = "/tmp/nexus_mfa_code.txt"
        # Remove stale code file
        if os.path.exists(code_file):
            os.remove(code_file)

        print(f"  Write your SMS code to: {code_file}")
        print(f"  Example:  echo 123456 > {code_file}")
        print(flush=True)

        for i in range(timeout):
            if os.path.exists(code_file):
                code = open(code_file).read().strip()
                if code:
                    logger.info("MFA: read code from file: %s", code)
                    os.remove(code_file)
                    return code
            await asyncio.sleep(1)

        logger.warning("MFA: no code provided within %ds", timeout)
        return ""

    async def _okta_fill_email(self, page, label: str) -> bool:
        """Poll for an email/username field and fill it."""
        for attempt in range(20):
            for sel in ['input[name="identifier"]',
                        'input[name="username"]',
                        'input[id="okta-signin-username"]',
                        'input[type="email"]']:
                loc = page.locator(sel).first
                try:
                    if await loc.count() > 0 and await loc.is_visible():
                        await loc.fill(self.USERNAME)
                        logger.info("%s: filled email → %s (attempt %d)",
                                    label, self.USERNAME, attempt + 1)
                        await self._screenshot(page, f"okta_{label}_email")
                        return True
                except Exception:
                    continue
            await asyncio.sleep(1)
        logger.warning("%s: email field not found after 20s", label)
        await self._screenshot(page, f"okta_{label}_no_email")
        return False

    async def _okta_click_next(self, page, label: str) -> bool:
        """Click the Next / submit button on an Okta page."""
        for sel in ['input[type="submit"][value="Next"]',
                    'button:has-text("Next")',
                    'input[type="submit"]']:
            loc = page.locator(sel).first
            try:
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.click()
                    logger.info("%s: clicked Next", label)
                    return True
            except Exception:
                continue
        logger.warning("%s: Next button not found", label)
        await self._screenshot(page, f"okta_{label}_no_next")
        return False

    # ── Catalog navigation ─────────────────────────────────────────── #

    def _get_main_frame(self, page):
        """Helper to get the main nested iframe for the DRI portal."""
        # The main UI is often in an iframe, and sometimes that iframe contains another iframe
        # for dri-portal. Try to find the dri-portal iframe specifically.
        frame = page.frame_locator('iframe[src*="dri-portal.cec.lab.emc.com"]').first
        return frame

    async def _check_reservation_exists(self, page, reservation_name: str) -> bool:
        """Check if a reservation with the given name already exists.

        Navigates to the Reservations tab in the sidebar, searches for the
        name, and returns True if a matching row is found.  Navigates back
        to the main URL afterwards so that the rest of the flow is unaffected.
        """
        try:
            logger.info("Checking for existing reservation: %s", reservation_name)
            frame = self._get_main_frame(page)

            # Try clicking the Reservations link in the sidebar / nav
            clicked_reservations = False
            for sel in [
                'a:has-text("Reservations")',
                'text="Reservations"',
                ':text("Reservations")',
                'button:has-text("Reservations")',
                '[routerlink*="reservation"]',
            ]:
                for ctx in [frame, page]:
                    try:
                        loc = ctx.locator(sel).first
                        if await loc.count() > 0 and await loc.is_visible():
                            await loc.click()
                            clicked_reservations = True
                            logger.info("Clicked Reservations tab using: %s", sel)
                            break
                    except Exception:
                        continue
                if clicked_reservations:
                    break

            if not clicked_reservations:
                logger.info("Could not find Reservations tab — skipping duplicate check")
                return False

            await asyncio.sleep(5)
            await self._screenshot(page, "reservations_tab")

            # Search for the reservation name if there's a search/filter box
            for ctx in [frame, page]:
                try:
                    search_box = ctx.locator(
                        'input[placeholder*="earch"], '
                        'input[placeholder*="ilter"], '
                        'input[type="search"]'
                    ).first
                    if await search_box.count() > 0 and await search_box.is_visible():
                        await search_box.fill(reservation_name)
                        logger.info("Typed '%s' into search box", reservation_name)
                        await asyncio.sleep(3)
                        break
                except Exception:
                    continue

            await self._screenshot(page, "reservations_search")

            # Look for the reservation name in the table rows
            found = False
            for ctx in [frame, page]:
                try:
                    rows = ctx.locator("tr, div[role='row']")
                    count = min(await rows.count(), 100)
                    for i in range(count):
                        try:
                            row_text = await rows.nth(i).inner_text(timeout=1500)
                        except Exception:
                            continue
                        if reservation_name.lower() in row_text.lower():
                            logger.info(
                                "Found existing reservation '%s' in row %d",
                                reservation_name, i,
                            )
                            found = True
                            break
                    if found:
                        break
                except Exception:
                    continue

            # Navigate back to the main page so the rest of the flow works
            try:
                await page.goto(self.NEXUS_URL,
                                wait_until="domcontentloaded",
                                timeout=30_000)
                await self._wait_for_spa(page)
                await asyncio.sleep(5)
            except Exception as nav_err:
                logger.warning("Error navigating back after reservation check: %s", nav_err)

            return found

        except Exception as exc:
            logger.warning("Error checking for existing reservation: %s", exc)
            return False

    async def _navigate_to_catalog(self, page) -> bool:
        """Navigate to the Catalog → NextGen CEC tab in the Nexus portal.

        The Nexus UI is loaded inside an iframe.
        """
        try:
            # Wait for the SPA authorization spinner to finish
            logger.info("Waiting for Nexus SPA to finish loading …")
            for i in range(30):
                body = await page.inner_text("body")
                if "Performing authorization" not in body:
                    break
                await asyncio.sleep(1)
            await asyncio.sleep(3)
            await self._screenshot(page, "after_auth_wait")

            # Wait for catalog to render in the iframe
            logger.info("Waiting 15s for catalog to fully render in iframe …")
            await asyncio.sleep(15)
            await self._screenshot(page, "catalog_ready")

            frame = self._get_main_frame(page)

            # Try clicking NextGen CEC sub-tab
            clicked = False
            for sel in ['text="NextGen CEC"',
                        ':text("NextGen CEC")',
                        'button:has-text("NextGen CEC")',
                        'a:has-text("NextGen CEC")']:
                loc = frame.locator(sel).first
                try:
                    if await loc.count() > 0 and await loc.is_visible():
                        await loc.click()
                        clicked = True
                        logger.info("Clicked NextGen CEC using: %s", sel)
                        break
                except Exception:
                    continue

            if not clicked:
                logger.info("NextGen CEC click result: not found using standard selectors")

            await asyncio.sleep(3)
            await self._screenshot(page, "catalog_nextgen")
            return True

        except Exception as exc:
            logger.error("Catalog navigation error: %s", exc)
            return False

    # ── Image selection ────────────────────────────────────────────── #

    async def _select_image(self, page, image_name: str) -> bool:
        """Find the VM image in the catalog table and click its Actions -> Start new reservation."""
        try:
            frame = self._get_main_frame(page)

            logger.info("Waiting for image table to settle...")
            await asyncio.sleep(6)
            await self._screenshot(page, "before_image_search")

            normalized_image = " ".join((image_name or "").split())
            # Dynamically derive search terms from the image name
            # e.g. "Q1 26 MAR PUB Ubuntu 24.04" → ["Q1 26 MAR PUB Ubuntu 24.04", "Ubuntu 24.04", "Ubuntu 24", "Ubuntu"]
            strict_terms = _extract_os_search_terms(normalized_image)

            # Extract bare OS name (e.g. "Ubuntu") for relaxed fallback searches
            _os_match = _re.search(r'([A-Za-z]+)\s+\d', normalized_image)
            bare_os = _os_match.group(1) if _os_match else ""

            async def _find_candidate_row(terms: list[str], max_rows: int = 140):
                rows = frame.locator('tr, div[role="row"]')
                count = min(await rows.count(), max_rows)
                for i in range(count):
                    row = rows.nth(i)
                    try:
                        row_text = " ".join((await row.inner_text(timeout=1200)).split())
                    except Exception:
                        continue
                    if not row_text:
                        continue
                    lower = row_text.lower()
                    # Skip obvious header/pseudo rows.
                    if (
                        lower in {"name", "actions", "description"}
                        or ("name" in lower and "description" in lower and "actions" in lower)
                        or "bulk operation" in lower
                    ):
                        continue
                    if any(term.lower() in lower for term in terms):
                        return row, i, row_text
                return None, -1, ""

            # Prefer filtering by search box (name column search in catalog).
            # IMPORTANT: The Nexus page has a GLOBAL search bar at the top
            # (placeholder="Search") which navigates away from the catalog.
            # We must only use the catalog-specific "Search by name" input
            # inside the iframe.  Try the iframe first with retries, and
            # only fall back to page-level with catalog-specific selectors.

            # Selectors safe for the iframe (catalog context).
            _catalog_search_selectors = [
                'input[placeholder*="Search by name" i]',
                'input[placeholder*="Search" i]',
                'input[placeholder*="name" i]',
                'input[type="search"]',
                'input[aria-label*="search" i]',
            ]
            # Selectors safe for page context — exclude generic "Search"
            # which matches the global Nexus search bar.
            _page_safe_search_selectors = [
                'input[placeholder*="Search by name" i]',
            ]

            search_box = None

            # Try the iframe first (with up to 3 retries to allow render).
            for retry in range(3):
                for sel in _catalog_search_selectors:
                    loc = frame.locator(sel).first
                    try:
                        if await loc.count() > 0 and await loc.is_visible():
                            search_box = loc
                            logger.info("Found catalog search box in iframe: %s (attempt %d)",
                                        sel, retry + 1)
                            break
                    except Exception:
                        continue
                if search_box:
                    break
                await asyncio.sleep(2)

            # Fall back to page-level with ONLY catalog-specific selectors.
            if not search_box:
                for sel in _page_safe_search_selectors:
                    loc = page.locator(sel).first
                    try:
                        if await loc.count() > 0 and await loc.is_visible():
                            search_box = loc
                            logger.info("Found catalog search box at page level: %s", sel)
                            break
                    except Exception:
                        continue

            if not search_box:
                logger.info("No catalog search box found — will use scroll-based scan")

            if search_box:
                # Use the same dynamically derived terms for the search box,
                # plus the bare OS name as a last-resort search term
                search_terms = list(strict_terms)
                if bare_os and bare_os.lower() not in {t.lower() for t in search_terms}:
                    search_terms.append(bare_os)
                for term in search_terms:
                    if not term:
                        continue
                    try:
                        await search_box.click()
                        await search_box.fill(term)
                        # Do NOT press Enter — catalog search is a live filter.
                        # Pressing Enter can trigger global search / page navigation.
                        logger.info("Catalog search term: '%s'", term)
                        await asyncio.sleep(3)
                        row, idx, row_text = await _find_candidate_row(strict_terms)
                        if row is None and bare_os and term.lower() == bare_os.lower():
                            row, idx, row_text = await _find_candidate_row([bare_os])
                        if row is not None:
                            logger.info("Found image row after search at row %d: %s", idx, row_text[:160])
                            await row.scroll_into_view_if_needed()
                            await asyncio.sleep(0.5)
                            if await self._click_action_in_row(page, frame, row, idx):
                                return True
                    except Exception as e:
                        logger.debug("Search term '%s' failed: %s", term, e)
                # Clear the search box after all terms tried so scroll-scan sees full list
                try:
                    await search_box.click()
                    await search_box.fill("")
                    await asyncio.sleep(2)
                except Exception:
                    pass

            # Safety: if a search accidentally navigated away from the catalog,
            # go back so the scroll-scan sees the real catalog table.
            try:
                current_url = page.url
                if "dri-portal" not in current_url and "nexus" not in current_url.lower():
                    logger.warning("Search may have navigated away (url=%s). Going back.", current_url)
                    await page.go_back()
                    await asyncio.sleep(5)
                    frame = self._get_main_frame(page)  # re-acquire frame
            except Exception as nav_err:
                logger.debug("Recovery navigation failed: %s", nav_err)

            # If not found yet, scroll the iframe area and keep scanning visible rows.
            logger.info("Image row not yet visible. Scanning while scrolling...")
            iframe = page.locator('iframe[src*="dri-portal"]').first
            box = None
            try:
                if await iframe.count() > 0:
                    box = await iframe.bounding_box()
            except Exception:
                box = None

            for attempt in range(16):
                row, idx, row_text = await _find_candidate_row(strict_terms)
                if row is not None:
                    logger.info("Found image row during scroll attempt %d at row %d: %s", attempt + 1, idx, row_text[:160])
                    await row.scroll_into_view_if_needed()
                    await asyncio.sleep(0.5)
                    if await self._click_action_in_row(page, frame, row, idx):
                        return True

                if box:
                    await page.mouse.move(box["x"] + (box["width"] / 2), box["y"] + (box["height"] * 0.75))
                    await page.mouse.wheel(0, 1100)
                else:
                    await page.keyboard.press("PageDown")
                await asyncio.sleep(1)

            # Final relaxed pass (OS-name-only fallback) in case version token differs.
            relaxed_term = bare_os if bare_os else "ubuntu"
            row, idx, row_text = await _find_candidate_row([relaxed_term])
            if row is not None:
                logger.info("Found relaxed '%s' row at row %d: %s", relaxed_term, idx, row_text[:160])
                await row.scroll_into_view_if_needed()
                await asyncio.sleep(0.5)
                if await self._click_action_in_row(page, frame, row, idx):
                    return True

            # Debug snapshot of visible names when still not found.
            rows = frame.locator('tr, div[role="row"]')
            sample_names = []
            for i in range(min(await rows.count(), 14)):
                r = rows.nth(i)
                try:
                    txt = " ".join((await r.inner_text(timeout=800)).split())
                except Exception:
                    continue
                low = txt.lower()
                if txt and "description" not in low and "actions" not in low and "name" not in low:
                    sample_names.append(txt[:90])
            if sample_names:
                logger.info("Visible catalog sample: %s", sample_names)

            logger.warning("Image '%s' not found in table after search + scroll", image_name)
            return False

        except Exception as exc:
            logger.error("Image selection error: %s", exc)
            return False

    async def _click_action_in_row(self, page, frame, row, row_index: int) -> bool:
        """Helper method to click the action button in a table row."""
        try:
            async def _form_visible() -> bool:
                for ctx in [frame, page]:
                    for sel in [
                        'input[name="reservationName"]',
                        'input[placeholder*="Reservation" i]',
                        'input[placeholder*="name" i]',
                        'text=/Create a new Reservation/i',
                        'button:has-text("Create reservation")',
                    ]:
                        loc = ctx.locator(sel).first
                        if await loc.count() > 0 and await loc.is_visible():
                            return True
                return False

            async def _click_menu_start_item() -> bool:
                for f in [frame, page]:
                    for menu_sel in [
                        'li:has-text("Start new reservation")',
                        'li:has-text("Create reservation")',
                        'li:has-text("Reserve")',
                        'div[role="menuitem"]:has-text("Start new reservation")',
                        'span:has-text("Start new reservation")',
                        'button:has-text("Start new reservation")',
                    ]:
                        item = f.locator(menu_sel).first
                        try:
                            if await item.count() > 0 and await item.is_visible():
                                await item.click()
                                logger.info("Clicked menu item: %s", menu_sel)
                                await asyncio.sleep(2)
                                return await _form_visible()
                        except Exception:
                            continue
                return False

            # 1) Direct selectors first.
            for direct_sel in [
                'button[title*="Start new reservation" i]',
                'button[aria-label*="Start new reservation" i]',
                'a[title*="Start new reservation" i]',
                'button[title*="Create reservation" i]',
                'button[aria-label*="Create reservation" i]',
            ]:
                btn = row.locator(direct_sel).first
                try:
                    if await btn.count() > 0 and await btn.is_visible():
                        await btn.click()
                        logger.info("Clicked direct reservation action using: %s", direct_sel)
                        await asyncio.sleep(2)
                        if await _form_visible() or await _click_menu_start_item():
                            return True
                        # Explicit reservation controls are valid handoff points; form may render with delay.
                        return True
                except Exception:
                    continue

            # 2) Focus on the Actions column (last cell), then click candidates from right to left.
            scopes = []
            for cell_sel in [
                'td:last-child',
                'td:nth-last-child(1)',
                '[role="gridcell"]:last-child',
                '[role="cell"]:last-child',
            ]:
                cell = row.locator(cell_sel).first
                try:
                    if await cell.count() > 0:
                        scopes.append(cell)
                        break
                except Exception:
                    continue

            # Explicit last-cell fallback when css :last-child doesn't match as expected.
            if not scopes:
                cells = row.locator('td, [role="gridcell"], [role="cell"]')
                try:
                    c = await cells.count()
                    if c > 0:
                        scopes.append(cells.nth(c - 1))
                except Exception:
                    pass

            if not scopes:
                scopes = [row]

            # 2a) Try obvious action controls in Actions cell first (left-most icon is usually start/create).
            for scope in scopes:
                for direct_action_sel in [
                    '[title*="Start new reservation" i]',
                    '[aria-label*="Start new reservation" i]',
                    '[title*="Create reservation" i]',
                    '[aria-label*="Create reservation" i]',
                    'a, button, [role="button"], i, svg',
                ]:
                    targets = scope.locator(direct_action_sel)
                    t_count = await targets.count()
                    if t_count == 0:
                        continue
                    for idx in range(min(t_count, 6)):
                        t = targets.nth(idx)
                        try:
                            if not await t.is_visible():
                                continue
                            await t.click(force=True)
                            await asyncio.sleep(1.5)
                            if await _form_visible() or await _click_menu_start_item():
                                logger.info("Clicked action control idx=%d using '%s' in row %d", idx, direct_action_sel, row_index)
                                return True
                            if "start new reservation" in direct_action_sel.lower() or "create reservation" in direct_action_sel.lower():
                                logger.info("Clicked explicit reservation control idx=%d using '%s' in row %d; waiting for form in next step", idx, direct_action_sel, row_index)
                                return True
                        except Exception:
                            continue

            # 2a) First try coordinate clicks in the right-most row area (Actions icon strip).
            try:
                for scope in scopes:
                    box = await scope.bounding_box()
                    if not box:
                        continue
                    # Click across the action-icon strip from left to right.
                    for frac in [0.18, 0.32, 0.46, 0.60, 0.74, 0.88]:
                        x = box["x"] + (box["width"] * frac)
                        y = box["y"] + (box["height"] / 2)
                        await page.mouse.click(x, y)
                        await asyncio.sleep(1.5)
                        if await _form_visible() or await _click_menu_start_item():
                            logger.info("Clicked Actions cell by coordinates in row %d", row_index)
                            return True
            except Exception as e:
                logger.debug("Coordinate click fallback failed for row %d: %s", row_index, e)

            for scope in scopes:
                # In Actions cell, we primarily want icon/button controls, not plain text spans.
                clickables = scope.locator('button, a, [role="button"], i, svg')
                count = await clickables.count()
                if count == 0:
                    continue
                logger.info("Found %d action candidates in row %d", count, row_index)

                # Try from left-to-right first; in Nexus screenshot, start reservation icon is first.
                for idx in range(0, count):
                    btn = clickables.nth(idx)
                    try:
                        if not await btn.is_visible():
                            continue
                        btn_text = ""
                        try:
                            btn_text = (await btn.inner_text()).strip()
                        except Exception:
                            pass
                        btn_label = await btn.get_attribute("title") or await btn.get_attribute("aria-label") or ""

                        # Skip obvious name-link clicks (e.g., image title anchors).
                        if "ubuntu" in btn_text.lower() and "reservation" not in btn_text.lower() and "create" not in btn_text.lower():
                            continue

                        logger.info("Trying action candidate idx=%d text='%s' label='%s'", idx, btn_text[:40], btn_label)

                        await btn.click(force=True)
                        await asyncio.sleep(2)
                        if await _form_visible() or await _click_menu_start_item():
                            return True
                    except Exception as e:
                        logger.debug("Could not click action candidate %d: %s", idx, e)
                        continue

            # 3) Fallback: open details panel from image name and trigger reservation from panel.
            try:
                for name_sel in ['td:first-child a', '[role="gridcell"]:first-child a', 'a:has-text("Ubuntu")', 'a']:
                    name_link = row.locator(name_sel).first
                    if await name_link.count() > 0 and await name_link.is_visible():
                        await name_link.click()
                        logger.info("Opened image details panel using: %s", name_sel)
                        await asyncio.sleep(2)
                        break

                for f in [frame, page]:
                    for panel_sel in [
                        'button:has-text("Start new reservation")',
                        'button:has-text("Create reservation")',
                        'a:has-text("Start new reservation")',
                        'a:has-text("Create reservation")',
                        '[title*="Start new reservation" i]',
                        '[aria-label*="Start new reservation" i]',
                        '[title*="Create reservation" i]',
                        '[aria-label*="Create reservation" i]',
                    ]:
                        ctrl = f.locator(panel_sel).first
                        try:
                            if await ctrl.count() > 0 and await ctrl.is_visible():
                                await ctrl.click()
                                logger.info("Clicked reservation control from details panel: %s", panel_sel)
                                await asyncio.sleep(2)
                                if await _form_visible() or await _click_menu_start_item():
                                    return True
                                # Details-panel create/start click can transition asynchronously.
                                if "reservation" in panel_sel.lower() or "create" in panel_sel.lower() or "start" in panel_sel.lower():
                                    return True
                        except Exception:
                            continue
            except Exception as e:
                logger.debug("Details panel fallback failed for row %d: %s", row_index, e)

            return False
        except Exception as e:
            logger.error("Error in _click_action_in_row: %s", e)
            return False

    # ── New reservation ────────────────────────────────────────────── #

    async def _click_new_reservation(self, page) -> bool:
        # The flow after _select_image can land us on:
        #   A) The image details page with a "Create reservation" button, OR
        #   B) Directly on the modal form (if the action icon opened it).
        # We need to detect which state we're in, click the button if needed,
        # and wait for the actual modal form with input fields.
        try:
            frame = self._get_main_frame(page)

            async def _modal_form_visible() -> bool:
                """Check if the actual reservation modal with input fields is open."""
                # The modal has title "Create a new Reservation with ..." AND input fields.
                for ctx in [page, frame]:
                    title = ctx.locator('text=/Create a new Reservation/i').first
                    if await title.count() > 0 and await title.is_visible():
                        # Confirm there are actual input fields (not just the button on details page)
                        for inp_sel in ['input[type="text"]', 'input:not([type="hidden"])']:
                            inp = ctx.locator(inp_sel).first
                            if await inp.count() > 0 and await inp.is_visible():
                                return True
                return False

            # Quick check: is the modal already open?
            if await _modal_form_visible():
                logger.info("Reservation modal form is already open")
                return True

            # We're likely on the details page. Click "Create reservation" button to open the modal.
            clicked = False
            for ctx in [page, frame]:
                for btn_sel in [
                    'button:has-text("Create reservation")',
                    'a:has-text("Create reservation")',
                    '[role="button"]:has-text("Create reservation")',
                    'button:has-text("Start new reservation")',
                ]:
                    btn = ctx.locator(btn_sel).first
                    try:
                        if await btn.count() > 0 and await btn.is_visible():
                            await btn.click()
                            logger.info("Clicked '%s' to open reservation modal", btn_sel)
                            clicked = True
                            break
                    except Exception:
                        continue
                if clicked:
                    break

            if not clicked:
                logger.warning("Could not find 'Create reservation' button on details page")

            # Wait for the actual modal form to appear (up to 30s).
            logger.info("Waiting for reservation modal form to appear...")
            for _ in range(30):
                await asyncio.sleep(1)
                if await _modal_form_visible():
                    logger.info("Reservation modal form is open")
                    await asyncio.sleep(1)  # let it fully render
                    return True

            logger.warning("Failed to find reservation modal form after waiting.")
            await self._screenshot(page, "no_modal_form")
            if os.environ.get("PWDEBUG") == "1":
                await page.pause()
            return False
        except Exception as exc:
            logger.error("Error opening reservation form: %s", exc)
            return False

    async def _fill_and_submit(self, page, req: NexusReservationRequest) -> bool:
        try:
            frame = self._get_main_frame(page)
            ctx = frame

            # The reservation form can render either inside the iframe or at page root.
            frame_name = frame.locator('input[name="reservationName"]').first
            page_name = page.locator('input[name="reservationName"]').first
            frame_modal = frame.locator('text=/Create a new Reservation/i').first
            page_modal = page.locator('text=/Create a new Reservation/i').first
            if (
                (await frame_name.count() == 0 or not await frame_name.is_visible())
                and (await frame_modal.count() == 0 or not await frame_modal.is_visible())
            ) and (
                await page_name.count() > 0 and await page_name.is_visible()
                or (await page_modal.count() > 0 and await page_modal.is_visible())
            ):
                ctx = page

            modal_title = ctx.locator('text=/Create a new Reservation/i').first
            modal_create_btn = ctx.locator(
                'button:has-text("Create reservation"), a:has-text("Create reservation"), [role="button"]:has-text("Create reservation")'
            ).first
            in_modal = (
                (await modal_title.count() > 0 and await modal_title.is_visible())
                or (await modal_create_btn.count() > 0 and await modal_create_btn.is_visible())
            )
            dialog = None
            # Try multiple dialog selectors across both frame and page contexts.
            for dialog_ctx in [ctx, frame, page]:
                for dialog_sel in [
                    '[role="dialog"]',
                    'mat-dialog-container',
                    '.mat-dialog-container',
                    '.cdk-overlay-pane:has(mat-dialog-container)',
                    '.cdk-overlay-pane:has([role="dialog"])',
                ]:
                    try:
                        d = dialog_ctx.locator(dialog_sel).first
                        if await d.count() > 0 and await d.is_visible():
                            dialog = d
                            logger.info("Found dialog with selector: %s", dialog_sel)
                            break
                    except Exception:
                        continue
                if dialog:
                    break
            scope = dialog if dialog else ctx

            def _safe_label_regex(label: str) -> str:
                return label.replace(" ", "\\s+")

            async def _is_mat_select(element) -> bool:
                """Check if an element is an Angular Material mat-select (dropdown)."""
                try:
                    tag = await element.evaluate("el => el.tagName.toLowerCase()")
                    if tag == "mat-select":
                        return True
                    role = await element.get_attribute("role")
                    if role == "combobox" and tag != "input":
                        return True
                except Exception:
                    pass
                return False

            async def _select_mat_option(mat_select, option_text: str) -> bool:
                """Click a mat-select to open the dropdown, then select an option."""
                try:
                    await mat_select.click()
                    await asyncio.sleep(1)
                    # mat-select opens an overlay panel with mat-option elements
                    for option_ctx in [page, frame, scope]:
                        for option_sel in [
                            f'mat-option:has-text("{option_text}")',
                            f'[role="option"]:has-text("{option_text}")',
                            f'span.mat-option-text:has-text("{option_text}")',
                            f'li:has-text("{option_text}")',
                        ]:
                            opt = option_ctx.locator(option_sel).first
                            try:
                                if await opt.count() > 0 and await opt.is_visible():
                                    await opt.click()
                                    await asyncio.sleep(0.5)
                                    return True
                            except Exception:
                                continue
                    # Fallback: try partial match on visible options
                    for option_ctx in [page, frame]:
                        opts = option_ctx.locator('mat-option, [role="option"]')
                        count = await opts.count()
                        for i in range(count):
                            o = opts.nth(i)
                            try:
                                text = await o.inner_text()
                                if option_text.lower() in text.lower():
                                    await o.click()
                                    await asyncio.sleep(0.5)
                                    return True
                            except Exception:
                                continue
                    logger.warning("Could not find option '%s' in mat-select dropdown", option_text)
                    # Press Escape to close the dropdown panel
                    await page.keyboard.press("Escape")
                    return False
                except Exception as e:
                    logger.warning("Error selecting mat-option '%s': %s", option_text, e)
                    return False

            async def _fill_or_select(element, value: str) -> bool:
                """Fill an input or select a mat-option depending on element type."""
                if await _is_mat_select(element):
                    return await _select_mat_option(element, value)
                else:
                    # Click first to focus, then fill, then dispatch events
                    # to ensure Angular Material change detection picks it up.
                    try:
                        await element.click()
                        await asyncio.sleep(0.3)
                    except Exception:
                        pass
                    await element.fill(value)
                    # Verify the fill took effect
                    try:
                        actual = await element.input_value()
                        if actual == value:
                            return True
                    except Exception:
                        pass
                    # Fallback: use JS to set value and dispatch native events
                    logger.info("fill() may not have taken effect, using JS fallback for value: %s", value[:40])
                    try:
                        await element.evaluate(
                            """(el, val) => {
                                el.value = val;
                                el.dispatchEvent(new Event('input', {bubbles: true}));
                                el.dispatchEvent(new Event('change', {bubbles: true}));
                                el.dispatchEvent(new Event('blur', {bubbles: true}));
                            }""",
                            value,
                        )
                        await asyncio.sleep(0.3)
                    except Exception as e:
                        logger.debug("JS fill fallback failed: %s", e)
                    return True

            async def _locate_input_by_label(label_text: str):
                # Try direct "for" binding first.
                lbl = scope.locator(f'label:has-text("{label_text}")').first
                if await lbl.count() > 0 and await lbl.is_visible():
                    for_id = await lbl.get_attribute("for")
                    if for_id:
                        inp = scope.locator(f"#{for_id}").first
                        if await inp.count() > 0:
                            return inp
                    # Fallback: first input following that label.
                    inp = scope.locator(
                        f'xpath=.//label[contains(normalize-space(.),"{label_text}")]/following::input[1]'
                    ).first
                    if await inp.count() > 0:
                        return inp

                # Text fallback for stylized labels.
                lbl_like = scope.locator(f'text=/{_safe_label_regex(label_text)}/i').first
                if await lbl_like.count() > 0 and await lbl_like.is_visible():
                    inp = lbl_like.locator('xpath=following::input[1]').first
                    if await inp.count() > 0:
                        return inp
                return None

            # Name
            name_loc = scope.locator('input[name="reservationName"]').first
            if await name_loc.count() == 0:
                located = await _locate_input_by_label("Reservation name")
                if located is not None:
                    name_loc = located
            if await name_loc.count() == 0:
                name_loc = scope.locator(
                    'xpath=.//*[contains(translate(normalize-space(.), "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"), "reservation name")]/following::input[1]'
                ).first
            if await name_loc.count() == 0:
                name_loc = scope.locator('input[placeholder*="Reservation name" i], input[aria-label*="Reservation name" i]').first
            if await name_loc.count() == 0:
                name_loc = scope.locator('input[placeholder*="name" i], input[type="text"], input').first
            if await name_loc.count() == 0 and in_modal:
                # Last resort inside modal: first visible editable input.
                all_inputs = scope.locator('input:not([type="hidden"]):not([disabled])')
                for i in range(min(await all_inputs.count(), 8)):
                    cand = all_inputs.nth(i)
                    try:
                        if await cand.is_visible():
                            name_loc = cand
                            break
                    except Exception:
                        continue
            if await name_loc.count() > 0 and await name_loc.is_visible():
                await _fill_or_select(name_loc, req.reservation_name)
                # Verify the reservation name was actually filled
                try:
                    actual_val = await name_loc.input_value()
                    if not actual_val:
                        logger.warning("Reservation name field appears empty after fill, trying type()")
                        await name_loc.click()
                        await name_loc.press("Control+a")
                        await name_loc.type(req.reservation_name, delay=50)
                except Exception:
                    pass
                logger.info("Filled reservation name: %s", req.reservation_name)

            # Location — may be a mat-select dropdown or an input
            loc_input = await _locate_input_by_label("Location")
            if loc_input is None:
                # Try mat-select by known ID pattern or fallback selectors
                for sel in [
                    'mat-select[id*="location" i]',
                    '[role="combobox"][id*="location" i]',
                    'input[placeholder*="Location" i]',
                    'div:has-text("Location") input',
                ]:
                    loc_candidate = scope.locator(sel).first
                    try:
                        if await loc_candidate.count() > 0 and await loc_candidate.is_visible():
                            loc_input = loc_candidate
                            break
                    except Exception:
                        continue
            if loc_input is not None and await loc_input.count() > 0 and await loc_input.is_visible():
                if await _is_mat_select(loc_input):
                    await _select_mat_option(loc_input, req.location)
                    logger.info("Selected location from mat-select: %s", req.location)
                else:
                    await loc_input.fill(req.location)
                    await asyncio.sleep(1)
                    option = scope.locator(f'li:has-text("{req.location}")').first
                    try:
                        if await option.count() > 0 and await option.is_visible():
                            await option.click()
                    except Exception:
                        pass
                    logger.info("Selected location: %s", req.location)

            # Group — may be a mat-select dropdown or an input
            group_input = await _locate_input_by_label("Group")
            if group_input is None:
                for sel in [
                    'mat-select[id*="group" i]',
                    '[role="combobox"][id*="group" i]',
                    'input[placeholder*="Group" i]',
                    'div:has-text("Group") input',
                ]:
                    grp_candidate = scope.locator(sel).first
                    try:
                        if await grp_candidate.count() > 0 and await grp_candidate.is_visible():
                            group_input = grp_candidate
                            break
                    except Exception:
                        continue
            if group_input is not None and await group_input.count() > 0 and await group_input.is_visible():
                if await _is_mat_select(group_input):
                    await _select_mat_option(group_input, req.group_name)
                    logger.info("Selected group from mat-select: %s", req.group_name)
                else:
                    await group_input.fill(req.group_name)
                    await asyncio.sleep(1)
                    option = scope.locator(f'li:has-text("{req.group_name}")').first
                    try:
                        if await option.count() > 0 and await option.is_visible():
                            await option.click()
                    except Exception:
                        pass
                    logger.info("Selected group: %s", req.group_name)

            # Fill other standard inputs by label text
            filled = 0
            label_map = {
                "Reservation Name": req.reservation_name,
                "Group": req.group_name,
                "Location": req.location,
                "Description": req.description,
                "Machine Name": req.machine_name,
            }
            for label_text, value in label_map.items():
                if not value:
                    continue
                try:
                    lbl = scope.locator(f'label:has-text("{label_text}")').first
                    if await lbl.count() > 0:
                        for_id = await lbl.get_attribute("for")
                        if for_id:
                            inp = scope.locator(f"#{for_id}")
                            if await inp.count() > 0:
                                await _fill_or_select(inp, value)
                                filled += 1
                except Exception:
                    pass

            logger.info("Filled %d form fields", filled)

            # Check for form validation errors before submit
            for err_sel in ['mat-error', '.mat-error', '.mat-form-field-invalid']:
                errs = scope.locator(err_sel)
                err_count = await errs.count()
                if err_count > 0:
                    for i in range(err_count):
                        try:
                            err_text = await errs.nth(i).inner_text()
                            if err_text.strip():
                                logger.warning("Form validation error: %s", err_text.strip())
                        except Exception:
                            pass

            # Scroll dialog to bottom to ensure submit button is in view
            try:
                if dialog and await dialog.count() > 0:
                    await dialog.evaluate("el => el.scrollTop = el.scrollHeight")
                    await asyncio.sleep(0.5)
            except Exception:
                pass

            # Submit
            submit_selectors = [
                'button:has-text("Create reservation")',
                'button:has-text("Submit")',
                'button:has-text("Create")',
                'button:has-text("Reserve")',
                'button:has-text("Save")',
                'button[type="submit"]',
                'input[type="submit"]',
            ]

            async def _check_modal_closed() -> bool:
                """Check if the modal has closed (submit succeeded)."""
                still_open = False
                try:
                    if await modal_title.count() > 0 and await modal_title.is_visible():
                        still_open = True
                except Exception:
                    pass
                try:
                    if await modal_create_btn.count() > 0 and await modal_create_btn.is_visible():
                        still_open = True
                except Exception:
                    pass
                return not still_open

            async def _check_success_indicators() -> bool:
                """Check multiple success indicators across page and frame."""
                for check_ctx in [ctx, page, frame]:
                    for success_sel in [
                        'text=/Reservation created|success|submitted/i',
                        'text=/reservation.*created/i',
                        'text=/successfully/i',
                        '.mat-snack-bar-container',
                        'snack-bar-container',
                        '.cdk-overlay-container:has-text("success")',
                        '.cdk-overlay-container:has-text("created")',
                        'simple-snack-bar',
                    ]:
                        try:
                            s = check_ctx.locator(success_sel).first
                            if await s.count() > 0 and await s.is_visible():
                                return True
                        except Exception:
                            continue
                return False

            async def _check_url_changed(original_url: str) -> bool:
                """Check if the page URL changed (navigation after submit)."""
                try:
                    current = page.url
                    if current != original_url and "reservation" in current.lower():
                        return True
                except Exception:
                    pass
                return False

            pre_submit_url = page.url

            for sel in submit_selectors:
                loc = scope.locator(sel).first
                if await loc.count() > 0 and await loc.is_visible():
                    # Check if button is disabled
                    is_disabled = False
                    try:
                        disabled_attr = await loc.get_attribute("disabled")
                        aria_disabled = await loc.get_attribute("aria-disabled")
                        is_disabled = disabled_attr is not None or aria_disabled == "true"
                    except Exception:
                        pass
                    if is_disabled:
                        logger.warning("Submit button found but is disabled — checking for validation errors")
                        await self._screenshot(page, "submit_disabled")
                        continue

                    await loc.scroll_into_view_if_needed()
                    await asyncio.sleep(0.5)
                    await loc.click()
                    logger.info("Clicked submit button: %s", sel)

                    # Wait for server response (up to 30s)
                    for wait_sec in range(30):
                        await asyncio.sleep(1)
                        if in_modal and await _check_modal_closed():
                            logger.info("Modal closed after %ds — submit succeeded", wait_sec + 1)
                            return True
                        if await _check_success_indicators():
                            logger.info("Detected success indicator after %ds", wait_sec + 1)
                            return True
                        if await _check_url_changed(pre_submit_url):
                            logger.info("URL changed after %ds — submit succeeded", wait_sec + 1)
                            return True

                    # If modal still open, try force-click and then JS click
                    if in_modal:
                        for click_label, click_fn in [
                            ("force-click", lambda: loc.click(force=True)),
                            ("JS click", lambda: loc.evaluate("el => el.click()")),
                        ]:
                            try:
                                await click_fn()
                                logger.info("Retrying submit with %s", click_label)
                                for retry_sec in range(10):
                                    await asyncio.sleep(1)
                                    if await _check_modal_closed():
                                        logger.info("Modal closed after %s (%ds)", click_label, retry_sec + 1)
                                        return True
                                    if await _check_success_indicators():
                                        logger.info("Success indicator after %s (%ds)", click_label, retry_sec + 1)
                                        return True
                                    if await _check_url_changed(pre_submit_url):
                                        logger.info("URL changed after %s (%ds)", click_label, retry_sec + 1)
                                        return True
                            except Exception:
                                pass

                    # Log any validation errors after submit attempt
                    has_validation_errors = False
                    for err_sel in ['mat-error', '.mat-error', '.mat-form-field-invalid']:
                        errs = scope.locator(err_sel)
                        try:
                            err_count = await errs.count()
                            for i in range(err_count):
                                err_text = await errs.nth(i).inner_text()
                                if err_text.strip():
                                    logger.warning("Post-submit validation error: %s", err_text.strip())
                                    has_validation_errors = True
                        except Exception:
                            pass

                    if has_validation_errors:
                        logger.warning("Submit failed due to validation errors")
                        return False

                    # Final check: if no validation errors and button was clicked,
                    # the submit may have succeeded but the UI just didn't change
                    # as expected. Do one last check after a longer wait.
                    logger.info("No validation errors found. Waiting 15s more for async response...")
                    await asyncio.sleep(15)
                    if in_modal and await _check_modal_closed():
                        logger.info("Modal closed after extended wait — submit succeeded")
                        return True
                    if await _check_success_indicators():
                        logger.info("Success indicator found after extended wait")
                        return True
                    if await _check_url_changed(pre_submit_url):
                        logger.info("URL changed after extended wait — submit succeeded")
                        return True

                    logger.warning("Submit clicked but success could not be verified")
                    return False

            logger.warning("Submit button not found")
            return False
        except Exception as exc:
            logger.error("Submit error: %s", exc)
            return False

    # ── Provisioning wait + VM IP extraction ─────────────────────── #

    async def _dismiss_toast(self, page) -> None:
        """Dismiss the success toast popup ('OK' button) if visible."""
        for ctx in [page, self._get_main_frame(page)]:
            for sel in [
                'button:has-text("OK")',
                'button:has-text("Ok")',
                'button:has-text("Close")',
            ]:
                try:
                    btn = ctx.locator(sel).first
                    if await btn.count() > 0 and await btn.is_visible():
                        await btn.click()
                        logger.info("Dismissed toast using: %s", sel)
                        await asyncio.sleep(1)
                        return
                except Exception:
                    continue

    @staticmethod
    def _stdin_has_input() -> bool:
        """Non-blocking check whether stdin has data ready to read."""
        try:
            ready, _, _ = select.select([sys.stdin], [], [], 0)
            return bool(ready)
        except Exception:
            return False

    @staticmethod
    def _read_stdin_line() -> str:
        """Read one line from stdin (blocking) and return it stripped."""
        try:
            return sys.stdin.readline().rstrip("\n").strip()
        except Exception:
            return ""

    @staticmethod
    def _prompt_extend_wait(timeout_secs: int = 60) -> bool:
        """Ask the user whether to extend the provisioning wait.

        Returns True if the user agrees, False otherwise.
        Uses select() so we don't block forever.
        """
        sys.stdout.write(
            "\n  Wait 5 more minutes? (y/n) "
            f"(auto-skip in {timeout_secs}s): "
        )
        sys.stdout.flush()
        try:
            ready, _, _ = select.select([sys.stdin], [], [], timeout_secs)
            if ready:
                answer = sys.stdin.readline().rstrip("\n").strip().lower()
                return answer in ("y", "yes")
        except Exception:
            pass
        print()  # newline after timeout
        return False

    async def _navigate_to_reservation_details(self, page, reservation_name: str) -> bool:
        """Navigate to the reservation details page for the given reservation.

        Clicks Reservations top-tab → finds the reservation row → clicks it.
        Returns True if the reservation details page is loaded.
        """
        try:
            # Step 1: Click the Reservations top-tab
            clicked = False
            for ctx in [page, self._get_main_frame(page)]:
                for sel in [
                    'a:has-text("Reservations")',
                    'text="Reservations"',
                    ':text("Reservations")',
                    'button:has-text("Reservations")',
                ]:
                    try:
                        loc = ctx.locator(sel).first
                        if await loc.count() > 0 and await loc.is_visible():
                            await loc.click()
                            clicked = True
                            logger.info("Clicked Reservations tab using: %s", sel)
                            break
                    except Exception:
                        continue
                if clicked:
                    break

            if not clicked:
                logger.warning("Could not click Reservations tab")
                return False

            await asyncio.sleep(5)

            # Step 2: Find and click the reservation row
            for ctx in [page, self._get_main_frame(page)]:
                try:
                    rows = ctx.locator("tr, div[role='row']")
                    count = min(await rows.count(), 50)
                    for i in range(count):
                        try:
                            row_text = await rows.nth(i).inner_text(timeout=1500)
                        except Exception:
                            continue
                        if reservation_name.lower() in row_text.lower():
                            row = rows.nth(i)
                            # Try clicking a link first, then the row itself
                            link = row.locator("a").first
                            try:
                                if await link.count() > 0:
                                    await link.click()
                                    logger.info("Clicked reservation link '%s' in row %d",
                                                reservation_name, i)
                                    await asyncio.sleep(5)
                                    return True
                            except Exception:
                                pass
                            try:
                                await row.click()
                                logger.info("Clicked reservation row %d", i)
                                await asyncio.sleep(5)
                                return True
                            except Exception:
                                continue
                except Exception:
                    continue

            logger.warning("Could not find reservation '%s' in list", reservation_name)
            return False

        except Exception as exc:
            logger.warning("Error navigating to reservation details: %s", exc)
            return False

    async def _read_reservation_status(self, page) -> tuple:
        """Read the reservation status and progress from the current page.

        Returns (status_text, progress_text) — both may be empty strings.
        Looks for status in label-value pairs and body text.
        """
        import re as _re

        status_text = ""
        progress_text = ""

        try:
            frame = self._get_main_frame(page)
            contexts = [page, frame]

            # Strategy A: Scan the full page body text for known status keywords
            # near the word "Status" (e.g. "Status  PROVISIONING" or "Status  ACTIVE")
            for ctx in contexts:
                try:
                    body = ""
                    if ctx is page:
                        body = await page.inner_text("body")
                    else:
                        body_loc = ctx.locator("body").first
                        if await body_loc.count() > 0:
                            body = await body_loc.inner_text()
                    if not body:
                        continue

                    # Look for "Status" followed by a known keyword
                    status_match = _re.search(
                        r'Status\s+(PROVISIONING|ACTIVE|RUNNING|READY|COMPLETED|DONE|FAILED|ERROR)',
                        body, _re.IGNORECASE,
                    )
                    if status_match:
                        status_text = status_match.group(1).upper()
                        logger.debug("Found status via body scan: %s", status_text)

                    # Look for progress text like "Create - In Progress | 2/4 Tasks"
                    progress_match = _re.search(
                        r'(Create\s*[-–]\s*(?:In Progress|Completed)[^|]*\|\s*\d+/\d+\s*Tasks)',
                        body, _re.IGNORECASE,
                    )
                    if progress_match:
                        progress_text = progress_match.group(1).strip()

                    if not progress_text:
                        tasks_match = _re.search(r'(\d+/\d+\s*Tasks)', body, _re.IGNORECASE)
                        if tasks_match:
                            progress_text = tasks_match.group(1).strip()

                    if status_text:
                        break
                except Exception:
                    continue

            # Strategy B (fallback): Detect status via locator text matching
            if not status_text:
                for status_keyword in [
                    "PROVISIONING", "ACTIVE", "RUNNING", "READY",
                    "COMPLETED", "DONE", "FAILED", "ERROR",
                ]:
                    if status_text:
                        break
                    for ctx in contexts:
                        try:
                            loc = ctx.locator(f'text="{status_keyword}"').first
                            if await loc.count() > 0 and await loc.is_visible():
                                status_text = status_keyword
                                break
                        except Exception:
                            continue

        except Exception as e:
            logger.debug("Error reading reservation status: %s", e)

        return status_text, progress_text

    async def _wait_for_provisioning(
        self, page, reservation_name: str, timeout_minutes: int = 25,
    ) -> str:
        """Poll the reservation details page until provisioning completes.

        Returns the VM IP address if found, or empty string.
        The browser stays open during the entire wait.

        Interactive controls during the wait:
          - Type 'skip' + Enter to stop waiting immediately
          - When the initial timeout expires, you'll be offered a 5-min extension
        """
        poll_interval = 30  # seconds between status checks
        extension_minutes = 5
        remaining_minutes = timeout_minutes
        terminal_statuses = {"active", "running", "ready", "completed", "done"}

        logger.info(
            "Waiting up to %d minutes for provisioning (polling every %ds) …",
            remaining_minutes, poll_interval,
        )
        print(f"\n  ⏳ Waiting for VM provisioning to complete (up to {remaining_minutes} min) …")
        print(f"     Polling every {poll_interval}s — browser stays open.")
        print(f"     Type 'skip' + Enter at any time to stop waiting.\n")

        total_elapsed = 0  # track total seconds elapsed across extensions

        # ── CRITICAL: Navigate to the reservation details page first ──
        # After submitting the form and dismissing the toast, the browser
        # often returns to the Catalog page.  We need to be on the
        # reservation details page to read status and progress.
        on_details = False
        for nav_attempt in range(3):
            if await self._navigate_to_reservation_details(page, reservation_name):
                on_details = True
                await self._screenshot(page, "provisioning_on_details")
                break
            logger.warning("Failed to navigate to reservation details (attempt %d/3)", nav_attempt + 1)
            await asyncio.sleep(3)

        if not on_details:
            logger.warning("Could not navigate to reservation details — polling will use current page")

        while remaining_minutes > 0:
            max_polls = (remaining_minutes * 60) // poll_interval

            for poll in range(1, max_polls + 1):
                # ── Non-blocking stdin check: let user skip ──
                if self._stdin_has_input():
                    user_line = self._read_stdin_line()
                    if user_line.lower() in ("skip", "s", "quit", "q"):
                        logger.info("User requested skip — stopping provisioning wait")
                        print("\n  Skipping provisioning wait (user requested).")
                        await self._screenshot(page, "provisioning_skipped")
                        vm_ip = await self._extract_vm_ip(page, reservation_name)
                        return vm_ip
                    elif user_line:
                        print(f"     (unrecognised input: '{user_line}' — type 'skip' to stop waiting)")

                # ── Read status from the reservation details page ──
                status_text, progress_text = await self._read_reservation_status(page)

                # If status is still unknown, we may have navigated away.
                # Try to get back to the reservation details page.
                if not status_text and on_details:
                    try:
                        body = await page.inner_text("body")
                        if reservation_name.lower() not in body.lower():
                            logger.info("Reservation name not visible — re-navigating to details")
                            if await self._navigate_to_reservation_details(page, reservation_name):
                                await asyncio.sleep(2)
                                status_text, progress_text = await self._read_reservation_status(page)
                    except Exception:
                        pass

                total_elapsed += poll_interval
                elapsed_min = total_elapsed // 60
                elapsed_sec = total_elapsed % 60
                logger.info(
                    "Poll [%dm%02ds]: status=%s  progress=%s",
                    elapsed_min, elapsed_sec,
                    status_text or "unknown", progress_text or "n/a",
                )
                print(
                    f"     [{elapsed_min}m{elapsed_sec:02d}s] Status: {status_text or 'unknown'}"
                    + (f"  |  {progress_text}" if progress_text else ""),
                    flush=True,
                )

                # Check for terminal status
                if status_text.lower() in terminal_statuses:
                    logger.info("Provisioning completed — status: %s", status_text)
                    print(f"\n  ✅ VM provisioning completed! Status: {status_text}")
                    await self._screenshot(page, "provisioning_complete")
                    vm_ip = await self._extract_vm_ip(page, reservation_name)
                    return vm_ip

                # Check for failure
                if status_text.lower() in {"failed", "error"}:
                    logger.error("Provisioning failed — status: %s", status_text)
                    print(f"\n  ❌ Provisioning failed! Status: {status_text}")
                    await self._screenshot(page, "provisioning_failed")
                    return ""

                # Take periodic screenshots (every 5 polls ≈ 2.5 min)
                if poll % 5 == 0:
                    await self._screenshot(page, f"provisioning_poll_{total_elapsed}s")

                # Click Refresh if available to get latest status
                if poll % 4 == 0:
                    try:
                        for ctx in [page, self._get_main_frame(page)]:
                            refresh_btn = ctx.locator('button:has-text("Refresh")').first
                            if await refresh_btn.count() > 0 and await refresh_btn.is_visible():
                                await refresh_btn.click()
                                logger.info("Clicked Refresh button")
                                await asyncio.sleep(3)
                                break
                    except Exception:
                        pass

                await asyncio.sleep(poll_interval)

            # ── Timeout reached for this window — offer extension ──
            logger.warning(
                "Provisioning not done after %d total seconds", total_elapsed,
            )
            await self._screenshot(page, "provisioning_timeout")
            print(f"\n  ⚠️  Provisioning has not completed after {total_elapsed // 60} min.")

            if self._prompt_extend_wait(timeout_secs=60):
                remaining_minutes = extension_minutes
                logger.info("User extended wait by %d minutes", extension_minutes)
                print(f"\n  ⏳ Extending wait by {extension_minutes} minutes …\n")
            else:
                logger.info("User declined extension — ending wait")
                print("  Ending provisioning wait.")
                break

        # Final attempt to extract IP even if not completed
        vm_ip = await self._extract_vm_ip(page, reservation_name)
        return vm_ip

    async def _extract_vm_ip(self, page, reservation_name: str = "") -> str:
        """Try to extract the VM IP address.

        Strategies (tried in order):
        0. Navigate to the Reservations list → open the specific reservation
           → scan detail tabs (Machines, Resources, Network, IP Reservations)
        1. Scan the current page body + iframe for labelled IPs
        2. Click the 'IP Reservations' tab on the current page
        3. Click the 'Action log' tab on the current page
        4. Last resort — any IP on the page
        """
        import re

        ip_pattern = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

        def _is_valid_vm_ip(ip: str) -> bool:
            """Return True if ip looks like a plausible VM address."""
            parts = ip.split(".")
            if len(parts) != 4:
                return False
            if not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
                return False
            return not ip.startswith(("127.", "0.", "169.254.", "255."))

        # ── Strategy 0: Navigate into the reservation details page ────
        if reservation_name:
            ip = await self._extract_ip_from_reservation_page(
                page, reservation_name, ip_pattern, _is_valid_vm_ip,
            )
            if ip:
                return ip

        # ── Strategy 1: Scan current page body + iframe for IPs ───────
        try:
            bodies = []
            try:
                bodies.append(await page.inner_text("body"))
            except Exception:
                pass
            try:
                frame = self._get_main_frame(page)
                frame_body = frame.locator("body, .reservation-details, .mat-card").first
                if await frame_body.count() > 0:
                    bodies.append(await frame_body.inner_text())
            except Exception:
                pass
            try:
                full_text = await page.evaluate("""
                    () => {
                        let text = document.body.innerText || '';
                        const iframes = document.querySelectorAll('iframe');
                        for (const iframe of iframes) {
                            try { text += ' ' + (iframe.contentDocument?.body?.innerText || ''); } catch(e) {}
                        }
                        return text;
                    }
                """)
                if full_text:
                    bodies.append(full_text)
            except Exception:
                pass
            body = " ".join(bodies)
            ip_label_match = re.search(
                r"(?:IP\s*(?:Address|address)?|ip_address)\s*[:\s]+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})",
                body, re.IGNORECASE,
            )
            if ip_label_match:
                ip = ip_label_match.group(1)
                if _is_valid_vm_ip(ip):
                    logger.info("Found VM IP from label: %s", ip)
                    return ip
        except Exception:
            pass

        # ── Strategy 2: Click 'IP Reservations' tab ──────────────────
        try:
            for ctx in [page, self._get_main_frame(page)]:
                ip_tab = ctx.locator('text="IP Reservations"').first
                if await ip_tab.count() > 0 and await ip_tab.is_visible():
                    await ip_tab.click()
                    logger.info("Clicked 'IP Reservations' tab")
                    await asyncio.sleep(3)
                    await self._screenshot(page, "ip_reservations_tab")

                    tab_body = await page.inner_text("body")
                    for ip in ip_pattern.findall(tab_body):
                        if _is_valid_vm_ip(ip):
                            logger.info("Found VM IP from IP Reservations tab: %s", ip)
                            return ip
                    break
        except Exception as e:
            logger.debug("IP Reservations tab error: %s", e)

        # ── Strategy 3: Check Action log tab ─────────────────────────
        try:
            for ctx in [page, self._get_main_frame(page)]:
                action_tab = ctx.locator('text="Action log"').first
                if await action_tab.count() > 0 and await action_tab.is_visible():
                    await action_tab.click()
                    logger.info("Clicked 'Action log' tab")
                    await asyncio.sleep(3)
                    await self._screenshot(page, "action_log_tab")

                    tab_body = await page.inner_text("body")
                    for ip in ip_pattern.findall(tab_body):
                        if _is_valid_vm_ip(ip):
                            logger.info("Found VM IP from Action log tab: %s", ip)
                            return ip
                    break
        except Exception as e:
            logger.debug("Action log tab error: %s", e)

        # ── Strategy 4: Last resort — any IP on page ────────────────
        try:
            body = await page.inner_text("body")
            for ip in ip_pattern.findall(body):
                if _is_valid_vm_ip(ip):
                    logger.info("Found candidate VM IP: %s", ip)
                    return ip
        except Exception:
            pass

        logger.warning("Could not auto-detect VM IP address")
        return ""

    async def _extract_ip_from_reservation_page(
        self, page, reservation_name: str, ip_pattern, is_valid_ip,
    ) -> str:
        """Navigate to the Reservations list, open the named reservation,
        and look for the VM IP across its detail tabs and the top-level
        IP Reservations tab.

        Returns the IP string if found, or empty string.
        """
        try:
            logger.info("Strategy 0: navigating to reservation '%s' to find VM IP", reservation_name)

            # Use the shared navigation helper to get to the reservation details page.
            if not await self._navigate_to_reservation_details(page, reservation_name):
                logger.info("Could not navigate to reservation details for IP extraction")
                # Still try the top-level IP Reservations tab below
            else:
                await self._screenshot(page, "ip_reservation_details")

                # Scroll down to reveal any hidden content on the details page
                for _ in range(3):
                    await page.keyboard.press("PageDown")
                    await asyncio.sleep(1)
                await page.keyboard.press("Home")
                await asyncio.sleep(1)

                # Scan whatever page we're on now
                ip = await self._scan_page_for_ip(page, ip_pattern, is_valid_ip)
                if ip:
                    logger.info("Found VM IP on reservation details page: %s", ip)
                    return ip

                # Click through detail tabs and scan each
                detail_tabs = [
                    "Action log", "Machines", "Resources", "Network",
                    "IP Reservations", "Details", "Summary", "Overview",
                ]
                for tab_name in detail_tabs:
                    tab_clicked = False
                    for ctx in [page, self._get_main_frame(page)]:
                        if tab_clicked:
                            break
                        for sel in [
                            f'text="{tab_name}"',
                            f'a:has-text("{tab_name}")',
                            f'button:has-text("{tab_name}")',
                            f'[role="tab"]:has-text("{tab_name}")',
                        ]:
                            try:
                                tab_loc = ctx.locator(sel).first
                                if await tab_loc.count() > 0 and await tab_loc.is_visible():
                                    await tab_loc.click()
                                    tab_clicked = True
                                    logger.info("Clicked tab '%s' using: %s", tab_name, sel)
                                    await asyncio.sleep(3)

                                    # Scroll to reveal all content in tab
                                    for _ in range(2):
                                        await page.keyboard.press("PageDown")
                                        await asyncio.sleep(0.5)
                                    await page.keyboard.press("Home")

                                    await self._screenshot(page, f"ip_tab_{tab_name.lower().replace(' ', '_')}")

                                    ip = await self._scan_page_for_ip(page, ip_pattern, is_valid_ip)
                                    if ip:
                                        logger.info("Found VM IP on '%s' tab: %s", tab_name, ip)
                                        return ip
                                    break
                            except Exception:
                                continue

            # ── Strategy: Check the top-level "IP Reservations" nav tab ──
            # This is a separate section in the Nexus portal (not a tab on
            # the reservation details page) that may list IP assignments.
            try:
                logger.info("Checking top-level IP Reservations tab for VM IP")
                ip_res_clicked = False
                for sel in [
                    'a:has-text("IP Reservations")',
                    'text="IP Reservations"',
                    ':text("IP Reservations")',
                ]:
                    try:
                        # Use page context — the top nav is not in an iframe
                        loc = page.locator(sel).first
                        if await loc.count() > 0 and await loc.is_visible():
                            await loc.click()
                            ip_res_clicked = True
                            logger.info("Clicked top-level 'IP Reservations' tab")
                            break
                    except Exception:
                        continue

                if ip_res_clicked:
                    await asyncio.sleep(5)

                    # Try to search/filter for the reservation name.
                    # Use specific selectors to avoid the global Nexus search bar.
                    for search_sel in [
                        'input[placeholder*="Search by"]',
                        'input[placeholder*="id, name"]',
                        'input[placeholder*="ilter"]',
                    ]:
                        try:
                            search_box = page.locator(search_sel).first
                            if await search_box.count() > 0 and await search_box.is_visible():
                                await search_box.fill(reservation_name)
                                logger.info("Searched IP Reservations for '%s'", reservation_name)
                                await asyncio.sleep(3)
                                break
                        except Exception:
                            continue

                    await self._screenshot(page, "ip_reservations_top_tab")

                    ip = await self._scan_page_for_ip(page, ip_pattern, is_valid_ip)
                    if ip:
                        logger.info("Found VM IP from top-level IP Reservations: %s", ip)
                        return ip
            except Exception as e:
                logger.debug("Top-level IP Reservations tab error: %s", e)

            logger.info("No VM IP found in reservation details for '%s'", reservation_name)
            return ""

        except Exception as exc:
            logger.warning("Error navigating to reservation for IP: %s", exc)
            return ""

    async def _scan_page_for_ip(self, page, ip_pattern, is_valid_ip) -> str:
        """Scan the current page body + iframe for a valid VM IP address."""
        texts = []
        try:
            texts.append(await page.inner_text("body"))
        except Exception:
            pass
        try:
            frame = self._get_main_frame(page)
            frame_el = frame.locator("body").first
            if await frame_el.count() > 0:
                texts.append(await frame_el.inner_text())
        except Exception:
            pass
        combined = " ".join(texts)

        # Prefer labelled IPs (e.g. "IP Address: 10.x.x.x")
        import re
        label_match = re.search(
            r"(?:IP\s*(?:Address|address)?|ip_address|IP:|ip:)\s*[:\s]*"
            r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})",
            combined, re.IGNORECASE,
        )
        if label_match and is_valid_ip(label_match.group(1)):
            return label_match.group(1)

        # Fall back to any valid IP
        for ip in ip_pattern.findall(combined):
            if is_valid_ip(ip):
                return ip
        return ""

    # ── Helpers ────────────────────────────────────────────────────── #

    async def _wait_for_spa(self, page, max_seconds: int = 15):
        """Poll until the SPA body has visible text."""
        for _ in range(max_seconds):
            text = (await page.inner_text("body")).strip()
            if text:
                return
            await asyncio.sleep(1)

    async def _screenshot(self, page, label: str) -> str:
        path = f"{SCREENSHOT_DIR}/nexus_{label}_{int(time.time())}.png"
        try:
            await page.screenshot(path=path, full_page=True)
            logger.info("Screenshot: %s", path)
        except Exception:
            path = ""
        return path
