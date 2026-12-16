"""Browserless session cookies for apps behind Okta OIDC (no Playwright).

Much faster than a browser login, so prefer it for API tests and for seeding a
browser context. Both flows need a user without MFA (Okta authn must return SUCCESS).

* ``redirect_flow_session_cookie`` — apps whose login URL answers with a redirect to
  Okta (Okta One chat: ``/api/auth/login``; the Dex flow of locust/auth.py).
* ``authjs_session_cookie`` — Auth.js / NextAuth v5 apps (Okta One Studio).

Both return the session cookie as ``{name: value}``: usually one entry, but Auth.js
splits a large session into ``<name>.0``, ``<name>.1``... (Studio UAT does), and the app
needs all parts. They raise BrowserlessLoginError with a reason (never a credential)
instead of returning an empty value, so callers can fall back to a browser login or skip.
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import requests

_REDIRECTS = (301, 302, 303, 307, 308)
AUTHJS_COOKIE = "__Secure-authjs.session-token"


class BrowserlessLoginError(RuntimeError):
    """The browserless login did not produce a session cookie (reason in the message)."""


def fetch_okta_session_token(session: requests.Session, okta_org: str, email: str, password: str,
                             timeout: int = 30) -> str:
    """Exchange credentials for a one-time Okta sessionToken (Okta Authn API)."""
    resp = session.post(
        f"{okta_org.rstrip('/')}/api/v1/authn",
        json={"username": email, "password": password,
              "multiOptionalFactorEnroll": True, "warnBeforePasswordExpired": True},
        headers={"Accept": "application/json", "Content-Type": "application/json"},
        timeout=timeout,
    )
    if resp.status_code == 401:
        raise BrowserlessLoginError("Okta authn rejected the credentials (401)")
    resp.raise_for_status()
    data = resp.json()
    if data.get("status") != "SUCCESS" or not data.get("sessionToken"):
        raise BrowserlessLoginError(
            f"Okta authn status {data.get('status')!r}: this flow needs a user without MFA; use a browser login"
        )
    return data["sessionToken"]


def _with_session_token(authorize_url: str, session_token: str) -> str:
    parsed = urlparse(authorize_url)
    params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
    params["sessionToken"] = session_token
    return urlunparse(parsed._replace(query=urlencode(params)))


def session_cookie_parts(jar, cookie_name: str) -> dict[str, str]:
    """``{name: value}`` for ``cookie_name`` and its chunks (``cookie_name.0``, ``.1``, ...)."""
    return {c.name: c.value for c in jar if c.name == cookie_name or c.name.startswith(cookie_name + ".")}


def _org_of(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def redirect_flow_session_cookie(login_url: str, cookie_name: str, email: str, password: str,
                                 *, session: requests.Session | None = None, timeout: int = 30) -> dict[str, str]:
    """Login URL → 302 to Okta authorize → add sessionToken → app callback sets ``cookie_name``.

    The app's login URL must be visited first: it registers the auth state (and any
    browser-binding cookie) that its callback checks.
    """
    session = session or requests.Session()
    try:
        start = session.get(login_url, allow_redirects=False, timeout=timeout)
        if start.status_code not in _REDIRECTS or not start.headers.get("location"):
            raise BrowserlessLoginError(f"{login_url} returned HTTP {start.status_code}, expected a redirect to Okta")
        authorize_url = start.headers["location"]
        token = fetch_okta_session_token(session, _org_of(authorize_url), email, password, timeout)
        session.get(_with_session_token(authorize_url, token), allow_redirects=True, timeout=timeout)
    except requests.RequestException as exc:
        raise BrowserlessLoginError(f"login request failed: {type(exc).__name__}") from None
    parts = session_cookie_parts(session.cookies, cookie_name)
    if not parts:
        raise BrowserlessLoginError(f"login finished but the {cookie_name!r} cookie was not set")
    return parts


def authjs_session_cookie(base_url: str, email: str, password: str, *, provider: str = "okta",
                          cookie_name: str = AUTHJS_COOKIE, session: requests.Session | None = None,
                          timeout: int = 30) -> dict[str, str]:
    """NextAuth v5: csrf → POST signin/<provider> → Okta authn → authorize with sessionToken → session cookie."""
    base = base_url.rstrip("/")
    session = session or requests.Session()
    try:
        csrf = session.get(f"{base}/api/auth/csrf", timeout=timeout)
        csrf.raise_for_status()
        csrf_token = csrf.json().get("csrfToken", "")
        if not csrf_token:
            raise BrowserlessLoginError("/api/auth/csrf returned no csrfToken")
        signin = session.post(
            f"{base}/api/auth/signin/{provider}",
            data={"csrfToken": csrf_token, "callbackUrl": base, "json": "true"},
            headers={"content-type": "application/x-www-form-urlencoded"},
            allow_redirects=False, timeout=timeout,
        )
        authorize_url = signin.headers.get("location", "")
        if not authorize_url:
            try:
                authorize_url = signin.json().get("url", "")
            except ValueError:
                authorize_url = ""
        if not authorize_url:
            raise BrowserlessLoginError(f"signin/{provider} gave no authorize URL (HTTP {signin.status_code})")
        if "error" in parse_qs(urlparse(authorize_url).query, keep_blank_values=True):
            raise BrowserlessLoginError(f"signin/{provider} redirected to an Auth.js error page")
        token = fetch_okta_session_token(session, _org_of(authorize_url), email, password, timeout)
        session.get(_with_session_token(authorize_url, token), allow_redirects=True, timeout=timeout)
    except requests.RequestException as exc:
        raise BrowserlessLoginError(f"login request failed: {type(exc).__name__}") from exc
    parts = session_cookie_parts(session.cookies, cookie_name)
    if not parts:
        raise BrowserlessLoginError(f"login finished but the {cookie_name!r} cookie was not set")
    return parts
