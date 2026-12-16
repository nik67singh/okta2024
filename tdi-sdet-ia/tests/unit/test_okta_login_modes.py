"""OktaLoginPage: the External CS default mode is unchanged; the new generic mode works for any app."""

import re
from unittest.mock import AsyncMock, MagicMock

import pytest
from playwright.async_api import TimeoutError as PWTimeout

from tdi_ai_testing.ui.okta_login import LoginCredentials, OktaLoginPage


def _page(url="https://example.test/"):
    page = MagicMock()
    page.url = url
    page.goto = AsyncMock()
    page.wait_for_url = AsyncMock()
    page.wait_for_timeout = AsyncMock()
    page.wait_for_load_state = AsyncMock()
    return page


def _stub_steps(login):
    for name in ("_submit_identifier", "_submit_password", "_submit_okta_totp",
                 "_wait_for_saml_redirect", "_wait_for_landing_page"):
        setattr(login, name, AsyncMock(name=name))
    login._auth0.handle_if_prompted = AsyncMock()
    return login


# ── constructor ────────────────────────────────────────────────────────────────

def test_default_mode_keeps_external_cs_hosts_and_positional_domain():
    login = OktaLoginPage(_page(), "clouditude.com")
    assert login.support_host == "support.clouditude.com"
    assert login.experience_host == "experience.clouditude.com"
    assert login._generic is False


def test_needs_a_domain_or_a_success_check():
    with pytest.raises(ValueError):
        OktaLoginPage(_page())


def test_totp_seed_defaults_to_empty():
    assert LoginCredentials("a@b.c", "pw").totp_seed == ""


# ── login() order ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_default_login_runs_every_step_including_auth0():
    page = _page()
    login = _stub_steps(OktaLoginPage(page, "clouditude.com"))
    creds = LoginCredentials("a@b.c", "pw", totp_seed="SEED", auth0_totp_seed="A0")
    await login.login(creds, "https://support.clouditude.com/login")
    page.goto.assert_awaited_once()
    login._submit_identifier.assert_awaited_once_with("a@b.c")
    login._submit_password.assert_awaited_once_with("pw")
    login._submit_okta_totp.assert_awaited_once_with("SEED")
    login._wait_for_saml_redirect.assert_awaited_once()
    login._auth0.handle_if_prompted.assert_awaited_once_with("A0", support_host="support.clouditude.com")
    login._wait_for_landing_page.assert_awaited_once()


@pytest.mark.asyncio
async def test_generic_mode_skips_auth0_when_there_is_no_experience_host():
    page = _page()
    login = _stub_steps(OktaLoginPage(page, success_url="one.uat.atko.ai"))
    await login.complete_login_on_current_page(LoginCredentials("a@b.c", "pw"))
    page.goto.assert_not_awaited()  # stays on the current (Okta) page
    login._auth0.handle_if_prompted.assert_not_awaited()
    login._wait_for_landing_page.assert_awaited_once()


# ── SAML wait ──────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_saml_wait_only_in_default_mode():
    page = _page()
    await OktaLoginPage(page, "clouditude.com")._wait_for_saml_redirect()
    page.wait_for_url.assert_awaited_once()

    page = _page()
    await OktaLoginPage(page, success_url="x")._wait_for_saml_redirect()
    page.wait_for_url.assert_not_awaited()


# ── generic landing check ─────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize(
    "success_url, url, expected",
    [
        ("one.uat.atko.ai/", "https://one.uat.atko.ai/", True),
        ("one.uat.atko.ai/", "https://ooo-ai.oktapreview.com/signin", False),
        (re.compile(r"^https://studio\.one\.uat\.atko\.ai/(?!signin)"), "https://studio.one.uat.atko.ai/home", True),
        (re.compile(r"^https://studio\.one\.uat\.atko\.ai/(?!signin)"), "https://studio.one.uat.atko.ai/signin", False),
        (lambda u: u.endswith("/done"), "https://x/done", True),
    ],
)
async def test_success_url_forms(success_url, url, expected):
    assert await OktaLoginPage(_page(url), success_url=success_url)._landing_reached() is expected


@pytest.mark.asyncio
async def test_is_logged_in_check_and_its_errors():
    assert await OktaLoginPage(_page(), is_logged_in=AsyncMock(return_value=True))._landing_reached() is True
    assert await OktaLoginPage(_page(), is_logged_in=AsyncMock(return_value=False))._landing_reached() is False
    assert await OktaLoginPage(_page(), is_logged_in=AsyncMock(side_effect=RuntimeError))._landing_reached() is False


@pytest.mark.asyncio
async def test_generic_landing_succeeds_when_the_check_turns_true():
    page = _page()
    check = AsyncMock(side_effect=[False, False, True])
    login = OktaLoginPage(page, is_logged_in=check, landing_timeout_s=5, settle_ms=0)
    await login._wait_for_landing_page()
    assert check.await_count == 3


@pytest.mark.asyncio
async def test_generic_landing_times_out_with_the_final_url():
    page = _page("https://ooo-ai.oktapreview.com/signin/verify")
    login = OktaLoginPage(page, is_logged_in=AsyncMock(return_value=False), landing_timeout_s=3, settle_ms=0)
    with pytest.raises(PWTimeout, match=r"within 3s .*ooo-ai\.oktapreview\.com/signin/verify"):
        await login._wait_for_landing_page()


@pytest.mark.asyncio
async def test_default_landing_still_waits_for_the_support_host():
    page = _page("https://support.clouditude.com/s/")
    login = OktaLoginPage(page, "clouditude.com")
    await login._wait_for_landing_page()  # returns: support host reached
    page.wait_for_url.assert_not_awaited()


# ── TOTP without a seed ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_totp_prompt_without_a_seed_fails_clearly():
    page = _page()
    locator = MagicMock()
    locator.wait_for = AsyncMock()  # the TOTP field appears
    page.locator.return_value.first = locator
    with pytest.raises(RuntimeError, match="no totp_seed was configured"):
        await OktaLoginPage(page, success_url="x")._submit_okta_totp("")


@pytest.mark.asyncio
async def test_no_totp_prompt_is_fine_without_a_seed():
    page = _page()
    locator = MagicMock()
    locator.wait_for = AsyncMock(side_effect=PWTimeout("no field"))
    page.locator.return_value.first = locator
    await OktaLoginPage(page, success_url="x")._submit_okta_totp("")  # no error


@pytest.mark.asyncio
async def test_generic_timeout_includes_the_last_check_error():
    page = _page("https://one.uat.atko.ai/")
    check = AsyncMock(side_effect=RuntimeError("Execution context was destroyed"))
    login = OktaLoginPage(page, is_logged_in=check, landing_timeout_s=2, settle_ms=0)
    with pytest.raises(PWTimeout, match="last check error: RuntimeError: Execution context was destroyed"):
        await login._wait_for_landing_page()
