"""Browserless session-cookie auth for the Okta One UDP (Studio) smoke suite.

Studio (studio.one.dev.atko.ai) authenticates with **Auth.js / NextAuth v5**
using an Okta OIDC provider — a different flow and a different session cookie
(``__Secure-authjs.session-token``) than the okta_one app (``okta1_session``).

This performs the whole sign-in with ``requests`` only (no Playwright/browser),
which is far lighter as a pre-test step than driving Chromium. Modeled on
tdi_ai_testing/locust/auth.py, adapted to NextAuth:

  1. GET  /api/auth/csrf                         → csrfToken (+ csrf cookie)
  2. POST /api/auth/signin/okta (json=true)      → Okta authorize URL
  3. POST {okta_org}/api/v1/authn with creds     → one-time sessionToken
  4. GET  authorize URL + sessionToken (follow)  → NextAuth callback sets
                                                    __Secure-authjs.session-token

The Okta org host is discovered from step 2's authorize URL, so nothing about
the IdP is hardcoded. Credentials come from ``TEST_USER_EMAIL`` /
``TEST_USER_PASSWORD``, which the conftest loads from the Studio credentials
secret (``SECRET_NAME_LOCATOR``) before calling get_session_cookie().

get_session_cookie() returns ``(cookie_name, cookie_value)`` and returns
``("", "")`` on any failure; the ``client`` fixture turns that into a test failure.
"""

from __future__ import annotations

import os
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import requests

# Studio base per environment (the NextAuth app lives on the studio host itself,
# not on one.<env>.atko.ai). Overridable via STUDIO_BASE_URL / BASE_URL.
_STUDIO_URL_BY_ENV = {
    "dev": "https://studio.one.dev.atko.ai",
    "uat": "https://studio.one.uat.atko.ai",
    "prod": "https://studio.one.atko.ai",
}

# NextAuth v5 issues the session under this cookie name (host-prefixed, HTTPS).
_COOKIE_NAME = "__Secure-authjs.session-token"
_REDIRECT_CODES = (301, 302, 303, 307, 308)


def _studio_base() -> str:
    """Resolve the Studio base URL: explicit override, else per-TEST_ENV default."""
    if override := (os.getenv("STUDIO_BASE_URL") or os.getenv("BASE_URL")):
        return override.rstrip("/")
    env = os.getenv("TEST_ENV", "dev").lower()
    return _STUDIO_URL_BY_ENV.get(env, _STUDIO_URL_BY_ENV["dev"])


def _session_cookie_value(session: requests.Session) -> str:
    """Return the session JWT, reassembling Auth.js chunked cookies if needed.

    When the encrypted session exceeds ~4KB, Auth.js splits it into
    ``<name>.0``, ``<name>.1``, ... instead of a single ``<name>`` cookie.
    Concatenating the chunks in index order yields the original value, which
    Auth.js also accepts back as a single cookie.
    """
    if value := session.cookies.get(_COOKIE_NAME):
        return value
    prefix = f"{_COOKIE_NAME}."
    chunks = {}
    for cookie in session.cookies:
        suffix = cookie.name[len(prefix):] if cookie.name.startswith(prefix) else ""
        if suffix.isdigit():
            chunks[int(suffix)] = cookie.value
    return "".join(chunks[i] for i in sorted(chunks))


def get_session_cookie() -> tuple[str, str]:
    """Perform a browserless NextAuth+Okta login.

    Returns ``(cookie_name, cookie_value)`` for the Studio session cookie, or
    ``("", "")`` on any failure (missing creds, MFA challenge, unexpected
    response, cookie not set).
    """
    email = os.getenv("TEST_USER_EMAIL", "")
    password = os.getenv("TEST_USER_PASSWORD", "")
    if not email or not password:
        print("  [udp-auth] TEST_USER_EMAIL / TEST_USER_PASSWORD not set — cannot log in", flush=True)
        return "", ""

    base = _studio_base()
    session = requests.Session()

    try:
        # 1. CSRF token (also sets the __Host-authjs.csrf-token cookie).
        csrf_resp = session.get(f"{base}/api/auth/csrf", timeout=30)
        csrf_resp.raise_for_status()
        csrf_token = csrf_resp.json().get("csrfToken", "")
        if not csrf_token:
            print("  [udp-auth] /api/auth/csrf returned no csrfToken", flush=True)
            return "", ""

        # 2. Kick off the Okta provider sign-in; json=true makes NextAuth return
        #    the authorize URL as a redirect/JSON instead of an HTML page.
        signin_resp = session.post(
            f"{base}/api/auth/signin/okta",
            data={"csrfToken": csrf_token, "callbackUrl": base, "json": "true"},
            headers={"content-type": "application/x-www-form-urlencoded"},
            allow_redirects=False,
            timeout=30,
        )
        authorize_url = signin_resp.headers.get("location", "")
        if not authorize_url:
            try:
                authorize_url = signin_resp.json().get("url", "")
            except ValueError:
                authorize_url = ""
        if not authorize_url:
            print(
                f"  [udp-auth] signin/okta gave no authorize URL "
                f"(HTTP {signin_resp.status_code})",
                flush=True,
            )
            return "", ""

        parsed_authorize = urlparse(authorize_url)
        okta_org = f"{parsed_authorize.scheme}://{parsed_authorize.netloc}"

        # 3. Exchange credentials for a one-time session token against that org.
        authn_resp = session.post(
            f"{okta_org}/api/v1/authn",
            json={
                "username": email,
                "password": password,
                "multiOptionalFactorEnroll": True,
                "warnBeforePasswordExpired": True,
            },
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            timeout=30,
        )
        authn_resp.raise_for_status()
        data = authn_resp.json()
        if data.get("status") != "SUCCESS":
            # e.g. MFA_REQUIRED / MFA_ENROLL — this browserless flow can't clear those.
            print(f"  [udp-auth] Okta authn did not return SUCCESS: status={data.get('status')!r}", flush=True)
            return "", ""
        session_token = data.get("sessionToken")
        if not session_token:
            print("  [udp-auth] authn SUCCESS but no sessionToken in response", flush=True)
            return "", ""

        # 4. Inject sessionToken into the authorize URL and follow to the
        #    NextAuth callback, which sets __Secure-authjs.session-token.
        params = {k: v[0] for k, v in parse_qs(parsed_authorize.query).items()}
        params["sessionToken"] = session_token
        authorize_with_token = urlunparse(parsed_authorize._replace(query=urlencode(params)))
        session.get(authorize_with_token, allow_redirects=True, timeout=30)

        cookie = _session_cookie_value(session)
        if not cookie:
            print(f"  [udp-auth] login completed but {_COOKIE_NAME!r} cookie was not set", flush=True)
            return "", ""
        print("  [udp-auth] ✓ Obtained Studio session via browserless NextAuth+Okta login", flush=True)
        return _COOKIE_NAME, cookie
    except requests.RequestException as exc:
        print(f"  [udp-auth] login request failed: {exc}", flush=True)
        return "", ""
