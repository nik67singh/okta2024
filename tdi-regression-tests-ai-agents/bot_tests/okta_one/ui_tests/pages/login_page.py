"""Login page object for Okta One — simple email + password form."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

from playwright.async_api import Page

from bot_tests.okta_one.self_healing import LocatorResolutionError, resolve_locator


class LoginPage:
    """Handles email/password login to Okta One (SSO, no MFA)."""

    def __init__(self, page: Page, screenshot_dir: Path):
        self.page = page
        self.screenshot_dir = screenshot_dir
        self.healed_selectors: List[Dict] = []

    def _screenshot_path(self, name: str) -> str:
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        return str(self.screenshot_dir / f"{name}.png")

    async def login(self, email: str, password: str, base_url: str) -> None:
        """Navigate to Okta One, click SSO, complete Okta login."""
        print(f"\n  [login] navigating to {base_url}", flush=True)
        await self.page.goto(base_url, wait_until="load", timeout=60_000)
        print(f"  [login] landed on → {self.page.url}", flush=True)

        await self._click_continue_with_okta()
        await self._submit_identifier(email)
        await self._submit_password(password)
        await self._wait_for_landing_page()
        await self._dismiss_welcome_popup()

    async def _click_continue_with_okta(self) -> None:
        btn = await resolve_locator(
            self.page,
            key="login.continue_with_okta_button",
            candidates=[
                'role=button[name="Continue with Okta"]',
                "button:has-text('Continue with Okta')",
            ],
            description="the 'Continue with Okta' button on the Okta One login page",
            screenshot_dir=self.screenshot_dir,
            healed_selectors=self.healed_selectors,
            timeout_ms=30_000,
        )
        await self.page.screenshot(path=self._screenshot_path("01_login_page"))
        async with self.page.expect_navigation(wait_until="domcontentloaded", timeout=30_000):
            await btn.click()
        print("  [login] clicked 'Continue with Okta'", flush=True)
        # Wait for Okta Sign-In Widget JS to fully load and attach handlers
        await self.page.wait_for_load_state("networkidle", timeout=30_000)
        print(f"  [login] redirected → {self.page.url}", flush=True)

    async def _submit_identifier(self, email: str) -> None:
        import asyncio

        id_input = await resolve_locator(
            self.page,
            key="login.identifier_input",
            candidates=["input[name='identifier']"],
            description="the username/email input field on the Okta sign-in page",
            screenshot_dir=self.screenshot_dir,
            healed_selectors=self.healed_selectors,
            timeout_ms=15_000,
        )
        await id_input.fill(email)
        await asyncio.sleep(1)
        await self.page.screenshot(path=self._screenshot_path("02_username_filled"))

        for attempt in range(3):
            if attempt > 0:
                await id_input.click()
                await id_input.fill("")
                await id_input.type(email, delay=50)
                await asyncio.sleep(1)

            if attempt == 0:
                await id_input.press("Enter")
            elif attempt == 1:
                await self.page.evaluate("""() => {
                    const btn = document.querySelector('input[type="submit"][value="Next"]')
                        || document.querySelector('input[type="submit"][value="Sign in"]')
                        || document.querySelector('[data-type="save"]')
                        || document.querySelector('input[type="submit"]');
                    if (btn) btn.click();
                }""")
            else:
                await self.page.evaluate("""() => {
                    const input = document.querySelector('input[name="identifier"]');
                    if (input && input.form) input.form.submit();
                }""")
            print(f"  [login] submitted identifier (attempt {attempt + 1})", flush=True)

            try:
                await resolve_locator(
                    self.page,
                    key="login.password_input",
                    candidates=["input[type='password']", "input[name='credentials.passcode']"],
                    description="the password input field on the Okta sign-in page",
                    screenshot_dir=self.screenshot_dir,
                    healed_selectors=self.healed_selectors,
                    timeout_ms=25_000,
                )
                print("  [login] password field appeared", flush=True)
                return
            except LocatorResolutionError:
                current_url = self.page.url
                page_title = await self.page.title()
                error_el = self.page.locator(".o-form-error-container, .infobox-error, [role='alert'], .alert-error").first
                error_text = ""
                if await error_el.count() > 0:
                    error_text = await error_el.text_content()
                visible_text = await self.page.locator("form").first.inner_text() if await self.page.locator("form").count() > 0 else ""
                print(f"  [login] attempt {attempt + 1} failed — URL: {current_url}", flush=True)
                print(f"  [login] page title: {page_title}", flush=True)
                if error_text:
                    print(f"  [login] ERROR on page: {error_text.strip()}", flush=True)
                if visible_text:
                    print(f"  [login] form text: {visible_text.strip()[:300]}", flush=True)

                if attempt < 2:
                    await self.page.screenshot(path=self._screenshot_path(f"DEBUG_attempt_{attempt + 1}_failed"))
                    await asyncio.sleep(3)
                else:
                    await self.page.screenshot(path=self._screenshot_path("ERROR_no_password_after_next"))
                    raise

    async def _submit_password(self, password: str) -> None:
        try:
            pw_input = await resolve_locator(
                self.page,
                key="login.password_input",
                candidates=["input[type='password']", "input[name='credentials.passcode']"],
                description="the password input field on the Okta sign-in page",
                screenshot_dir=self.screenshot_dir,
                healed_selectors=self.healed_selectors,
                timeout_ms=20_000,
            )
        except LocatorResolutionError:
            current_url = self.page.url
            page_title = await self.page.title()
            print(f"  [login] ERROR: Password field not found at {current_url}", flush=True)
            print(f"  [login] Page title: {page_title}", flush=True)
            await self.page.screenshot(path=self._screenshot_path("ERROR_no_password_field"))

            inputs = await self.page.locator("input").count()
            print(f"  [login] Input fields on page: {inputs}", flush=True)
            for i in range(min(inputs, 5)):
                input_elem = self.page.locator("input").nth(i)
                input_type = await input_elem.get_attribute("type")
                input_name = await input_elem.get_attribute("name")
                print(f"  [login] Input {i}: type={input_type}, name={input_name}", flush=True)

            raise

        await pw_input.fill(password)
        await self.page.screenshot(path=self._screenshot_path("03_password_filled"))

        verify_btn = await resolve_locator(
            self.page,
            key="login.verify_submit_button",
            candidates=[
                "input[type='submit'][value='Verify']",
                "input[type='submit'][value='Sign in']",
                "button:has-text('Verify')",
                "button:has-text('Sign in')",
            ],
            description="the Verify/Sign in submit button on the Okta password step",
            screenshot_dir=self.screenshot_dir,
            healed_selectors=self.healed_selectors,
            timeout_ms=10_000,
        )
        await verify_btn.click()
        print("  [login] submitted password", flush=True)

    async def _wait_for_landing_page(self) -> None:
        """Wait for redirect back to Okta One chat page."""
        await resolve_locator(
            self.page,
            key="chat.landing_textarea",
            candidates=["textarea[placeholder*='Ask']"],
            description="the chat input textarea on the Okta One landing/chat page after login",
            screenshot_dir=self.screenshot_dir,
            healed_selectors=self.healed_selectors,
            timeout_ms=60_000,
        )
        print(f"  [login] back on Okta One → {self.page.url}", flush=True)
        print("  [login] authenticated — chat page ready", flush=True)
        await self.page.screenshot(path=self._screenshot_path("04_logged_in"))

    async def _dismiss_welcome_popup(self) -> None:
        """Dismiss the first-run "Playwright, I am Dex" onboarding modal that
        appears over the chat page right after login on a fresh browser
        context (i.e. on essentially every test run, since each test gets
        its own brand-new context with no prior visit recorded). Left alone,
        it sits on top of the chat textarea — likely the real cause behind
        many "Loading element not found ... using fixed wait" warnings seen
        elsewhere, not a flaky/missing selector. Best-effort: if the popup
        doesn't appear this run, this is a no-op rather than a failure.
        """
        try:
            close_btn = await resolve_locator(
                self.page,
                key="chat.welcome_popup_close",
                candidates=[
                    'role=button[name="Close"]',
                    'button[aria-label="Close"]',
                    '[role="dialog"] button:has(svg)',
                ],
                description="the close (X) button on the 'Playwright, I am Dex' welcome/onboarding popup",
                screenshot_dir=self.screenshot_dir,
                healed_selectors=self.healed_selectors,
                timeout_ms=8_000,
            )
            await close_btn.click()
            print("  [login] dismissed welcome popup", flush=True)
            await self.page.screenshot(path=self._screenshot_path("05_welcome_popup_dismissed"))
        except LocatorResolutionError:
            print("  [login] no welcome popup appeared this run — nothing to dismiss", flush=True)
