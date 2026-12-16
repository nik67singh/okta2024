"""Okta SSO Login page object — reusable for any bot behind Okta SSO.

Handles:
  1. Navigate to entry URL
  2. Submit identifier (email)
  3. Submit password
  4. Submit TOTP (if prompted)
  5. Wait for SAML redirect
  6. Delegate to Auth0MfaHandler (if Auth0 MFA is in the flow)
  7. Wait for final landing page (handles frontdoor.jsp redirects)

Usage:
    from tdi_ai_testing.ui import OktaLoginPage

    # External CS (default mode): success = landing on support.<community_domain>
    login = OktaLoginPage(page, community_domain="clouditude.com")
    await login.login(LoginCredentials(email, password, totp_seed, auth0_totp_seed), entry_url)

    # Any other Okta-protected app: tell it what "logged in" looks like
    login = OktaLoginPage(page, success_url=lambda url: "one.uat.atko.ai/" in url)
    login = OktaLoginPage(page, is_logged_in=my_async_check)   # e.g. web_login.logged_in_check(app)

For Okta One and Studio, prefer ``tdi_ai_testing.ui.web_login`` (presets for both apps).

Requires:
    - playwright (async API)
    - tdi_ai_testing.utils.totp_helper
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Awaitable, Callable, Pattern, Union

from playwright.async_api import Page, TimeoutError as PWTimeout

from tdi_ai_testing.utils.totp_helper import get_totp_code, seconds_until_next_window
from tdi_ai_testing.ui.auth0_mfa import Auth0MfaHandler

# What a caller may pass as `success_url`: a substring, a compiled regex, or a predicate on the URL.
SuccessUrl = Union[str, Pattern[str], Callable[[str], bool]]
LoggedInCheck = Callable[[Page], Awaitable[bool]]


@dataclass
class LoginCredentials:
    """Credentials needed for the full login flow.

    ``totp_seed`` may be empty for users without an Okta TOTP factor (e.g. the Okta One
    shared test user). If Okta then asks for a code anyway, the login fails with a clear
    error instead of submitting a bogus one.
    """
    email: str
    password: str
    totp_seed: str = ""
    auth0_totp_seed: str | None = None


def _url_predicate(success_url: SuccessUrl) -> Callable[[str], bool]:
    if callable(success_url):
        return success_url
    if isinstance(success_url, str):
        return lambda url: success_url in url
    return lambda url: bool(success_url.search(url))


class OktaLoginPage:
    """Orchestrates Okta SSO login + optional Auth0 MFA.

    Two modes:
      * default (``community_domain`` only): the External CS flow, unchanged. It waits
        for the SAML redirect and for ``support.<community_domain>``.
      * generic (``success_url`` and/or ``is_logged_in`` given): any app behind Okta. No
        SAML wait, no support-host assumptions; it polls the given check until it's true
        or ``landing_timeout_s`` runs out (then raises with the URL it ended on).
    """

    def __init__(
        self,
        page: Page,
        community_domain: str | None = None,
        *,
        success_url: SuccessUrl | None = None,
        is_logged_in: LoggedInCheck | None = None,
        landing_timeout_s: int = 60,
        settle_ms: int = 3_000,
    ):
        if not community_domain and success_url is None and is_logged_in is None:
            raise ValueError("pass community_domain (External CS) or success_url / is_logged_in (any other app)")
        self.page = page
        self.community_domain = community_domain or ""
        self.support_host = f"support.{community_domain}" if community_domain else ""
        self.experience_host = f"experience.{community_domain}" if community_domain else ""
        self._auth0 = Auth0MfaHandler(page, self.experience_host)
        self._generic = success_url is not None or is_logged_in is not None
        self._success_url = _url_predicate(success_url) if success_url is not None else None
        self._is_logged_in = is_logged_in
        self._landing_timeout_s = landing_timeout_s
        self._settle_ms = settle_ms
        self._last_check_error = ""

    async def login(
        self,
        credentials: LoginCredentials,
        entry_url: str,
    ) -> None:
        """Execute the full login flow. Raises on timeout/failure."""
        page = self.page

        print(f"\n  [login] {credentials.email}", flush=True)
        await page.goto(entry_url, wait_until="domcontentloaded", timeout=30_000)
        print(f"  [login] landed on → {page.url}", flush=True)
        await self.complete_login_on_current_page(credentials)

    async def complete_login_on_current_page(self, credentials: LoginCredentials) -> None:
        """Run the Okta steps from the page the browser is on now (the Okta sign-in form).

        Use this when the app's own "Continue with Okta" step already took the browser
        to Okta (see ``okta_web_login``), instead of navigating to an entry URL first.
        """
        await self._submit_identifier(credentials.email)
        await self._submit_password(credentials.password)
        await self._submit_okta_totp(credentials.totp_seed)
        await self._wait_for_saml_redirect()

        if self.experience_host:
            auth0_seed = credentials.auth0_totp_seed or credentials.totp_seed
            await self._auth0.handle_if_prompted(auth0_seed, support_host=self.support_host)

        await self._wait_for_landing_page()

    async def _landing_reached(self) -> bool:
        if self._is_logged_in is not None:
            try:
                if not await self._is_logged_in(self.page):
                    return False
            except Exception as exc:  # e.g. page navigating mid-check: retry, but keep the reason
                self._last_check_error = f"{type(exc).__name__}: {str(exc)[:150]}"
                return False
        if self._success_url is not None and not self._success_url(self.page.url):
            return False
        return True

    async def _is_classic_form(self) -> bool:
        """Return True when the password field is already visible alongside the username.

        Classic Okta widget renders both fields on one page. OIE shows only
        the identifier first; the password appears on a separate step.
        """
        try:
            pw = self.page.locator(
                "input[name='password'], input[name='credentials.passcode'], input[type='password']"
            ).first
            return await pw.is_visible()
        except Exception:
            return False

    async def _select_password_method(self) -> bool:
        """Click the 'Password' Select link on OIE's method-selection page.

        OIE renders Select options as <a class="button select-factor link-button">
        (NOT <button>). The aria-label distinguishes them:
          aria-label="Select Google Authenticator."
          aria-label="Select Password."
        We click Password so the standard _submit_password step can continue.
        """
        try:
            # Primary: wait briefly for the Password aria-label link to appear.
            # Self-contained timeout means no external sleep is needed in the
            # caller — and if the method-selection page never loads the timeout
            # falls through cleanly instead of hanging.
            pwd_link = self.page.locator("a.select-factor[aria-label*='Password' i]").first
            try:
                await pwd_link.wait_for(state="visible", timeout=5_000)
                await pwd_link.click()
                print("  [login] OIE method selection — clicked Password (aria-label)", flush=True)
                return True
            except PWTimeout:
                pass  # method-selection page didn't appear — normal OIE flow

            # Fallback: all select-factor links present → Password is last one.
            all_links = self.page.locator("a.select-factor.link-button")
            count = await all_links.count()
            if count >= 2:
                await all_links.last.click()
                print("  [login] OIE method selection — clicked last select-factor link (Password)", flush=True)
                return True
            if count == 1:
                await all_links.first.click()
                print("  [login] OIE method selection — clicked sole select-factor link", flush=True)
                return True
        except Exception as exc:
            print(f"  [login] _select_password_method error: {exc}", flush=True)
        return False

    async def _submit_identifier(self, email: str) -> None:
        id_input = self.page.locator(
            "input[name='identifier'], input[name='username'], input[type='email']"
        ).first
        await id_input.wait_for(state="visible", timeout=15_000)
        await id_input.fill(email)
        # Classic form: password already visible — Tab to it, not Enter
        # (Enter submits the form with empty password on the classic widget).
        if await self._is_classic_form():
            print("  [login] classic sign-in form — tabbing to password", flush=True)
            await self.page.keyboard.press("Tab")
        else:
            await self.page.keyboard.press("Enter")
            # OIE may present a method-selection page after the identifier step.
            # _select_password_method waits internally for the link to appear.
            await self._select_password_method()
        print("  [login] submitted identifier", flush=True)

    async def _submit_password(self, password: str) -> None:
        pw_input = self.page.locator(
            "input[name='credentials.passcode'], input[name='password'], input[type='password']"
        ).first
        await pw_input.wait_for(state="visible", timeout=15_000)
        await pw_input.fill(password)
        # Classic form: click the explicit Sign In button; OIE uses Enter.
        sign_in_btn = self.page.locator(
            "input[type='submit'][value='Sign In'], button:has-text('Sign In')"
        ).first
        try:
            await sign_in_btn.wait_for(state="visible", timeout=2_000)
            await sign_in_btn.click()
            print("  [login] submitted password via Sign In button (classic form)", flush=True)
        except PWTimeout:
            await self.page.keyboard.press("Enter")
            print("  [login] submitted password", flush=True)

    # Okta's wrong/expired/already-used TOTP errors. Matched apostrophe-free so a
    # curly vs straight quote in "doesn't" can't break detection.
    _TOTP_ERROR_RE = re.compile(
        r"match our records|found some errors|please try again|invalid.*code|code.*invalid",
        re.IGNORECASE,
    )
    _TOTP_MAX_ATTEMPTS = 3

    async def _submit_okta_totp(self, totp_seed: str) -> None:
        """Submit the Okta TOTP, resilient to the 30s-window race and code reuse.

        Why this is not a one-shot ``.fill(get_totp_code()); click`` :
          - A code generated near a window boundary rotates before Okta validates
            it → "Your code doesn't match our records."
          - Okta invalidates a code once tried, so any retry that lands in the same
            window resubmits an already-consumed code → the same rejection.

        So: wait for a window with enough life before generating, submit, and on
        rejection wait for the NEXT window (guaranteeing a fresh, never-reused code)
        before retrying. This keeps the recovery inside the login step instead of
        relying on a whole-test retry.

        Not every org has an Okta TOTP step. Some (e.g. UAT) go straight from the
        password to the Auth0 MFA challenge — handled later by Auth0MfaHandler. The
        catch: Okta's password field ALSO uses name='credentials.passcode', so a bare
        match here can grab the lingering password input mid-transition and hang
        filling a TOTP into it. We therefore match only a NON-password passcode input
        (the real TOTP field is type=text); when none appears we cleanly no-op and let
        the Auth0 handler take the MFA.
        """
        try:
            totp_input = self.page.locator(
                "input[name='credentials.passcode']:not([type='password']), "
                "input[name='totp'], input[name='passCode']"
            ).first
            await totp_input.wait_for(state="visible", timeout=8_000)
        except PWTimeout:
            print("  [login] no Okta TOTP step (Auth0 MFA / SAML redirect next)", flush=True)
            return
        if not totp_seed:
            raise RuntimeError(
                "Okta asked for a TOTP code but no totp_seed was configured for this user "
                "(set the user's TOTP seed in its credentials secret, or use a user without TOTP)"
            )

        for attempt in range(1, self._TOTP_MAX_ATTEMPTS + 1):
            # Proactive: never submit a code that's about to rotate. Use the async
            # page wait (not time.sleep) so we don't block the event loop.
            _rem = seconds_until_next_window()
            if _rem < 8.0:
                await self.page.wait_for_timeout(int((_rem + 0.5) * 1000))
            code = get_totp_code(totp_seed)
            await totp_input.fill("")      # clear any prior (rejected) digits
            await totp_input.fill(code)
            verify_btn = self.page.get_by_role("button", name=re.compile(r"verify", re.IGNORECASE))
            try:
                await verify_btn.wait_for(state="visible", timeout=3_000)
                await verify_btn.click()
            except PWTimeout:
                await self.page.keyboard.press("Enter")

            # Resolve: either we leave the passcode page (accepted) or an error
            # banner appears (rejected). Poll up to ~6s so a slow runner that's
            # mid-navigation isn't mistaken for a rejection.
            rejected = False
            for _ in range(12):
                await self.page.wait_for_timeout(500)
                try:
                    still_on_totp = await totp_input.is_visible()
                except Exception:
                    still_on_totp = False
                if not still_on_totp:
                    print(f"  [login] submitted Okta TOTP (attempt {attempt})", flush=True)
                    return
                if await self._okta_totp_error_visible():
                    rejected = True
                    break
            if not rejected:
                # Still on the page but no explicit error — assume submitted and let
                # the SAML-redirect wait downstream decide.
                print(f"  [login] submitted Okta TOTP (attempt {attempt}, unconfirmed)", flush=True)
                return

            if attempt < self._TOTP_MAX_ATTEMPTS:
                wait_s = seconds_until_next_window() + 0.5
                print(
                    f"  [login] Okta rejected TOTP — waiting {wait_s:.0f}s for a fresh "
                    f"code (attempt {attempt}/{self._TOTP_MAX_ATTEMPTS})",
                    flush=True,
                )
                await self.page.wait_for_timeout(int(wait_s * 1000))

        print("  [login] Okta TOTP still rejected after all attempts", flush=True)

    async def _okta_totp_error_visible(self) -> bool:
        """True if Okta is showing a wrong/expired-code error on the TOTP screen."""
        try:
            return await self.page.get_by_text(self._TOTP_ERROR_RE).first.is_visible()
        except Exception:
            return False

    async def _wait_for_saml_redirect(self) -> None:
        if self._generic:
            return  # only the External CS (Salesforce) flow has a SAML hop to wait for
        try:
            await self.page.wait_for_url(
                lambda u: self.support_host in u or self.experience_host in u,
                timeout=30_000,
            )
        except PWTimeout:
            pass

    async def _handle_oauth_consent(self) -> bool:
        """Click 'Allow' on the intermittent Salesforce OAuth 'Allow Access?' screen.

        Salesforce shows this consent page (on a salesforce domain, not the support
        host) when the SF session was reset. If it isn't dismissed the redirect to
        the support site never completes and the landing-page wait times out.
        Strict no-op when the screen isn't present or we're already on the support
        host, so it's harmless for flows that never hit it.
        """
        if self.support_host in self.page.url:
            return False
        try:
            allow = self.page.locator(
                "input#oaapprove, input[value='Allow'], button:has-text('Allow')"
            ).first
            if await allow.count() == 0 or not await allow.is_visible():
                return False
            print("  [login] Salesforce OAuth 'Allow Access?' screen — clicking Allow", flush=True)
            await allow.click()
            return True
        except Exception:
            return False

    async def _wait_for_landing_page(self) -> None:
        """Wait for all SSO redirects to settle (frontdoor.jsp → final page).

        Polls for the support host while dismissing the intermittent Salesforce
        OAuth 'Allow Access?' consent screen if it appears — without this, a reset
        SF session leaves us stuck on the consent page and the wait times out.

        In generic mode it polls the caller's "logged in" check instead (see __init__).
        """
        if self._generic:
            await self._wait_for_generic_landing()
            return
        for _ in range(60):  # ~60s budget, matching the prior wait_for_url timeout
            if self.support_host in self.page.url:
                break
            await self._handle_oauth_consent()
            await self.page.wait_for_timeout(1_000)
        else:
            # Truly stuck — raise the familiar timeout rather than continue blindly.
            await self.page.wait_for_url(f"**{self.support_host}**", timeout=5_000)
        print(f"  [login] authenticated → {self.page.url}", flush=True)

        # The first support-host URL is usually a transient auth/redirect hop
        # (authcallback/dex, frontdoor.jsp, secur/...) that immediately bounces to the
        # real landing page. Wait for the URL to settle OFF those hops — load-stating
        # the redirecting page races the navigation and times out even though the page
        # ultimately loads fine.
        transient = ("frontdoor", "secur", "authcallback", "services/auth")
        if any(t in self.page.url for t in transient):
            print(f"  [login] settling redirect from {self.page.url} …", flush=True)
            try:
                await self.page.wait_for_url(
                    lambda url: self.support_host in url
                    and not any(t in url for t in transient),
                    timeout=30_000,
                )
            except PWTimeout:
                pass  # best-effort; page may have settled without a further URL change
        # Tolerant load-state: a hard wait here times out on the redirect chain and
        # aborts login even when the page is already up (the widget poll is the real
        # readiness gate downstream).
        try:
            await self.page.wait_for_load_state("domcontentloaded", timeout=15_000)
        except PWTimeout:
            pass
        # Consent can also surface right after the redirect hop — dismiss once more.
        await self._handle_oauth_consent()
        print(f"  [login] final page → {self.page.url}", flush=True)
        await self.page.wait_for_timeout(3_000)

    async def _wait_for_generic_landing(self) -> None:
        """Generic mode: poll the caller's "logged in" check, then let the page settle."""
        for _ in range(self._landing_timeout_s):
            if await self._landing_reached():
                break
            await self.page.wait_for_timeout(1_000)
        else:
            detail = f"; last check error: {self._last_check_error}" if self._last_check_error else ""
            raise PWTimeout(
                f"login did not reach the logged-in state within {self._landing_timeout_s}s "
                f"(ended on {self.page.url}{detail})"
            )
        print(f"  [login] authenticated → {self.page.url}", flush=True)
        try:
            await self.page.wait_for_load_state("domcontentloaded", timeout=15_000)
        except PWTimeout:
            pass
        if self._settle_ms:
            await self.page.wait_for_timeout(self._settle_ms)
