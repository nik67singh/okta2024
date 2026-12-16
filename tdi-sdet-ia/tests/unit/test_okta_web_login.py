"""okta_web_login presets, logged-in check and flow."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tdi_ai_testing.ui import web_login as owl
from tdi_ai_testing.ui.okta_login import LoginCredentials


@pytest.mark.parametrize(
    "env, chat, studio",
    [("dev", "https://one.dev.atko.ai", "https://studio.one.dev.atko.ai"),
     ("UAT", "https://one.uat.atko.ai", "https://studio.one.uat.atko.ai"),
     ("prod", "https://one.atko.ai", "https://studio.one.atko.ai")],
)
def test_presets_per_environment(monkeypatch, env, chat, studio):
    monkeypatch.delenv("OKTA_ONE_WEB_BASE_URL", raising=False)
    monkeypatch.delenv("STUDIO_WEB_BASE_URL", raising=False)
    assert owl.okta_one_chat(env).base_url == chat
    assert owl.okta_one_studio(env).base_url == studio
    assert owl.okta_one_chat(env).session_cookie == "okta1_session"
    assert owl.okta_one_studio(env).session_cookie == "__Secure-authjs.session-token"
    assert owl.okta_one_studio(env).entry_path == "/signin"


def test_base_url_override_and_unknown_env(monkeypatch):
    monkeypatch.setenv("OKTA_ONE_WEB_BASE_URL", "https://one.local.test/")
    assert owl.okta_one_chat("dev").base_url == "https://one.local.test"
    monkeypatch.delenv("STUDIO_WEB_BASE_URL", raising=False)
    with pytest.raises(ValueError, match="unknown environment"):
        owl.okta_one_studio("staging")


@pytest.mark.parametrize(
    "names, ok",
    [(["okta1_session"], True), (["__Secure-authjs.session-token.0", "__Secure-authjs.session-token.1"], True),
     (["okta1_session_x"], False), ([], False)],
)
def test_has_session_cookie(names, ok):
    cookie = "__Secure-authjs.session-token" if any("authjs" in n for n in names) else "okta1_session"
    assert owl.has_session_cookie(names, cookie) is ok


def _fake_page(url, cookie_names, ready_visible=True):
    page = MagicMock()
    page.url = url
    page.context.cookies = AsyncMock(return_value=[{"name": n} for n in cookie_names])
    page.locator.return_value.first.is_visible = AsyncMock(return_value=ready_visible)
    return page


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url, cookies, ready, expected",
    [
        ("https://one.uat.atko.ai/", ["okta1_session"], True, True),
        ("https://one.uat.atko.ai/login?next=%2F", ["okta1_session"], True, False),       # still on login
        ("https://one.uat.atko.ai/?error=server_error", ["okta1_session"], True, False),  # error param
        ("https://ooo-ai.oktapreview.com/app", ["okta1_session"], True, False),           # other host
        ("https://one.uat.atko.ai/", [], True, False),                                     # no cookie
        ("https://one.uat.atko.ai/", ["okta1_session"], False, False),                    # not ready yet
    ],
)
async def test_logged_in_check(monkeypatch, url, cookies, ready, expected):
    monkeypatch.delenv("OKTA_ONE_WEB_BASE_URL", raising=False)
    check = owl.logged_in_check(owl.okta_one_chat("uat"))
    assert await check(_fake_page(url, cookies, ready)) is expected


@pytest.mark.asyncio
async def test_okta_web_login_is_a_noop_when_already_logged_in(monkeypatch):
    monkeypatch.delenv("OKTA_ONE_WEB_BASE_URL", raising=False)
    page = _fake_page("https://one.uat.atko.ai/", ["okta1_session"])
    page.goto = AsyncMock()
    with patch.object(owl, "OktaLoginPage") as login_cls:
        await owl.okta_web_login(page, owl.okta_one_chat("uat"), LoginCredentials("a@b.c", "pw"))
    page.goto.assert_awaited_once()
    login_cls.assert_not_called()


@pytest.mark.asyncio
async def test_okta_web_login_clicks_start_then_runs_okta_steps(monkeypatch):
    monkeypatch.delenv("OKTA_ONE_WEB_BASE_URL", raising=False)
    page = _fake_page("https://one.uat.atko.ai/login", [])
    page.goto = AsyncMock()
    button = MagicMock(is_visible=AsyncMock(return_value=True), click=AsyncMock())
    page.get_by_role.return_value = button
    with patch.object(owl, "OktaLoginPage") as login_cls:
        login_cls.return_value.complete_login_on_current_page = AsyncMock()
        creds = LoginCredentials("a@b.c", "pw")
        await owl.okta_web_login(page, owl.okta_one_chat("uat"), creds, timeout_s=42)
    page.get_by_role.assert_called_once_with("button", name="Continue with Okta")
    button.click.assert_awaited_once()
    assert login_cls.call_args.kwargs["landing_timeout_s"] == 42
    login_cls.return_value.complete_login_on_current_page.assert_awaited_once_with(creds)
