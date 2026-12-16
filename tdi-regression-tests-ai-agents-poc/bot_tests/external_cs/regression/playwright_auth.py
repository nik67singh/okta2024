"""
Playwright Auto-Login for AI-Agents Session Cookie Extraction.

Two-phase approach:
  Phase 1: Login to community portal via Okta SSO (establishes Auth0 session)
  Phase 2: Navigate to ai-agents /v1/auth/start (OAuth completes silently)
           → Extract sf_session and session-id cookies from ai-agents domain

This gives us fresh, valid cookies for the ai-agents API, solving the expired
cookie problem permanently — env-aware via SMOKE_TEST_BASE_URL/DEPLOYMENT_API_URL
(loaded from AWS Secrets Manager), not hardcoded to one environment.
"""

from __future__ import annotations

import logging
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tdi_ai_testing.utils.totp_helper import get_totp_code, wait_for_fresh_totp_window
from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

logger = logging.getLogger(__name__)

# Login-failure diagnostics land in reports/ rather than /tmp: the CI workflows
# upload reports/ as build artifacts, so a screenshot or markup dump from a failed
# headless login is still retrievable after the run. Files in /tmp are discarded.
_DIAGNOSTICS_DIR = Path("reports")


def _diagnostics_path(filename: str) -> Path:
    """Return reports/<filename>, creating the directory if needed."""
    _DIAGNOSTICS_DIR.mkdir(parents=True, exist_ok=True)
    return _DIAGNOSTICS_DIR / filename


