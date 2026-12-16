"""Auth0 MFA handler — submits OTP on the Auth0 MFA challenge page.

Reusable for any bot that uses Auth0 as an identity provider with
TOTP-based MFA enabled.

Usage:
    from tdi_ai_testing.ui.auth0_mfa import Auth0MfaHandler

    mfa = Auth0MfaHandler(page, experience_host="experience.clouditude.com")
    await mfa.handle_if_prompted(totp_seed="DKFE47RTEJRLNLZR")
"""

from __future__ import annotations

import re

from playwright.async_api import Page, TimeoutError as PWTimeout

from tdi_ai_testing.utils.totp_helper import get_totp_code, seconds_until_next_window


class Auth0MfaHandler:
    """Handles Auth0 MFA challenge page if it appears during login."""

    # Auth0's wrong/expired-code errors (apostrophe-free for quote-style safety).
    _OTP_ERROR_RE = re.compile(
        r"invalid|incorrect|try again|wrong|not valid", re.IGNORECASE
    )
    _OTP_MAX_ATTEMPTS = 3

    def __init__(self, page: Page, experience_host: str):
        self.page = page
        self.experience_host = experience_host

    async def handle_if_prompted(self, totp_seed: str, support_host: str = "") -> bool:
        """Submit Auth0 OTP if on the MFA page. Returns True if MFA was handled."""
        if self.experience_host not in self.page.url or "mfa" not in self.page.url:
            return False

        print(f"  [login] Auth0 MFA page → {self.page.url}", flush=True)

        if "mfa-detect-browser-capabilities" in self.page.url:
            try:
                await self.page.wait_for_url(
                    lambda u: "mfa-otp-challenge" in u or (support_host and support_host in u),
                    timeout=15_000,
                )
            except PWTimeout:
                pass

        if "mfa-otp-challenge" not in self.page.url:
            return False

        # Wait for the input FIRST, then generate the code — generating before the
        # input renders can stale the code while we wait. Then apply the same
        # window-aware + retry-on-rejection logic as the Okta TOTP step (Okta
        # invalidates a tried code, so each retry waits for a fresh window).
        otp_input = self.page.locator(
            "input[type='text'], input[type='number'], input[name='code'], input[name='otp']"
        ).first
        await otp_input.wait_for(state="visible", timeout=10_000)

        for attempt in range(1, self._OTP_MAX_ATTEMPTS + 1):
            # Proactive: never submit a code that's about to rotate (async-safe wait).
            _rem = seconds_until_next_window()
            if _rem < 8.0:
                await self.page.wait_for_timeout(int((_rem + 0.5) * 1000))
            otp = get_totp_code(totp_seed)
            await otp_input.fill("")
            await otp_input.fill(otp)
            try:
                submit = self.page.get_by_role(
                    "button", name=re.compile(r"(continue|verify|submit)", re.IGNORECASE)
                )
                await submit.wait_for(state="visible", timeout=3_000)
                await submit.click()
            except PWTimeout:
                await self.page.keyboard.press("Enter")

            # Accepted → we leave the mfa-otp-challenge page. Rejected → error shows.
            rejected = False
            for _ in range(12):
                await self.page.wait_for_timeout(500)
                if "mfa-otp-challenge" not in self.page.url:
                    print(f"  [login] submitted Auth0 OTP (attempt {attempt})", flush=True)
                    return True
                if await self._otp_error_visible():
                    rejected = True
                    break
            if not rejected:
                print(f"  [login] submitted Auth0 OTP (attempt {attempt}, unconfirmed)", flush=True)
                return True

            if attempt < self._OTP_MAX_ATTEMPTS:
                wait_s = seconds_until_next_window() + 0.5
                print(
                    f"  [login] Auth0 rejected OTP — waiting {wait_s:.0f}s for a fresh "
                    f"code (attempt {attempt}/{self._OTP_MAX_ATTEMPTS})",
                    flush=True,
                )
                await self.page.wait_for_timeout(int(wait_s * 1000))

        print("  [login] Auth0 OTP still rejected after all attempts", flush=True)
        return True

    async def _otp_error_visible(self) -> bool:
        """True if Auth0 is showing a wrong/expired-code error on the challenge page."""
        try:
            return await self.page.get_by_text(self._OTP_ERROR_RE).first.is_visible()
        except Exception:
            return False
