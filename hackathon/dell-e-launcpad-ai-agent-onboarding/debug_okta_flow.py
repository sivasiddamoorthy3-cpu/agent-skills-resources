#!/usr/bin/env python3
"""Debug the Okta SSO redirect flow step by step with screenshots."""

import asyncio
import logging
import os
import subprocess
import time

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
logger = logging.getLogger(__name__)

NEXUS_URL = os.getenv("NEXUS_API_URL")
USERNAME = os.getenv("NEXUS_USERNAME")
PASSWORD = os.getenv("NEXUS_PASSWORD")


async def main():
    from playwright.async_api import async_playwright

    # Start Xvfb
    xvfb = subprocess.Popen(
        ["Xvfb", ":99", "-screen", "0", "1280x720x24", "-ac"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    os.environ["DISPLAY"] = ":99"
    time.sleep(0.5)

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
            page = await context.new_page()

            # Track all URL changes
            page.on("framenavigated", lambda frame: logger.info(
                "NAV → %s", frame.url[:150] if frame == page.main_frame else ""
            ))

            # Step 1: Go to Nexus
            print(f"\n1. Navigating to {NEXUS_URL}")
            await page.goto(NEXUS_URL, wait_until="domcontentloaded", timeout=30_000)

            # Wait for SPA
            for i in range(15):
                if (await page.inner_text("body")).strip():
                    break
                await asyncio.sleep(1)
            await page.screenshot(path="/tmp/debug_01_landing.png", full_page=True)
            print(f"   URL: {page.url}")

            # Step 2: Click Sign In
            print("\n2. Clicking Sign In …")
            btn = page.locator('button.MuiButton-containedPrimary:has-text("Sign In")')
            await btn.wait_for(state="visible", timeout=8_000)
            await btn.click()

            # Wait for Okta page
            await page.wait_for_load_state("domcontentloaded", timeout=20_000)
            for i in range(20):
                for sel in ['input[name="identifier"]', 'input[name="username"]']:
                    loc = page.locator(sel).first
                    if await loc.count() > 0 and await loc.is_visible():
                        break
                else:
                    await asyncio.sleep(1)
                    continue
                break

            await page.screenshot(path="/tmp/debug_02_okta_initial.png", full_page=True)
            print(f"   URL: {page.url}")

            # Step 3: Fill email
            print(f"\n3. Filling email: {USERNAME}")
            for sel in ['input[name="identifier"]', 'input[name="username"]',
                        'input[type="email"]']:
                loc = page.locator(sel).first
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.fill(USERNAME)
                    print(f"   Used selector: {sel}")
                    break

            await page.screenshot(path="/tmp/debug_03_email_filled.png", full_page=True)

            # Step 4: Click Next and watch redirects
            print("\n4. Clicking Next — watching redirects for 30s …")
            for sel in ['input[type="submit"][value="Next"]',
                        'button:has-text("Next")',
                        'input[type="submit"]']:
                loc = page.locator(sel).first
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.click()
                    print(f"   Clicked: {sel}")
                    break

            # Watch the redirect chain
            for i in range(30):
                await asyncio.sleep(1)
                url = page.url
                title = await page.title()
                body_preview = (await page.inner_text("body"))[:100].replace("\n", " ")
                print(f"   [{i+1}s] URL: {url[:100]}")
                print(f"         Title: {title}")
                print(f"         Body: {body_preview}")

                # Take screenshots at key moments
                if i in [0, 2, 5, 10, 15, 20, 25, 29]:
                    await page.screenshot(
                        path=f"/tmp/debug_04_after_next_{i}s.png", full_page=True
                    )

                # Check for password field
                for psel in ['input[type="password"]', 'input[name="passwd"]',
                             'input[name="password"]', 'input[name="credentials.passcode"]']:
                    ploc = page.locator(psel).first
                    if await ploc.count() > 0:
                        visible = await ploc.is_visible()
                        print(f"   🔑 Password field found! selector={psel} visible={visible}")
                        if visible:
                            print(f"\n   ✅ Found password field at {i+1}s!")
                            await page.screenshot(
                                path="/tmp/debug_05_password_found.png", full_page=True
                            )
                            # Fill password
                            await ploc.fill(PASSWORD)
                            print("   Filled password")
                            await page.screenshot(
                                path="/tmp/debug_06_password_filled.png", full_page=True
                            )
                            # Look for submit
                            for ssel in ['input[type="submit"]', 'button:has-text("Sign in")',
                                         'button:has-text("Verify")']:
                                sloc = page.locator(ssel).first
                                if await sloc.count() > 0 and await sloc.is_visible():
                                    await sloc.click()
                                    print(f"   Clicked submit: {ssel}")
                                    break
                            await asyncio.sleep(10)
                            await page.screenshot(
                                path="/tmp/debug_07_after_submit.png", full_page=True
                            )
                            print(f"   Final URL: {page.url}")
                            await browser.close()
                            return

                # Check if we got redirected back to Nexus
                if "infrastructure-management" in url and "okta" not in url:
                    print(f"\n   ✅ Redirected back to Nexus at {i+1}s!")
                    await page.screenshot(
                        path="/tmp/debug_05_back_to_nexus.png", full_page=True
                    )
                    break

            # Dump final page HTML for debugging
            html = await page.content()
            with open("/tmp/debug_final_page.html", "w") as f:
                f.write(html)
            print(f"\n   Final HTML saved to /tmp/debug_final_page.html")
            print(f"   Final URL: {page.url}")

            await browser.close()
    finally:
        xvfb.terminate()
        xvfb.wait(timeout=5)


if __name__ == "__main__":
    asyncio.run(main())
