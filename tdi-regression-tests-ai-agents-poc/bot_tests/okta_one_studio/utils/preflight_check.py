"""Standalone pre-flight check: is Studio reachable and is auth actually working?

Uses the same secret resolution and login path as this suite's conftest
(``_load_studio_secrets`` + ``get_session_cookie``, both from this suite's own
``auth.py``), so what it verifies is exactly what the tests will do — no second login
path to drift. It just exercises that path once, cheaply, before a CI job spends its
whole timeout on a Playwright run that was never going to work.

Why this exists, in this suite specifically: the Studio canary runs **hourly
against two environments**, so a broken auth path costs ~48 doomed runs a day.
The sibling okta_one check (bot_tests/okta_one/utils/preflight_check.py) was
written after a DEV nightly burned its entire timeout failing 32 probes on one
broken endpoint; the same failure mode here would be 24× more expensive per day.
This is deliberately **browserless** (pure ``requests``, no Chromium) so it costs
seconds, and it reports *which stage* broke so triage starts in the right place:

    1. DNS/TLS/HTTP   — is the Studio host answering at all?
    2. NextAuth       — is /api/auth/csrf + the okta provider configured?
    3. Okta login     — do the credentials mint a session cookie?
    4. Session usable — does that cookie actually authenticate (no /signin bounce)?

Each stage is checked separately on purpose. A single "login failed" would send
someone to rotate credentials when the real problem was the host being down.

Usage (same env vars as the suite: TEST_ENV, STUDIO_BASE_URL, SECRET_NAME_LOCATOR):
    python -m bot_tests.okta_one_studio.utils.preflight_check

Exit 0 = Studio is reachable and the session authenticates. Exit 1 = it isn't,
with a GitHub Actions ``::error::`` annotation naming the stage that failed so it
shows up on the job's checks page rather than only in the log.
"""

from __future__ import annotations

import os
import sys
import time

import requests

from bot_tests.okta_one_studio.conftest import (
    _STUDIO_COOKIE_NAME,
    _STUDIO_URL_BY_ENV,
    _load_studio_secrets,
)
from bot_tests.okta_one_studio.auth import get_session_cookie

_REDIRECT_CODES = (301, 302, 303, 307, 308)
_TIMEOUT = 20
# Connection-level failures are retried before declaring the host unreachable —
# see _check_host_reachable for why (one observed 20s blip against a healthy env).
_HOST_ATTEMPTS = 3
_HOST_RETRY_WAIT = 3


def _error(stage: str, message: str) -> None:
    """Emit a GitHub Actions error annotation naming the failing stage.

    ``::error::`` is a workflow command — it renders as a red annotation on the
    job/PR checks page, not just as a log line.
    """
    print(f"::error::Studio pre-flight failed [{stage}]: {message}", flush=True)


def _ok(message: str) -> None:
    print(f"  ✓ {message}", flush=True)


def _studio_base() -> str:
    """Resolve the Studio base URL exactly as the suite's fixtures do."""
    override = os.getenv("STUDIO_BASE_URL") or os.getenv("BASE_URL")
    if override:
        return override.rstrip("/")
    env = os.getenv("TEST_ENV", "dev").lower()
    return _STUDIO_URL_BY_ENV.get(env, _STUDIO_URL_BY_ENV["dev"]).rstrip("/")


def _check_host_reachable(base_url: str) -> bool:
    """Stage 1 — the host answers HTTP at all.

    An unauthenticated GET of the base URL is expected to 307 to
    ``/signin?returnTo=/``; a 2xx is fine too (already-public page). Anything
    else, or a connection-level error, means the environment is down and no
    amount of credential fixing will help.

    Retried on connection-level errors. Observed on 2026-09-23: a single request
    hit a 20s read timeout while Studio was in fact healthy (it answers in ~1.3s,
    and the browser run 30s later worked) — one network blip must not produce a
    scary ``::error::`` claiming the environment is down. An HTTP response with an
    unexpected *status* is not retried: that is a real answer, not a blip.
    """
    last_exc: Exception | None = None

    for attempt in range(1, _HOST_ATTEMPTS + 1):
        try:
            resp = requests.get(base_url, timeout=_TIMEOUT, allow_redirects=False)
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < _HOST_ATTEMPTS:
                print(
                    f"  … {base_url} did not answer (attempt {attempt}/{_HOST_ATTEMPTS}: "
                    f"{type(exc).__name__}) — retrying in {_HOST_RETRY_WAIT}s",
                    flush=True,
                )
                time.sleep(_HOST_RETRY_WAIT)
            continue

        if resp.status_code in _REDIRECT_CODES or resp.ok:
            suffix = f" (on attempt {attempt})" if attempt > 1 else ""
            _ok(f"{base_url} responded HTTP {resp.status_code}{suffix}")
            return True

        _error(
            "host",
            f"{base_url} returned HTTP {resp.status_code} (expected a 307 to /signin or a 2xx)",
        )
        return False

    _error(
        "host",
        f"cannot reach {base_url} after {_HOST_ATTEMPTS} attempts: {last_exc!r} "
        "(DNS, TLS, VPN or the env is down)",
    )
    return False