async def extract_session_cookie(
    profile: str = "sa",
    headless: bool = True,
) -> dict[str, str] | None:
    """Login via Playwright and extract ai-agents session cookies.

    Phase 1 — Community portal login (Okta OIE):
      support.clouditure.com/auth/sso → Okta (identifier/password/TOTP)
      → Auth0 MFA → support portal (Auth0 session established)

    Phase 2 — IDGW OAuth (silent):
      ai-agents /v1/auth/start → Auth0 sees existing session → callback
      → ai-agents sets sf_session + session-id cookies

    Parameters
    ----------
    profile : str
        User profile prefix (sa, ca, aa). Default: sa (Super Admin)
    headless : bool
        Run browser in headless mode. Default: True

    Returns
    -------
    dict[str, str] | None
        Dictionary of cookies {name: value} for ai-agents domain, or None if login failed.
    """
    from playwright.async_api import async_playwright, TimeoutError as PWTimeout

    SecretManagerHelper.load_secrets_to_env()

    base_url = (os.getenv("SMOKE_TEST_BASE_URL") or os.getenv("DEPLOYMENT_API_URL")
                or "https://ai-agents.dev.agents.okta.com/api").rstrip("/")
    auth_start_url = f"{base_url}/v1/auth/start"
    ai_agents_domain = urlparse(base_url).hostname or "ai-agents.dev.agents.okta.com"

    prefix = profile.upper()
    email = os.getenv(f"{prefix}_TEST_USER_EMAIL")
    password = os.getenv(f"{prefix}_TEST_USER_PASSWORD")
    totp_seed = os.getenv(f"{prefix}_TEST_USER_TOTP_SECRET_ID") or os.getenv(f"{prefix}_TEST_USER_TOTP_SEED")
    auth0_totp_seed = os.getenv(f"{prefix}_TEST_USER_TOTP_SECRET_EXP_MFA")

    if not email or not password:
        logger.error(f"Missing credentials for profile '{profile}'. "
                     f"Need {prefix}_TEST_USER_EMAIL and {prefix}_TEST_USER_PASSWORD in secrets.")
        return None

    community_domain = os.getenv("COMMUNITY_DOMAIN", "clouditude.com")
    okta_org_subdomain = os.getenv("OKTA_ORG_SUBDOMAIN", "projectbeacon")
    experience_host = f"experience.{community_domain}"
    support_host = f"support.{community_domain}"

    entry_url = (
        f"https://{support_host}/help/services/auth/sso/dex"
        f"?login_hint=https://{okta_org_subdomain}.{community_domain}"
        f"&connection=Okta-Global-SSO"
    )

    logger.info(f"Playwright IDGW auth: profile={profile}, email={email}")

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=headless)
        ctx = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await ctx.new_page()

        try:
            # ── Phase 1: Community Portal Login ──────────────────────────────
            logger.info("Phase 1: Community portal login via Okta SSO")
            await page.goto(entry_url, wait_until="domcontentloaded", timeout=30_000)
            logger.info(f"Landed on: {page.url}")

            # Some orgs/environments show a "Verify it's you with a security method"
            # factor chooser (Google Authenticator / Password as selectable factors)
            # instead of, or in addition to, a sequential identifier -> password form.
            # It's been observed appearing BOTH before identifier entry (login_hint
            # alone identified the account) and immediately after it (standard OIE
            # flow) — not deterministic which, so check for it at both points.
            async def dismiss_factor_chooser_if_present() -> bool:
                try:
                    chooser = page.get_by_text("Verify it's you", exact=False)
                    await chooser.wait_for(state="visible", timeout=5_000)
                except PWTimeout:
                    return False

                logger.info("Factor chooser detected — looking for Password option")
                try:
                    # Okta's Identity Engine widget marks each factor's row with a
                    # stable data-se attribute (data-se="okta_password" here) — the
                    # "Select" control itself is an <a href="#">, not a <button>.
                    password_select = page.locator('[data-se="okta_password"] a[data-se="button"]')
                    await password_select.wait_for(state="visible", timeout=5_000)
                    await password_select.click()
                    logger.info("Selected Password factor")
                    return True
                except PWTimeout:
                    # Diagnostic fallback: dump the chooser's real markup for inspection.
                    try:
                        container = page.get_by_text("Verify it's you", exact=False).locator(
                            "xpath=ancestor::*[self::main or self::form or self::section or self::body][1]"
                        ).first
                        html = await container.inner_html()
                    except Exception as dbg_e:
                        html = f"<could not extract: {dbg_e}>"
                    # Write into reports/ — CI uploads that directory as artifacts, so
                    # the dump survives the run; /tmp would be discarded.
                    try:
                        dump_path = _diagnostics_path("pw_auth_chooser_dump.html")
                        dump_path.write_text(html, encoding="utf-8")
                        logger.warning(f"Dumped chooser markup to {dump_path} ({len(html)} chars)")
                    except Exception as write_e:
                        # Never let a diagnostics failure replace the real PWTimeout.
                        logger.warning(f"Could not write chooser markup dump: {write_e}")
                    raise

            skip_identifier = await dismiss_factor_chooser_if_present()

            if not skip_identifier:
                # Okta identifier
                id_input = page.locator(
                    "input[name='identifier'], input[name='username'], input[type='email']"
                ).first
                await id_input.wait_for(state="visible", timeout=15_000)
                await id_input.fill(email)
                await page.keyboard.press("Enter")
                logger.info("Submitted identifier")

                # Chooser can also appear right after identifier instead of before it.
                await dismiss_factor_chooser_if_present()

            # Okta password
            pw_input = page.locator(
                "input[name='credentials.passcode'], input[name='password'], input[type='password']"
            ).first
            await pw_input.wait_for(state="visible", timeout=15_000)
            await pw_input.click()
            await pw_input.press_sequentially(password, delay=30)
            try:
                submit_btn = page.get_by_role("button", name=re.compile(r"(verify|sign in|submit)", re.IGNORECASE))
                await submit_btn.wait_for(state="visible", timeout=3_000)
                await submit_btn.click()
            except PWTimeout:
                await page.keyboard.press("Enter")
            logger.info("Submitted password")

            # Okta TOTP (if prompted)
            try:
                totp_input = page.locator(
                    "input[name='credentials.passcode'], input[name='totp'], input[name='passCode']"
                ).first
                await totp_input.wait_for(state="visible", timeout=8_000)
                wait_for_fresh_totp_window()
                code = get_totp_code(totp_seed)
                # This field is type="password" (masked OTP entry) with client-side state
                # that tracks real keystrokes — .fill() sets the DOM value directly without
                # firing key events, so the app's own state never sees it and rejects the
                # submission as blank. Simulate actual typing instead.
                await totp_input.click()
                await totp_input.press_sequentially(code, delay=50)
                verify_btn = page.get_by_role("button", name=re.compile(r"verify", re.IGNORECASE))
                try:
                    await verify_btn.wait_for(state="visible", timeout=3_000)
                    await verify_btn.click()
                except PWTimeout:
                    await page.keyboard.press("Enter")
                logger.info("Submitted Okta TOTP")
            except PWTimeout:
                logger.info("No TOTP prompt")

            # Wait for SAML redirect to Auth0
            try:
                await page.wait_for_url(
                    lambda u: experience_host in u or support_host in u,
                    timeout=30_000,
                )
            except PWTimeout:
                pass

            # Auth0 MFA (if prompted)
            if experience_host in page.url and "mfa" in page.url:
                logger.info(f"Auth0 MFA: {page.url}")

                if "mfa-detect-browser-capabilities" in page.url:
                    try:
                        await page.wait_for_url(
                            lambda u: "mfa-otp-challenge" in u or support_host in u,
                            timeout=15_000,
                        )
                    except PWTimeout:
                        pass

                if "mfa-otp-challenge" in page.url:
                    seed = auth0_totp_seed or totp_seed
                    wait_for_fresh_totp_window()
                    otp = get_totp_code(seed)
                    otp_input = page.locator(
                        "input[type='text'], input[type='number'], input[name='code'], input[name='otp']"
                    ).first
                    await otp_input.wait_for(state="visible", timeout=10_000)
                    await otp_input.fill(otp)
                    try:
                        submit = page.get_by_role(
                            "button", name=re.compile(r"(continue|verify|submit)", re.IGNORECASE)
                        )
                        await submit.wait_for(state="visible", timeout=3_000)
                        await submit.click()
                    except PWTimeout:
                        await page.keyboard.press("Enter")
                    logger.info("Submitted Auth0 OTP")

            # Wait for support portal
            try:
                await page.wait_for_url(lambda u: support_host in u, timeout=60_000)
            except PWTimeout:
                logger.warning(f"Did not reach support portal. URL: {page.url}")
                try:
                    stall_path = _diagnostics_path("pw_auth_stalled_phase1.png")
                    await page.screenshot(path=str(stall_path))
                    logger.warning(f"Saved stall screenshot to {stall_path}")
                except Exception:
                    pass
                return None

            logger.info(f"Phase 1 complete: {page.url}")

            # ── Phase 2: IDGW OAuth (silent completion) ──────────────────────
            logger.info("Phase 2: Navigating to ai-agents /v1/auth/start")
            await page.goto(auth_start_url, wait_until="networkidle", timeout=60_000)
            await page.wait_for_timeout(3_000)
            logger.info(f"After auth/start: {page.url}")

            # Extract cookies for the ai-agents domain
            all_cookies = await ctx.cookies()
            target_cookies = {}
            for cookie in all_cookies:
                domain = cookie.get("domain", "")
                if ai_agents_domain in domain or "agents.okta" in domain:
                    if cookie["name"] not in ("state",):
                        target_cookies[cookie["name"]] = cookie["value"]

            if target_cookies:
                logger.info(f"Extracted {len(target_cookies)} ai-agents cookies: {list(target_cookies.keys())}")
                return target_cookies

            logger.warning(f"No ai-agents session cookies found. "
                          f"All domains: {set(c['domain'] for c in all_cookies)}")
            return None

        except Exception as e:
            logger.error(f"Playwright login failed: {e}")
            try:
                error_path = _diagnostics_path("pw_auth_error.png")
                await page.screenshot(path=str(error_path))
                logger.error(f"Saved failure screenshot to {error_path}")
            except Exception:
                pass
            return None

        finally:
            await browser.close()
