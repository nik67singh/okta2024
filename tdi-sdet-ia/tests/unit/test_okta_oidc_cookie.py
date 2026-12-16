"""Browserless Okta OIDC cookie logins, against a scripted fake requests.Session."""

from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlparse

import pytest
import requests

from tdi_ai_testing.auth import okta_oidc_cookie as oc

AUTHORIZE = "https://ooo-ai.oktapreview.com/oauth2/v1/authorize?client_id=abc&state=s1"


def _resp(status=200, json_body=None, headers=None):
    r = MagicMock()
    r.status_code = status
    r.headers = headers or {}
    r.json.return_value = json_body if json_body is not None else {}
    r.raise_for_status = MagicMock(side_effect=None if status < 400 else requests.HTTPError(str(status)))
    return r


class FakeSession:
    def __init__(self, gets, posts, cookies_after_authorize=None):
        self._gets, self._posts = list(gets), list(posts)
        self.cookies = requests.cookies.RequestsCookieJar()
        self._after = cookies_after_authorize or {}
        self.calls = []

    def get(self, url, **kw):
        self.calls.append(("GET", url))
        if "sessionToken=" in url:
            for k, v in self._after.items():
                self.cookies.set(k, v)
        return self._gets.pop(0)

    def post(self, url, **kw):
        self.calls.append(("POST", url))
        return self._posts.pop(0)


AUTHN_OK = _resp(json_body={"status": "SUCCESS", "sessionToken": "tok-123"})


def test_redirect_flow_returns_the_session_cookie():
    s = FakeSession(gets=[_resp(302, headers={"location": AUTHORIZE}), _resp(200)], posts=[AUTHN_OK],
                    cookies_after_authorize={"okta1_session": "sess-value"})
    value = oc.redirect_flow_session_cookie("https://one.uat.atko.ai/api/auth/login", "okta1_session",
                                            "a@b.c", "pw", session=s)
    assert value == {"okta1_session": "sess-value"}
    assert s.calls[1] == ("POST", "https://ooo-ai.oktapreview.com/api/v1/authn")  # org taken from the redirect
    final = urlparse(s.calls[2][1])
    assert parse_qs(final.query)["sessionToken"] == ["tok-123"] and parse_qs(final.query)["state"] == ["s1"]


def test_redirect_flow_needs_a_redirect():
    s = FakeSession(gets=[_resp(200)], posts=[])
    with pytest.raises(oc.BrowserlessLoginError, match="expected a redirect"):
        oc.redirect_flow_session_cookie("https://x/login", "c", "a", "b", session=s)


@pytest.mark.parametrize("body", [{"status": "MFA_REQUIRED"}, {"status": "SUCCESS"}])
def test_mfa_or_missing_token_is_reported(body):
    s = FakeSession(gets=[_resp(302, headers={"location": AUTHORIZE})], posts=[_resp(json_body=body)])
    with pytest.raises(oc.BrowserlessLoginError, match="needs a user without MFA"):
        oc.redirect_flow_session_cookie("https://x/login", "c", "a", "b", session=s)


def test_bad_credentials_and_missing_cookie():
    s = FakeSession(gets=[_resp(302, headers={"location": AUTHORIZE})], posts=[_resp(401)])
    with pytest.raises(oc.BrowserlessLoginError, match="rejected the credentials"):
        oc.redirect_flow_session_cookie("https://x/login", "c", "a", "b", session=s)
    s = FakeSession(gets=[_resp(302, headers={"location": AUTHORIZE}), _resp(200)], posts=[AUTHN_OK])
    with pytest.raises(oc.BrowserlessLoginError, match="cookie was not set"):
        oc.redirect_flow_session_cookie("https://x/login", "okta1_session", "a", "b", session=s)


def test_authjs_flow_returns_the_session_cookie():
    s = FakeSession(
        gets=[_resp(json_body={"csrfToken": "csrf-1"}), _resp(200)],
        posts=[_resp(302, headers={"location": AUTHORIZE}), AUTHN_OK],
        cookies_after_authorize={oc.AUTHJS_COOKIE: "studio-sess"},
    )
    assert oc.authjs_session_cookie("https://studio.one.uat.atko.ai", "a@b.c", "pw", session=s) == {oc.AUTHJS_COOKIE: "studio-sess"}
    assert s.calls[1] == ("POST", "https://studio.one.uat.atko.ai/api/auth/signin/okta")


def test_authjs_flow_reports_missing_csrf_and_authorize_url():
    s = FakeSession(gets=[_resp(json_body={})], posts=[])
    with pytest.raises(oc.BrowserlessLoginError, match="no csrfToken"):
        oc.authjs_session_cookie("https://studio", "a", "b", session=s)
    s = FakeSession(gets=[_resp(json_body={"csrfToken": "c"})], posts=[_resp(200, json_body={})])
    with pytest.raises(oc.BrowserlessLoginError, match="gave no authorize URL"):
        oc.authjs_session_cookie("https://studio", "a", "b", session=s)


def test_network_errors_are_wrapped_without_details():
    s = MagicMock()
    s.get.side_effect = requests.ConnectionError("proxy refused https://secret-host")
    with pytest.raises(oc.BrowserlessLoginError, match=r"^login request failed: ConnectionError$"):
        oc.redirect_flow_session_cookie("https://x/login", "c", "a", "b", session=s)


def test_authjs_chunked_session_cookie_returns_all_parts():
    """Auth.js splits a large session (Studio UAT does): <name>.0, <name>.1 — the app needs both."""
    s = FakeSession(
        gets=[_resp(json_body={"csrfToken": "csrf-1"}), _resp(200)],
        posts=[_resp(302, headers={"location": AUTHORIZE}), AUTHN_OK],
        cookies_after_authorize={oc.AUTHJS_COOKIE + ".0": "part0", oc.AUTHJS_COOKIE + ".1": "part1",
                                 "__Host-authjs.csrf-token": "csrf"},
    )
    parts = oc.authjs_session_cookie("https://studio.one.uat.atko.ai", "a@b.c", "pw", session=s)
    assert parts == {oc.AUTHJS_COOKIE + ".0": "part0", oc.AUTHJS_COOKIE + ".1": "part1"}
