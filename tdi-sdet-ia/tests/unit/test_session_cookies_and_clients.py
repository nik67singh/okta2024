"""SessionCookieManager and the Okta One / Studio clients."""

import json
import os
import stat
import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from tdi_ai_testing.clients.okta_one import OktaOneClient
from tdi_ai_testing.clients.studio import StudioClient
from tdi_ai_testing.ui.web_login import OktaWebApp
from tdi_ai_testing.ui.session_cookies import SessionCookieManager, cookie_dict

APP = OktaWebApp(name="demo", base_url="https://one.uat.atko.ai", session_cookie="okta1_session")
GOOD = [{"name": "okta1_session", "value": "v1", "expires": -1}]


# ── SessionCookieManager ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_logs_in_once_and_reuses(monkeypatch):
    monkeypatch.delenv("TDI_SESSION_CACHE_DIR", raising=False)
    login = AsyncMock(return_value=GOOD)
    manager = SessionCookieManager(APP, login)
    assert await manager.get_cookies() == GOOD
    assert await manager.get_cookies() == GOOD
    assert login.await_count == 1


@pytest.mark.asyncio
async def test_relogs_in_when_the_session_stopped_working(monkeypatch):
    monkeypatch.delenv("TDI_SESSION_CACHE_DIR", raising=False)
    login = AsyncMock(side_effect=[GOOD, [{"name": "okta1_session", "value": "v2"}]])
    is_valid = AsyncMock(return_value=False)
    manager = SessionCookieManager(APP, login, is_valid=is_valid)
    await manager.get_cookies()
    assert (await manager.get_cookies())[0]["value"] == "v2"
    assert login.await_count == 2


@pytest.mark.asyncio
async def test_expired_or_missing_cookie_forces_login_and_bad_login_raises(monkeypatch):
    monkeypatch.delenv("TDI_SESSION_CACHE_DIR", raising=False)
    manager = SessionCookieManager(APP, AsyncMock(return_value=[{"name": "other", "value": "x"}]))
    with pytest.raises(RuntimeError, match="returned no 'okta1_session' cookie"):
        await manager.get_cookies()
    expired = [{"name": "okta1_session", "value": "v", "expires": time.time() - 10}]
    assert manager._structurally_ok(expired) is False


@pytest.mark.asyncio
async def test_disk_cache_is_owner_only_and_reused(tmp_path):
    login = AsyncMock(return_value=GOOD)
    await SessionCookieManager(APP, login, cache_dir=str(tmp_path)).get_cookies()
    cache = next(tmp_path.glob("tdi_session_demo_*.json"))
    assert json.loads(cache.read_text()) == GOOD
    assert stat.S_IMODE(os.stat(cache).st_mode) == 0o600
    second_login = AsyncMock(return_value=GOOD)
    await SessionCookieManager(APP, second_login, cache_dir=str(tmp_path)).get_cookies()
    second_login.assert_not_awaited()  # came from the cache


def test_cookie_dict():
    assert cookie_dict("okta1_session", "v", "https://one.uat.atko.ai") == {
        "name": "okta1_session", "value": "v", "domain": "one.uat.atko.ai", "path": "/",
        "httpOnly": True, "secure": True, "sameSite": "Lax"}


# ── clients ────────────────────────────────────────────────────────────────────

def _r(status=200, body=None, lines=None):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = body or {}
    r.iter_lines.return_value = lines or []
    r.raise_for_status = MagicMock()
    return r


def test_okta_one_retries_once_with_a_fresh_cookie_on_401():
    client = OktaOneClient("https://one.uat.atko.ai", "old", refresh_cookie_fn=lambda: "new")
    client.session.request = MagicMock(side_effect=[_r(401), _r(200, {"thread_id": "t1"})])
    assert client.create_thread() == "t1"
    assert client.session.cookies.get("okta1_session") == "new"
    assert client.session.request.call_count == 2


def test_okta_one_no_refresh_function_means_no_retry():
    client = OktaOneClient("https://one.uat.atko.ai", "old")
    client.session.request = MagicMock(return_value=_r(401))
    assert client.is_authenticated() is False
    assert client.session.request.call_count == 1


def test_okta_one_send_message_parses_sse_and_derives_guardrail_status():
    client = OktaOneClient("https://x", "c")
    lines = ["", "event: values", 'data: {"final_answer": "partial"}', "data: not-json",
             'data: {"final_answer": "done", "messages": [{"response_metadata": {"guardrail_reason": "pii"}}]}']
    client.session.request = MagicMock(return_value=_r(200, lines=lines))
    result = client.send_message("t1", "hi")
    assert result["final_answer"] == "done" and result["guardrail_status"] == "blocked"
    url = client.session.request.call_args.args[1]
    assert url == "https://x/api/langgraph/threads/t1/runs/stream"


def test_okta_one_me_is_read_only_get():
    client = OktaOneClient("https://x", "c")
    client.session.request = MagicMock(return_value=_r(200, {"email": "u@x"}))
    assert client.me() == {"email": "u@x"}
    assert client.session.request.call_args.args[:2] == ("GET", "https://x/api/auth/me")


@pytest.mark.parametrize("status, ok", [(200, True), (403, True), (302, False), (401, False), (404, False), (502, False)])
def test_studio_is_authenticated(status, ok):
    client = StudioClient("https://studio.one.uat.atko.ai", "c")
    client.session.request = MagicMock(return_value=_r(status))
    assert client.is_authenticated() is ok
    assert client.session.request.call_args.args[1] == "https://studio.one.uat.atko.ai/api/studio/rbac/access"


def test_studio_rag_search_sends_the_skill_header(monkeypatch):
    monkeypatch.setenv("STUDIO_SKILL_NAME", "procurement")
    client = StudioClient("https://studio", "c")
    client.session.request = MagicMock(return_value=_r(200, {"results": []}))
    assert client.rag_search("vpn") == {"results": []}
    kwargs = client.session.request.call_args.kwargs
    assert kwargs["headers"] == {"x-skill-name": "procurement"} and kwargs["json"]["query"] == "vpn"


def test_chunked_cookie_parts_are_sent_and_replaced_on_refresh():
    parts1 = {"__Secure-authjs.session-token.0": "a", "__Secure-authjs.session-token.1": "b"}
    parts2 = {"__Secure-authjs.session-token.0": "c"}  # the new session needs fewer chunks
    client = StudioClient("https://studio", parts1, refresh_cookie_fn=lambda: parts2)
    names = {c.name: c.value for c in client.session.cookies}
    assert names == parts1
    client.session.request = MagicMock(side_effect=[_r(401), _r(200)])
    client.api("GET", "/api/skills")
    assert {c.name: c.value for c in client.session.cookies} == parts2  # stale .1 removed


@pytest.mark.parametrize("path", ["/api/skills", "api/skills", "/skills"])
def test_studio_api_path_mapping(path):
    client = StudioClient("https://studio", "c")
    client.session.request = MagicMock(return_value=_r(200))
    client.api("GET", path)
    assert client.session.request.call_args.args[1] == "https://studio/api/studio/skills"
