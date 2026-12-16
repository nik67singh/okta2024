"""IDGW authentication helper — drives the full authorization-code flow for test users.

Flow
----
  1. POST /api/idgw/authorize   →  authorize_url  +  signed state cookie
  2. Follow authorize_url → community login page → click Okta SSO link → submit Okta credentials
  3. Intercept the callback redirect, extract the ``state`` query parameter
  4. POST /api/idgw/token       →  ref_id  +  signed_cookies

The resulting ``ref_id`` and ``cookies`` are ready to attach to ``/chat`` requests.

Required config (from IDGW_SECRET_NAME in Secrets Manager, or env vars directly):
  IDGW_URL            Base URL of the IDGW service
  IDGW_REDIRECT_URI   OAuth redirect_uri registered with the IDGW
  IDGW_SCOPES         Space-separated scopes  (default: "openid profile email")
  IDGW_AUDIENCE       Token audience URL
  IDGW_CONNECTION     Connection name (used by /exchange if you need an access_token)
  SA_TEST_USER_EMAIL               Okta username — entered on the Okta login page after the SSO redirect
  SA_TEST_USER_PASSWORD            Okta password
  SUPPORT_LOGIN_URL                Salesforce Experience Cloud SSO entry URL
  COMMUNITY_DOMAIN                 Base domain for the community portal (e.g. "example.com");
                                   used to derive support.*, experience.*, login.* hostnames
  OKTA_ORG_SUBDOMAIN               Okta org subdomain used to build the login_hint
  SA_TEST_USER_TOTP_SEED           Base32 TOTP seed for Okta MFA
  SA_TEST_USER_TOTP_SECRET_EXP_MFA Base32 TOTP seed for Auth0 second-factor MFA

Example — pytest conftest.py
-----------------------------
  from bot_tests.external_cs.utils.idgw_auth_helper import IdgwAuthHelper

  @pytest.fixture(scope="session")
  def idgw_auth():
      return IdgwAuthHelper().get_auth_context()
      # returns {"ref_id": "ref-abc123", "cookies": {"session-id": "eyJ..."}}

Example — authenticated /chat call
-----------------------------------
  async def test_authenticated_chat(idgw_auth):
      jar  = aiohttp.CookieJar(unsafe=True)
      async with aiohttp.ClientSession(cookie_jar=jar) as http:
          for name, value in idgw_auth["cookies"].items():
              http.cookie_jar.update_cookies({name: value})
          payload = {"message": "Hello", "ref_id": idgw_auth["ref_id"]}
          async with http.post(CHAT_URL, json=payload) as resp:
              body = await resp.json()
"""

from __future__ import annotations

import logging
import os
import time
from html.parser import HTMLParser
from typing import Optional
from urllib.parse import parse_qs, urlparse

import requests

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

logger = logging.getLogger(__name__)

# Module-level session cache; avoids re-authenticating within one test process.
_cache: dict = {"ref_id": None, "cookies": None, "expires_at": 0.0}

# TTL for cached auth context (55 min — conservative against typical 1-hour tokens)
_CACHE_TTL_SECONDS = 3300


# ---------------------------------------------------------------------------
# HTML form parser
# ---------------------------------------------------------------------------

class _FormParser(HTMLParser):
    """Pull form action URL and all named input values out of an HTML page."""

    def __init__(self):
        super().__init__()
        self.form_action: str | None = None
        self.inputs: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list) -> None:
        a = dict(attrs)
        if tag == "form" and self.form_action is None:
            self.form_action = a.get("action")
        elif tag == "input":
            name = a.get("name")
            if name:
                self.inputs[name] = a.get("value", "")


class _LinkParser(HTMLParser):
    """Collect all (href, text) pairs from <a> tags on a page."""

    def __init__(self):
        super().__init__()
        self.links: list[tuple[str, str]] = []   # (href, accumulated_text)
        self._current_href: str | None = None
        self._current_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "a":
            self._current_href = dict(attrs).get("href", "")
            self._current_text = []

    def handle_data(self, data: str) -> None:
        if self._current_href is not None:
            self._current_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._current_href is not None:
            text = " ".join(self._current_text).strip()
            if self._current_href:
                self.links.append((self._current_href, text))
            self._current_href = None
            self._current_text = []


