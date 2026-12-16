"""One-off diagnostic: verify the prod (https://one.atko.ai/) login + chat
flow, where login is a fingerprint/passkey prompt a human must complete on
the real device — Playwright cannot (and should not try to) automate an
OS-level biometric dialog. Opens a REAL visible browser, navigates to prod,
clicks through to the sign-in entry point, then waits (long timeout) for a
human to complete the fingerprint prompt. Once the chat page loads, sends
one form_verification prompt to confirm the round-trip works.

Standalone — not part of the pytest suite. Delete after use.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from playwright.async_api import async_playwright

from bot_tests.okta_one.utils.response_capture import send_chat_message, wait_for_bot_response
from bot_tests.okta_one.self_healing import resolve_locator

BASE_URL = "https://one.atko.ai/"
SCREENSHOT_DIR = Path(__file__).resolve().parents[4] / "reports" / "screenshots" / "prod_login_diag"
DATA_FILE = Path(__file__).parent / "test_data.json"


async def main() -> None:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    case = json.load(open(DATA_FILE))[0]
    print(f"Using test case: {case['test_id']} — {case['prompt'][:80]}...")

    # Prod enforces a device-trust/compliance check (Okta Verify / Chrome
    # Enterprise device management) that a fresh, unenrolled Playwright
    # Chromium instance fails ("Your device doesn't meet the security
    # requirements..."). Launching against the actual installed Chrome
    # binary (channel="chrome", not Playwright's bundled Chromium) is what
    # satisfies the device-trust check — a dedicated, separate profile
    # directory works fine for this (no need to touch/quit the user's live
    # default Chrome profile).
    chrome_profile_dir = str(Path.home() / ".okta_one_prod_diag_chrome_profile")

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            chrome_profile_dir,
            channel="chrome",
            headless=False,
            viewport={"width": 1920, "height": 1080},
        )
        page = context.pages[0] if context.pages else await context.new_page()

        print(f"\n[1/4] Navigating to {BASE_URL} ...")
        await page.goto(BASE_URL, wait_until="load", timeout=60_000)
        await page.screenshot(path=str(SCREENSHOT_DIR / "01_landing.png"))
        print(f"      landed on -> {page.url}")

        print("\n[2/4] Looking for a sign-in entry point ...")
        try:
            btn = await resolve_locator(
                page,
                key="prod_login.entry_button",
                candidates=[
                    'role=button[name="Continue with Okta"]',
                    "button:has-text('Continue with Okta')",
                    "button:has-text('Sign in')",
                    "a:has-text('Sign in')",
                ],
                description="the sign-in entry point on the prod Okta One landing page",
                screenshot_dir=SCREENSHOT_DIR,
                timeout_ms=30_000,
            )
            await page.screenshot(path=str(SCREENSHOT_DIR / "02_before_click.png"))
            await btn.click()
            print("      clicked sign-in entry point")
        except Exception as e:
            print(f"      could not find/click a sign-in entry point automatically: {e}")
            print("      (this may be fine if prod redirects straight to the fingerprint prompt)")

        await page.screenshot(path=str(SCREENSHOT_DIR / "03_after_click.png"))
        print(f"      current URL -> {page.url}")

        print(
            "\n[3/4] >>> ACTION NEEDED: complete the fingerprint/passkey prompt "
            "in the browser window now. <<<\n"
            "      Waiting up to 5 minutes for the chat page to load..."
        )
        try:
            await resolve_locator(
                page,
                key="chat.landing_textarea",
                candidates=["textarea[placeholder*='Ask']"],
                description="the chat input textarea on the Okta One landing/chat page after login",
                screenshot_dir=SCREENSHOT_DIR,
                timeout_ms=300_000,
            )
            print(f"      logged in -> {page.url}")
            await page.screenshot(path=str(SCREENSHOT_DIR / "04_logged_in.png"))
        except Exception as e:
            print(f"      TIMED OUT waiting for chat page: {e}")
            await page.screenshot(path=str(SCREENSHOT_DIR / "04_timeout.png"))
            print(f"      current URL -> {page.url}")
            print("\nStopping here — login flow did not complete. Browser stays open for inspection.")
            await asyncio.sleep(120)
            await context.close()
            return

        print(f"\n[4/4] Sending test prompt: {case['prompt'][:100]}...")
        sent = await send_chat_message(page, case["prompt"], screenshot_dir=SCREENSHOT_DIR)
        if not sent:
            print("      FAILED to send chat message")
        else:
            response = await wait_for_bot_response(page, screenshot_dir=SCREENSHOT_DIR, timeout_ms=90_000)
            print(f"\n--- Bot response ---\n{response}\n--------------------")

        print(f"\nDone. Screenshots saved to: {SCREENSHOT_DIR}")
        print("Browser will stay open for 60s for manual inspection...")
        await asyncio.sleep(60)
        await context.close()


if __name__ == "__main__":
    asyncio.run(main())
