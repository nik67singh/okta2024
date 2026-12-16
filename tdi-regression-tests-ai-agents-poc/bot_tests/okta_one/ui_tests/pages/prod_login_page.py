"""Login page object for Okta One PROD — fingerprint/passkey login.

Production enforces two things dev/UAT don't:
1. A device-trust/compliance check (Okta Verify / Chrome Enterprise device
   management) that rejects Playwright's bundled, unenrolled Chromium —
   requires launching the real installed Chrome binary instead.
2. No username/password factor at all — sign-in is a fingerprint/passkey
   prompt completed by a human on the real device, which Playwright cannot
   (and should not try to) automate.

Confirmed working recipe (validated live against https://one.atko.ai/):
launch_persistent_context with channel="chrome" against a dedicated profile
directory, click through to the sign-in entry point, then wait (long
timeout) for a human to complete the fingerprint prompt.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

from playwright.async_api import BrowserContext, Page, Playwright

from bot_tests.okta_one.self_healing import resolve_locator

# Dedicated, separate from the user's live default Chrome profile — no need
# to quit their regular browser. Kept outside the repo so screenshots/state
# aren't accidentally committed.
PROD_CHROME_PROFILE_DIR = str(Path.home() / ".okta_one_prod_diag_chrome_profile")

# First-time login needs a human to physically complete the fingerprint/
# passkey prompt; a persisted profile may skip straight through on later
# runs, but keep the window generous regardless.
FINGERPRINT_TIMEOUT_MS = 300_000


async def launch_prod_context(p: Playwright, headless: bool = False) -> BrowserContext:
    """Launch the real Chrome binary against the dedicated prod profile.

    Must use channel="chrome" (not Playwright's bundled Chromium) — prod's
    device-trust check rejects unenrolled Chromium instances.
    """
    return await p.chromium.launch_persistent_context(
        PROD_CHROME_PROFILE_DIR,
        channel="chrome",
        headless=headless,
        viewport={"width": 1920, "height": 1080},
    )


class ProdLoginPage:
    """Handles fingerprint/passkey login to Okta One prod (no password)."""

    def __init__(self, page: Page, screenshot_dir: Path):
        self.page = page
        self.screenshot_dir = screenshot_dir
        self.healed_selectors: List[Dict] = []

    def _screenshot_path(self, name: str) -> str:
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        return str(self.screenshot_dir / f"{name}.png")

    async def login(self, base_url: str) -> None:
        """Navigate to prod, click through, wait for a human to complete
        the fingerprint/passkey prompt.
        """
        await self.page.goto(base_url, wait_until="load", timeout=60_000)
        await self.page.screenshot(path=self._screenshot_path("01_login_page"))

        try:
            btn = await resolve_locator(
                self.page,
                key="prod_login.entry_button",
                candidates=[
                    'role=button[name="Continue with Okta"]',
                    "button:has-text('Continue with Okta')",
                ],
                description="the sign-in entry point on the prod Okta One landing page",
                screenshot_dir=self.screenshot_dir,
                healed_selectors=self.healed_selectors,
                timeout_ms=30_000,
            )
            await btn.click()
        except Exception:
            # An already-authenticated persistent profile may skip straight
            # to the chat page without a sign-in button ever appearing.
            pass

        await self.page.screenshot(path=self._screenshot_path("02_after_click"))

        await resolve_locator(
            self.page,
            key="chat.landing_textarea",
            candidates=["textarea[placeholder*='Ask']"],
            description="the chat input textarea on the Okta One landing/chat page after login",
            screenshot_dir=self.screenshot_dir,
            healed_selectors=self.healed_selectors,
            timeout_ms=FINGERPRINT_TIMEOUT_MS,
        )
        await self.page.screenshot(path=self._screenshot_path("03_logged_in"))