# ---------------------------------------------------------------------------
# Redirect interceptor
# ---------------------------------------------------------------------------

class _StopAtCallback(requests.Session):
    """Drop-in Session that stops following redirects once the redirect_uri is hit.

    After a successful auth flow ``callback_url`` will hold the full redirect URL
    including the ``code`` and ``state`` query parameters.
    """

    def __init__(self, redirect_uri: str):
        super().__init__()
        self._target = redirect_uri.rstrip("/")
        self.callback_url: str | None = None

    def send(self, request: requests.PreparedRequest, **kwargs):
        if request.url and request.url.startswith(self._target):
            self.callback_url = request.url
            # Return a stub response so requests doesn't try to connect.
            stub = requests.models.Response()
            stub.status_code = 200
            stub.url = request.url
            stub._content = b""
            stub.encoding = "utf-8"
            stub.headers = requests.structures.CaseInsensitiveDict()
            stub.cookies = requests.cookies.RequestsCookieJar()
            return stub
        return super().send(request, **kwargs)


# ---------------------------------------------------------------------------
# Credential resolution
# ---------------------------------------------------------------------------

def _load_creds() -> dict:
    """Resolve IDGW config from env vars (populated via SECRET_NAME_LOCATOR)."""
    SecretManagerHelper.load_secrets_to_env()

    def _get(key: str, default: str = "") -> str:
        return os.getenv(key, default)

    # IDGW URL resolution: try multiple sources
    idgw_url = _get("IDGW_URL")
    if not idgw_url:
        # Fall back to SMOKE_TEST_BASE_URL or DEPLOYMENT_API_URL
        base_url = _get("SMOKE_TEST_BASE_URL") or _get("DEPLOYMENT_API_URL")
        if base_url:
            # IDGW endpoints are at /api/idgw
            idgw_url = base_url.rstrip("/")
            if not idgw_url.endswith("/api"):
                idgw_url = f"{idgw_url}/api"
        else:
            idgw_url = ""

    # Redirect URI resolution
    redirect_uri = _get("IDGW_REDIRECT_URI")
    if not redirect_uri and _get("COMMUNITY_DOMAIN"):
        # Construct default redirect URI from community domain
        redirect_uri = f"https://support.{_get('COMMUNITY_DOMAIN')}/auth/callback"

    return {
        "idgw_url":       idgw_url,
        "redirect_uri":   redirect_uri,
        "scopes":         _get("IDGW_SCOPES", "openid profile email"),
        "audience":       _get("IDGW_AUDIENCE"),
        "prompt":         _get("IDGW_PROMPT", "login"),
        "connection":     _get("IDGW_CONNECTION"),
        "username":             _get("SA_TEST_USER_EMAIL"),
        "password":             _get("SA_TEST_USER_PASSWORD"),
        "salesforce_login_url": _get("SUPPORT_LOGIN_URL"),
        "community_domain":     _get("COMMUNITY_DOMAIN"),
        "salesforce_username":  _get("SALESFORCE_USERNAME"),
        "salesforce_password":  _get("SALESFORCE_PASSWORD"),
        "okta_org_subdomain":   _get("OKTA_ORG_SUBDOMAIN"),
        "totp_seed":           _get("SA_TEST_USER_TOTP_SEED") or _get("SA_TEST_USER_TOTP_SECRET_ID") or None,
        "auth0_totp_seed":     _get("SA_TEST_USER_TOTP_SECRET_EXP_MFA") or None,
    }


# ---------------------------------------------------------------------------
# Main helper
# ---------------------------------------------------------------------------