def _check_nextauth(base_url: str) -> bool:
    """Stage 2 — NextAuth is up and the Okta provider is configured.

    Checked before attempting a login because a missing/renamed provider produces
    a login failure that looks identical to bad credentials.
    """
    try:
        csrf = requests.get(f"{base_url}/api/auth/csrf", timeout=_TIMEOUT)
        csrf.raise_for_status()
        if not csrf.json().get("csrfToken"):
            _error("nextauth", f"{base_url}/api/auth/csrf returned no csrfToken")
            return False
    except (requests.RequestException, ValueError) as exc:
        _error("nextauth", f"{base_url}/api/auth/csrf failed: {exc!r}")
        return False

    try:
        providers = requests.get(f"{base_url}/api/auth/providers", timeout=_TIMEOUT)
        providers.raise_for_status()
        available = providers.json()
    except (requests.RequestException, ValueError) as exc:
        _error("nextauth", f"{base_url}/api/auth/providers failed: {exc!r}")
        return False

    if "okta" not in available:
        _error(
            "nextauth",
            f"the 'okta' provider is not configured at {base_url} "
            f"(providers present: {sorted(available) or 'none'}) — the login flow "
            "in bot_tests/okta_one_studio/auth.py assumes it",
        )
        return False

    _ok("NextAuth is up and the 'okta' provider is configured")
    return True


def _check_credentials_present() -> bool:
    """Stage 3a — credentials were actually loaded.

    Separated from the login attempt so "the secret didn't load" is never
    reported as "the credentials are wrong".
    """
    missing = [k for k in ("TEST_USER_EMAIL", "TEST_USER_PASSWORD") if not os.getenv(k)]
    if missing:
        secret = os.getenv("SECRET_NAME_LOCATOR") or (
            f"Okta_One_Studio_{os.getenv('TEST_ENV', 'dev').upper()}_Credentials"
        )
        _error(
            "credentials",
            f"{' and '.join(missing)} not set after loading secret {secret!r} — "
            "check the secret exists, defines those keys, and that AWS credentials "
            "can read it",
        )
        return False
    _ok(f"credentials loaded for {os.getenv('TEST_USER_EMAIL')}")
    return True


def _check_login(base_url: str) -> str:
    """Stages 3b + 4 — mint a session cookie and confirm it authenticates.

    Returns the cookie value, or "" on failure. A cookie that exists but still
    gets bounced to /signin is treated as a failure: that is the exact shape of
    the problem the suite's ``authenticated_page`` fixture would otherwise hit
    once per test.
    """
    name, value = get_session_cookie()
    if not value:
        _error(
            "login",
            "the browserless NextAuth+Okta login returned no session cookie. "
            "Most likely: wrong/expired password, the account is locked, or MFA is "
            "now enrolled (this flow cannot clear an MFA challenge). See the "
            "[studio-auth] log lines above for the stage that failed.",
        )
        return ""
    _ok(f"login succeeded — got {name} ({len(value)} chars)")

    try:
        resp = requests.get(
            base_url,
            cookies={name or _STUDIO_COOKIE_NAME: value},
            timeout=_TIMEOUT,
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        _error("session", f"could not verify the session cookie against {base_url}: {exc!r}")
        return ""

    location = resp.headers.get("location", "")

    # Bounced back to the sign-in page: the login completed but the cookie is not
    # accepted. Reported first because it has a specific, actionable cause.
    if resp.status_code in _REDIRECT_CODES and "/signin" in location:
        _error(
            "session",
            f"{base_url} bounced the fresh session cookie to {location!r} — the login "
            "completed but the cookie is not accepted. Cookie-attribute or "
            "server-side-session problem, not a credentials problem.",
        )
        return ""

    # Everything else is judged by ALLOWLIST, not by exclusion. Only a 2xx means the
    # session is actually usable. Testing "not a /signin redirect" instead would report
    # "session authenticates" for 401, 403, 404, 500, 502, 503 — precisely the states
    # this probe exists to catch — and then send the browser suite in to fail as if the
    # UI had regressed.
    if resp.status_code >= 400:
        hint = {
            401: "the session is not authenticated (cookie rejected or expired server-side)",
            403: "authenticated but not authorised — the test account may lack Studio access",
            404: "route not found — check STUDIO_BASE_URL points at a real Studio host",
        }.get(
            resp.status_code,
            "Studio is erroring or unavailable" if resp.status_code >= 500
            else "unexpected client error",
        )
        _error("session", f"{base_url} returned HTTP {resp.status_code} — {hint}")
        return ""

    # A redirect that is not /signin: could be a maintenance page or a host/scheme
    # change. Not necessarily broken, but it is not a verified session either.
    if resp.status_code in _REDIRECT_CODES:
        _error(
            "session",
            f"{base_url} redirected to {location or '(no Location header)'!r} "
            f"(HTTP {resp.status_code}) instead of serving the app — cannot confirm the "
            "session. Check whether Studio moved or is showing a maintenance page.",
        )
        return ""

    if resp.status_code not in range(200, 300):
        _error(
            "session",
            f"{base_url} returned an unexpected HTTP {resp.status_code}; expected a 2xx "
            "for an authenticated session.",
        )
        return ""

    _ok(f"session authenticates against {base_url} (HTTP {resp.status_code})")
    return value


def main() -> int:
    _load_studio_secrets()
    base_url = _studio_base()

    print(f"Studio pre-flight — {base_url} (TEST_ENV={os.getenv('TEST_ENV', 'dev')})", flush=True)

    if not _check_host_reachable(base_url):
        return 1
    if not _check_nextauth(base_url):
        return 1
    if not _check_credentials_present():
        return 1
    if not _check_login(base_url):
        return 1

    print(f"Pre-flight OK: Studio at {base_url} is reachable and the session authenticates.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