class IdgwAuthHelper:
    """Headless IDGW OAuth flow driver for automated tests.

    Parameters
    ----------
    overrides : dict, optional
        Key-value pairs that override any value resolved from Secrets Manager
        or env vars.  Useful for per-test customisation without editing config.
    """

    def __init__(self, overrides: Optional[dict] = None):
        creds = _load_creds()
        if overrides:
            creds.update(overrides)
        self._creds = creds
        self._idgw_url = creds["idgw_url"].rstrip("/")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_auth_context(self) -> dict:
        """Return ``{"ref_id": str, "cookies": dict[str, str]}``.

        The result is cached for ~55 minutes so multiple tests in the same
        process reuse one auth exchange.
        """
        global _cache
        if _cache["ref_id"] and time.time() < _cache["expires_at"]:
            logger.debug("IDGW auth cache hit (expires in %.0fs)", _cache["expires_at"] - time.time())
            return {"ref_id": _cache["ref_id"], "cookies": _cache["cookies"]}

        ctx = self._run_flow()

        _cache = {
            "ref_id":     ctx["ref_id"],
            "cookies":    ctx["cookies"],
            "expires_at": time.time() + _CACHE_TTL_SECONDS,
        }
        logger.info("IDGW auth context cached. ref_id=%s", ctx["ref_id"])
        return ctx

    def exchange_for_access_token(self, ref_id: str) -> str:
        """POST /v1/auth/exchange to trade ref_id for an access_token."""
        url = f"{self._idgw_url}/v1/auth/exchange"
        payload = {
            "ref_id":     ref_id,
            "connection": self._creds["connection"],
        }
        resp = requests.post(url, json=payload, timeout=30)
        resp.raise_for_status()
        return resp.json()["access_token"]

    # ------------------------------------------------------------------
    # Internal flows
    # ------------------------------------------------------------------

    async def run_community_login(self) -> dict:
        """Authenticate via the support community portal using Playwright (headless Chromium).

        Flow:
          1. Navigate to SUPPORT_LOGIN_URL
          2. Click the Okta SSO button (JS-rendered Experience Cloud page)
          3. Auth0 → Okta-Global-SSO SAML → Okta login page
          4. Fill identifier → password → TOTP (if prompted)
          5. Wait for redirect back to support.{COMMUNITY_DOMAIN}
          6. Return {"ref_id": None, "cookies": {name: value, ...}, "final_url": str}

        Requires: pip install playwright && playwright install chromium
        """
        import re as _re
        from playwright.async_api import async_playwright, TimeoutError as PWTimeout

        community_url = self._creds.get("salesforce_login_url")
        if not community_url:
            raise RuntimeError("SUPPORT_LOGIN_URL must be set to use community login flow")

        community_domain = self._creds.get("community_domain")
        if not community_domain:
            raise RuntimeError("COMMUNITY_DOMAIN must be set in AWS secret")

        support_host    = f"support.{community_domain}"
        experience_host = f"experience.{community_domain}"
        login_host      = f"login.{community_domain}"

        username = self._creds["username"]
        password = self._creds["password"]
        totp_seed = self._creds.get("totp_seed")
        okta_org_subdomain = self._creds.get("okta_org_subdomain", "")

        # Build the SSO entry URL.  When OKTA_ORG_SUBDOMAIN is set we append
        # login_hint + connection to skip Auth0 UI and org discovery entirely,
        # landing directly on the org-specific Okta login page.
        if okta_org_subdomain:
            login_hint = f"https://{okta_org_subdomain}.{community_domain}"
            entry_url = (
                f"{community_url}"
                f"?login_hint={login_hint}"
                f"&connection=Okta-Global-SSO"
            )
        else:
            entry_url = community_url

        def _log(msg: str) -> None:
            print(f"  [community_login] {msg}", flush=True)

        async with async_playwright() as pw:
            headless = os.getenv("PLAYWRIGHT_HEADLESS", "1") != "0"
            browser = await pw.chromium.launch(headless=headless)
            ctx = await browser.new_context()
            page = await ctx.new_page()

            _log(f"navigating → {entry_url}")
            await page.goto(entry_url, wait_until="networkidle", timeout=30_000)
            _log(f"landed on  → {page.url}")

            # If Auth0 UI is shown (no login_hint bypass), click the Okta button.
            if experience_host in page.url:
                _log("Auth0 UI detected — clicking 'Continue with Okta Workforce Identity'")
                sso_button = page.get_by_role("button", name=_re.compile(r"okta workforce", _re.IGNORECASE))
                await sso_button.wait_for(state="visible", timeout=15_000)
                await sso_button.click()
                await page.wait_for_function(
                    f"() => !window.location.hostname.includes('{experience_host}')",
                    timeout=20_000,
                )
                _log(f"after SSO click → {page.url}")

            # If the Okta org discovery page is shown, enter the subdomain.
            if login_host in page.url and await page.locator("input[name='subdomain']").count():
                _log(f"org discovery page — entering subdomain '{okta_org_subdomain}'")
                await page.locator("input[name='subdomain']").fill(okta_org_subdomain)
                try:
                    await page.locator("select").select_option(label=f".{community_domain}")
                except Exception:
                    pass
                await page.get_by_role("button", name=_re.compile(r"continue", _re.IGNORECASE)).click()
                await page.wait_for_load_state("networkidle", timeout=15_000)
                _log(f"after discovery → {page.url}")

            _log(f"okta login page → {page.url}")
            await page.screenshot(path="/tmp/pw_okta_login.png")

            # Okta identifier step
            _log("waiting for identifier input …")
            id_input = page.locator(
                "input[name='identifier'], input[name='username'], input[type='email']"
            ).first
            await id_input.wait_for(state="visible", timeout=15_000)
            await id_input.fill(username)
            await page.keyboard.press("Enter")
            _log("submitted identifier")

            # OIE method-selection step (optional). Classic Okta renders identifier +
            # password on one page, but OIE (used on UAT) shows a separate "Select an
            # authentication method" page after the identifier — the password field
            # never appears until its 'Password' link is clicked. Self-contained short
            # timeout: falls through cleanly when the classic form is shown instead, no
            # external sleep needed. Same fix as OktaLoginPage._select_password_method
            # (tdi_ai_testing/ui/okta_login.py), ported here since this flow skipped it.
            try:
                pwd_link = page.locator("a.select-factor[aria-label*='Password' i]").first
                await pwd_link.wait_for(state="visible", timeout=5_000)
                await pwd_link.click()
                _log("OIE method selection — clicked Password (aria-label)")
            except PWTimeout:
                pass  # method-selection page didn't appear — classic form, or already past it

            # Okta password step
            _log("waiting for password input …")
            pw_input = page.locator(
                "input[name='credentials.passcode'], input[name='password'], input[type='password']"
            ).first
            await pw_input.wait_for(state="visible", timeout=15_000)
            await pw_input.fill(password)
            await page.keyboard.press("Enter")
            _log("submitted password")
            await page.screenshot(path="/tmp/pw_after_password.png")

            # TOTP step (optional). Okta's password field ALSO uses
            # name='credentials.passcode', so a bare match here can grab the lingering
            # (now-hidden, but still in the DOM) password input instead of the real TOTP
            # field — the fill lands on the wrong element, the visible "Enter code" box
            # stays empty, and Okta rejects with "This field cannot be left blank" (found
            # live 2026-09-15: verify_btn.click() fires "successfully" but the page never
            # advances). Same trap OktaLoginPage._submit_okta_totp already excludes via
            # :not([type='password']) — matching that here.
            try:
                _log("checking for TOTP prompt …")
                totp_input = page.locator(
                    "input[name='credentials.passcode']:not([type='password']), "
                    "input[name='totp'], input[name='passCode']"
                ).first
                await totp_input.wait_for(state="visible", timeout=8_000)
                if totp_seed:
                    from tdi_ai_testing.utils.totp_helper import get_totp_code
                    code = get_totp_code(totp_seed)
                    await totp_input.fill(code)
                    verify_btn = page.get_by_role("button", name=_re.compile(r"verify", _re.IGNORECASE))
                    try:
                        await verify_btn.wait_for(state="visible", timeout=3_000)
                        await verify_btn.click()
                        _log("clicked Verify button")
                    except PWTimeout:
                        await page.keyboard.press("Enter")
                        _log("submitted TOTP via Enter (no Verify button found)")
                    _log("submitted TOTP code")
                else:
                    raise RuntimeError("TOTP required but SA_TEST_USER_TOTP_SEED is not configured")
            except PWTimeout:
                _log("no TOTP prompt")

            # After TOTP Verify, wait for the SAML redirect to leave projectbeacon.
            _log("waiting for post-TOTP SAML redirect …")
            try:
                await page.wait_for_url(
                    lambda u: support_host in u or experience_host in u,
                    timeout=30_000,
                )
            except PWTimeout:
                pass
            _log(f"url after TOTP redirect → {page.url}")
            await page.screenshot(path="/tmp/pw_after_totp_redirect.png")

            # Auth0 may inject its own MFA step after the Okta SAML assertion.
            if experience_host in page.url:
                _log(f"Auth0 MFA page → {page.url}")
                await page.screenshot(path="/tmp/pw_auth0_mfa.png")

                # mfa-detect-browser-capabilities auto-navigates; wait for the next page.
                if "mfa-detect-browser-capabilities" in page.url:
                    _log("mfa-detect-browser-capabilities — waiting for next page …")
                    try:
                        await page.wait_for_url(
                            lambda u: "mfa-otp-challenge" in u or "mfa-begin-enroll" in u or support_host in u,
                            timeout=15_000,
                        )
                    except PWTimeout:
                        pass
                    _log(f"url after mfa-detect → {page.url}")
                    await page.screenshot(path="/tmp/pw_auth0_mfa2.png")

                # Handle Auth0 OTP challenge (2nd-factor separate from Okta TOTP).
                if "mfa-otp-challenge" in page.url:
                    _log("Auth0 OTP challenge — screenshot at /tmp/pw_auth0_otp.png")
                    await page.screenshot(path="/tmp/pw_auth0_otp.png")
                    auth0_totp_seed = self._creds.get("auth0_totp_seed") or totp_seed
                    if not auth0_totp_seed:
                        raise RuntimeError(
                            "Auth0 MFA OTP challenge encountered but no TOTP seed is configured. "
                            "Add SA_TEST_USER_TOTP_SECRET_EXP_MFA to the AWS secret."
                        )
                    from tdi_ai_testing.utils.totp_helper import get_totp_code
                    otp = get_totp_code(auth0_totp_seed)
                    otp_input = page.locator(
                        "input[type='text'], input[type='number'], input[name='code'], input[name='otp']"
                    ).first
                    await otp_input.wait_for(state="visible", timeout=10_000)
                    await otp_input.fill(otp)
                    _log(f"filled Auth0 OTP code ({otp})")
                    try:
                        verify2 = page.get_by_role("button", name=_re.compile(r"(continue|verify|submit)", _re.IGNORECASE))
                        await verify2.wait_for(state="visible", timeout=3_000)
                        await verify2.click()
                        _log("clicked Auth0 OTP submit button")
                    except PWTimeout:
                        await page.keyboard.press("Enter")
                        _log("submitted Auth0 OTP via Enter")

                elif "mfa-begin-enroll-options" in page.url:
                    await page.screenshot(path="/tmp/pw_auth0_enroll.png")
                    raise RuntimeError(
                        "Auth0 MFA enrollment required for the test user. "
                        "Log into the community portal manually once to complete enrollment, "
                        "then re-run. See /tmp/pw_auth0_enroll.png."
                    )

            # Wait until we're back on the community domain
            _log(f"waiting for redirect back to {support_host} …")
            await page.wait_for_url(f"**{support_host}**", timeout=60_000)
            final_url = page.url
            _log(f"back on community → {final_url}")

            raw_cookies = await ctx.cookies()
            cookies = {c["name"]: c["value"] for c in raw_cookies}
            await browser.close()

        print(f"Community login complete. final_url={final_url}  cookies={list(cookies)}", flush=True)
        return {"ref_id": None, "cookies": cookies, "final_url": final_url}

    def _run_flow(self) -> dict:
        session = _StopAtCallback(self._creds["redirect_uri"])
        session.max_redirects = 30

        authorize_url, state_cookie = self._step_authorize(session)
        self._step_okta_login(session, authorize_url)

        if not session.callback_url:
            raise RuntimeError(
                "IDGW auth flow did not reach the redirect_uri callback. "
                "Check IDGW_REDIRECT_URI and Okta app settings."
            )

        code, state = _extract_code_and_state(session.callback_url)
        ref_id, cookies = self._step_token(session, code, state)
        return {"ref_id": ref_id, "cookies": cookies}

    def _step_authorize(self, session: _StopAtCallback) -> tuple[str, dict]:
        """POST /v1/auth/start → (authorize_url, state_cookie_info)."""
        url = f"{self._idgw_url}/v1/auth/start"
        payload = {
            "redirect_uri": self._creds["redirect_uri"],
            "scopes":       self._creds["scopes"],
            "audience":     self._creds["audience"],
            "prompt":       self._creds["prompt"],
        }
        resp = session.get(url, params=payload, timeout=30, allow_redirects=False)
        logger.debug("_step_authorize status=%s headers=%s", resp.status_code, dict(resp.headers))
        resp.raise_for_status()

        # If the endpoint redirects directly to the Auth0 authorize URL, follow it.
        if resp.status_code in (301, 302, 303, 307, 308):
            authorize_url = resp.headers["Location"]
            logger.debug("authorize_url (redirect)=%s...", authorize_url[:80])
            return authorize_url, {}

        data = resp.json()
        authorize_url = data["authorize_url"]
        cookie_info   = data.get("signed_state_cookie", {})
        session.cookies.set(
            cookie_info.get("cookie_name", "session-id"),
            cookie_info.get("signed_cookie", ""),
        )
        logger.debug("authorize_url=%s...", authorize_url[:80])
        return authorize_url, cookie_info

    def _step_okta_login(self, session: _StopAtCallback, authorize_url: str) -> None:
        """Drive through the IdP login: community SSO link → Okta login → TOTP (optional).

        Flow for Salesforce Experience Cloud:
          1. GET authorize_url → land on community login page (support.{COMMUNITY_DOMAIN})
          2. Find and follow the Okta SSO link on that page
          3. Submit Okta identifier, then password, then TOTP if prompted
        """
        resp = session.get(authorize_url, timeout=30)
        logger.debug("_step_okta_login landed on url=%s", resp.url)

        # If we land on a community/portal page, follow the Okta SSO link first.
        sf_login_url = self._creds.get("salesforce_login_url", "")
        if _looks_like_salesforce_page(resp.url, sf_login_url):
            logger.debug("Community login page detected — looking for Okta SSO link")
            resp = self._follow_sso_link(session, resp)
            if session.callback_url:
                return
            logger.debug("After SSO link follow: url=%s", resp.url)

        # Okta two-step: identifier first, then password.
        resp = self._submit_okta_step(
            session, resp,
            candidates={
                "identifier": self._creds["username"],  # OIE
                "username":   self._creds["username"],  # Classic
                "login":      self._creds["username"],
            },
        )
        if session.callback_url:
            return

        resp = self._submit_okta_step(
            session, resp,
            candidates={
                "credentials.passcode": self._creds["password"],  # OIE
                "password":             self._creds["password"],  # Classic
            },
        )
        if session.callback_url:
            return

        # TOTP step (optional — only reached when MFA is enforced)
        if _looks_like_totp_page(resp.text):
            totp_seed = self._creds.get("totp_seed")
            if not totp_seed:
                raise RuntimeError(
                    "Okta is asking for a TOTP code but SA_TEST_USER_TOTP_SEED is not configured."
                )
            from tdi_ai_testing.utils.totp_helper import get_totp_code
            code = get_totp_code(totp_seed)
            self._submit_okta_step(
                session, resp,
                candidates={"credentials.passcode": code, "totp": code, "passCode": code},
            )

    def _follow_sso_link(self, session: requests.Session, resp: requests.Response) -> requests.Response:
        """Find the Okta SSO <a> link on a community login page and follow it.

        Matches on href OR visible text containing 'okta' or 'sso'.
        Works with both plain requests.Session and _StopAtCallback.
        """
        parser = _LinkParser()
        parser.feed(resp.text)

        for href, text in parser.links:
            combined = (href + " " + text).lower()
            if "okta" in combined or "sso" in combined:
                if href.startswith("/"):
                    p = urlparse(resp.url)
                    href = f"{p.scheme}://{p.netloc}{href}"
                logger.debug("following SSO link: href=%s  text=%r", href[:120], text)
                return session.get(href, timeout=30)

        raise RuntimeError(
            f"No Okta/SSO link found on login page: {resp.url}\n"
            f"Available links (href | text): {[(h[:80], t) for h, t in parser.links[:15]]}\n"
            f"Page HTML (first 1000 chars):\n{resp.text[:1000]}"
        )

    def _submit_okta_step(
        self,
        session: requests.Session,
        resp: requests.Response,
        candidates: dict[str, str],
    ) -> requests.Response:
        """Parse the current IdP login form, inject *candidates* fields, POST it."""
        parser = _FormParser()
        parser.feed(resp.text)

        # Build the action URL (resolve relative paths)
        action = parser.form_action or resp.url
        if action.startswith("/"):
            p = urlparse(resp.url)
            action = f"{p.scheme}://{p.netloc}{action}"

        logger.debug("_submit_okta_step page_url=%s  action=%s  form_fields=%s",
                     resp.url, action, list(parser.inputs.keys()))

        # Merge hidden fields from the page with our target fields
        form_data = dict(parser.inputs)
        for field_name, value in candidates.items():
            if field_name in form_data or field_name in candidates:
                form_data[field_name] = value

        new_resp = session.post(action, data=form_data, timeout=30)
        if not getattr(session, "callback_url", None):
            new_resp.raise_for_status()
        return new_resp

    def _step_token(
        self,
        session: _StopAtCallback,
        code: str,
        state: str,
    ) -> tuple[str, dict]:
        """POST /v1/auth/token → (ref_id, cookies_dict).

        The session already carries the signed state cookie from _step_authorize,
        which is what the IDGW /token endpoint reads from the incoming headers.
        The authorization code from the callback and the state are both required.
        """
        url = f"{self._idgw_url}/v1/auth/token"
        resp = session.post(url, json={"state": state, "code": code}, timeout=30)
        resp.raise_for_status()
        data = resp.json()

        ref_id = data["ref_id"]
        cookies: dict[str, str] = {
            c["cookie_name"]: c["signed_cookie"]
            for c in data.get("signed_cookies", [])
        }
        logger.info("IDGW token OK — ref_id=%s  cookies=%s", ref_id, list(cookies))
        return ref_id, cookies


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def _extract_code_and_state(url: str) -> tuple[str, str]:
    params = parse_qs(urlparse(url).query)
    codes = params.get("code")
    states = params.get("state")
    if not codes:
        raise ValueError(f"No 'code' param in callback URL: {url!r}")
    if not states:
        raise ValueError(f"No 'state' param in callback URL: {url!r}")
    return codes[0], states[0]


def _looks_like_salesforce_page(url: str, _configured_url: str = "") -> bool:
    return "salesforce.com" in url or "force.com" in url


def _looks_like_totp_page(html: str) -> bool:
    lower = html.lower()
    return any(k in lower for k in ("totp", "authenticator app", "verification code", "one-time code"))
