"""
Pluggable authentication for load tests.

Only the master (or standalone) process ever performs the actual headless OIDC
login — ensure_fresh_session_cookie() does this and publishes the result to the
SESSION_COOKIE key of auth_config["secret_name"] in AWS Secrets Manager. Test
users never log in themselves: _get_cached_cookie() (called from
locust_user.py for every worker/user) just reads SESSION_COOKIE back out of
Secrets Manager.

auth_config is a module-level dict set by the entry-point (or refresh_cookie.py)
before any auth calls are made.

The login itself is pluggable: login() dispatches on auth_config["login_flow"]
to one of _LOGIN_FLOWS ("dex" for Okta One's Dex-backed app, "authjs" for
Auth.js/NextAuth v5 apps such as Okta Studio). Only the app-side half differs —
the Okta sessionToken exchange and the authorize/callback follow are shared (see
_fetch_session_token / _complete_authorize). To add a flow, write a function with
the same signature and register it in _LOGIN_FLOWS; no caller changes.

To add a new auth method (i.e. how workers present credentials, as opposed to how
the master logs in), see locust_user.py.
"""
import json
import os
import threading
import time

import requests

from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

import logging

logger = logging.getLogger(__name__)

auth_config: dict = {}

_AUTH_CACHE_LOCK = threading.Lock()
_auth_cache: dict = {}  # {"value": str, "expires_at": float}
_AUTH_CACHE_TTL = int(os.environ.get("AUTH_CACHE_TTL", "3600"))
_AUTH_CACHE_FILE = os.environ.get("AUTH_CACHE_FILE", "/tmp/locust_auth_cache.json")
_SECRETS_LOCK = threading.Lock()
_secrets_ready = threading.Event()
_loaded_secret_name: str | None = None

_MASTER_CACHE_LOCK = threading.Lock()
_master_cache: dict = {}  # {"expires_at": float}


def static_cookie_active() -> bool:
    """True when "Use Static Cookie" is ticked and a cookie has been pasted in."""
    return bool(auth_config.get("use_static_cookie") and (auth_config.get("static_cookie") or "").strip())


def static_cookie_header() -> str:
    """The pasted cookie as a Cookie request-header value.

    Accepts the full header (``a=1; b=2``, optionally prefixed ``Cookie:``) or just the
    raw value of the session cookie, in which case auth.cookie_name is prepended."""
    raw = (auth_config.get("static_cookie") or "").strip()
    if raw.lower().startswith("cookie:"):
        raw = raw[len("cookie:"):].strip()
    name = auth_config.get("cookie_name") or ""
    if name and not raw.startswith(f"{name}=") and ";" not in raw:
        return f"{name}={raw}"
    return raw


def _ensure_secrets_loaded() -> None:
    secret_name = auth_config.get("secret_name")
    global _loaded_secret_name
    if _secrets_ready.is_set() and _loaded_secret_name == secret_name:
        return
    with _SECRETS_LOCK:
        if not (_secrets_ready.is_set() and _loaded_secret_name == secret_name):
            _secrets_ready.clear()
            # Drop any static cookie from a previously-loaded secret so it can't leak across
            # environments (e.g. switching prod→uat in the local UI); only the new secret's
            # SESSION_COOKIE, if any, should remain in the environment after the load below.
            os.environ.pop("SESSION_COOKIE", None)
            os.environ["SECRET_NAME_LOCATOR"] = secret_name or ""
            count = SecretManagerHelper.load_secrets_to_env()
            if count == 0:
                raise RuntimeError(
                    f"SecretManagerHelper injected 0 secrets from "
                    f"'{secret_name}' — "
                    f"check AWS credentials and that the secret exists and is non-empty"
                )
            _loaded_secret_name = secret_name
            _secrets_ready.set()
    _secrets_ready.wait()


def _get_cached_cookie(force: bool = False) -> str:
    """Return a cached cookie, re-reading it from Secrets Manager when the cache
    is stale or force is set.

    Checks in-memory first (shared across greenlets in this worker process),
    then falls back to a file so workers on the same host can reuse a value
    read back by whichever worker fetched it first. Falls through to a fresh
    Secrets Manager read when there is no cookie, the cached one expired, or
    force is True — this applies in every environment, including ECS.

    Test users never perform the OIDC login themselves — this only ever reads
    the SESSION_COOKIE the master already published (see
    ensure_fresh_session_cookie()), so a burst of user spawns can't hammer the
    IdP with concurrent logins.
    """
    _ensure_secrets_loaded()

    global _auth_cache
    with _AUTH_CACHE_LOCK:
        now = time.time()
        if not force:
            if _auth_cache.get("expires_at", 0) > now:
                if cached := _auth_cache.get("value"):
                    return cached
            try:
                with open(_AUTH_CACHE_FILE) as f:
                    data = json.load(f)
                if data.get("expires_at", 0) > now and data.get("value"):
                    _auth_cache = data
                    return _auth_cache["value"]
            except (OSError, KeyError, json.JSONDecodeError):
                pass
        value = _fetch_session_cookie_from_secret()
        _auth_cache = {"value": value, "expires_at": now + _AUTH_CACHE_TTL}
        try:
            with open(_AUTH_CACHE_FILE, "w") as f:
                json.dump(_auth_cache, f)
        except OSError:
            pass
        return value


def _fetch_session_cookie_from_secret() -> str:
    """Read the SESSION_COOKIE key back out of auth_config["secret_name"].

    The master is the only writer of this key (see ensure_fresh_session_cookie());
    this is the read side used by every test user.
    """
    secret_name = auth_config.get("secret_name")
    if not secret_name:
        raise ValueError("auth.secret_name must be set for cookie authentication")
    value = SecretManagerHelper().fetch_secrets([secret_name]).get("SESSION_COOKIE")
    if not value:
        raise RuntimeError(
            f"SESSION_COOKIE not found in secret {secret_name!r} — the master "
            f"should publish it before test users start (see auth.ensure_fresh_session_cookie)"
        )
    return value


def _invalidate_cache() -> None:
    """Discard the cached cookie (memory and the on-disk file), on both the
    worker-side read cache and the master-side freshness bookkeeping.

    Called whenever auth_config's effective auth_base_url/login_url/cookie_name/
    secret_name change (e.g. switching environments in the Tests UI) — without
    this, _get_cached_cookie() would keep serving a cookie obtained under the
    previous settings until it naturally expires via TTL, and the master
    wouldn't know it needs to publish a new one for the new settings.
    """
    global _auth_cache, _master_cache
    with _AUTH_CACHE_LOCK:
        _auth_cache = {}
        try:
            os.remove(_AUTH_CACHE_FILE)
        except OSError:
            pass
    with _MASTER_CACHE_LOCK:
        _master_cache = {}


def _check_cookie_valid(check_url: str) -> bool:
    """Lightweight liveness check for the currently-published SESSION_COOKIE."""
    cookie_name = auth_config.get("cookie_name", "")
    cookie_value = os.environ.get("SESSION_COOKIE")
    if not cookie_name or not cookie_value:
        return False
    try:
        resp = requests.get(check_url, cookies={cookie_name: cookie_value}, timeout=10)
        return resp.status_code not in (401, 403)
    except requests.RequestException:
        return False


def ensure_cookie_published(check_url: str | None = None) -> bool:
    """Master-only: guarantee the ACTIVE secret has a SESSION_COOKIE, without raising.

    Call this immediately before test users spawn. ensure_fresh_session_cookie() is
    otherwise only driven by the master's polling loop
    (locustfile._master_auth_refresh_loop, AUTH_MASTER_CHECK_INTERVAL, 60s by default).
    Selecting a different environment repoints auth_config at that environment's secret
    and drops the cached cookie (locustfile._apply_env_auth_overrides) but does NOT
    publish one for the new secret — so a run started inside that window spawns workers
    against a secret whose SESSION_COOKIE has never been written. Every user then dies
    in on_start with "SESSION_COOKIE not found in secret ...", the run records zero
    requests, and the cookie lands up to a minute later, making it look intermittent
    when it is really just a race against the poll interval.

    A no-op for non-cookie auth, and cheap when the current cookie is still fresh and
    valid — ensure_fresh_session_cookie only performs a login when one is needed.

    Returns True when a cookie is known to be published, False when it could not be.
    Never raises: an auth problem should surface as failed requests through the normal
    per-user path rather than stopping the run from starting at all.
    """
    if auth_config.get("method") != "cookie":
        return True
    try:
        ensure_fresh_session_cookie(check_url=check_url)
        return True
    except Exception:
        logger.exception(
            "[auth] Could not publish SESSION_COOKIE for secret %r before spawning "
            "users — test users may fail to authenticate",
            auth_config.get("secret_name"),
        )
        return False


def ensure_fresh_session_cookie(check_url: str | None = None, force: bool = False) -> None:
    """Master-only: regenerate and publish SESSION_COOKIE if it's due for it.

    Regenerates when the cached freshness window has elapsed, when force is
    set, or — if check_url is given — when a live request with the current
    cookie comes back 401/403. Otherwise this is a no-op, so calling it on a
    tight poll loop is cheap.

    Regeneration performs the one and only headless OIDC login (via login(),
    which dispatches to the profile's configured login_flow) and writes the
    result to the SESSION_COOKIE key of auth_config["secret_name"], where every
    test user reads it back from (see _get_cached_cookie()). This must only be
    called from the master/standalone process, never from a worker — the whole
    point is that there's exactly one login in flight at a time, however many
    test users are spawning.
    """
    # A custom override cookie pasted in the web UI is applied by every user directly (see
    # locust_user), so there is nothing to log in for or publish.
    if static_cookie_active():
        return

    _ensure_secrets_loaded()

    global _master_cache
    with _MASTER_CACHE_LOCK:
        now = time.time()
        needs_refresh = force or _master_cache.get("expires_at", 0) <= now
        if not needs_refresh and check_url:
            needs_refresh = not _check_cookie_valid(check_url)
        if not needs_refresh:
            return

        secret_name = auth_config.get("secret_name")
        if not secret_name:
            raise ValueError("auth.secret_name must be set for cookie authentication")

        value = login()
        if value is None:
            raise RuntimeError(
                f"Authentication succeeded but cookie {auth_config.get('cookie_name')!r} "
                f"was not found in the session — check auth.cookie_name in load_profile.yml"
            )
        SecretManagerHelper().write_secret_key(secret_name, "SESSION_COOKIE", value)
        os.environ["SESSION_COOKIE"] = value
        _master_cache = {"expires_at": now + _AUTH_CACHE_TTL}
        logger.info("[auth] Published refreshed SESSION_COOKIE to secret %r", secret_name)


def _resolve_auth_fields(
    auth_base_url: str | None,
    login_url: str | None,
    cookie_name: str | None,
) -> tuple[str, str, str]:
    """Fill each unset argument from auth_config and fail if any is still blank.

    Shared by both login flows so they resolve and validate the same three
    fields identically — a caller may target a specific environment's auth flow
    directly, and anything left unset falls back to auth_config's value (the
    base auth.* fields, or whatever the caller has already resolved there).
    """
    auth_base_url = auth_base_url or auth_config.get("auth_base_url") or ""
    login_url     = login_url or auth_config.get("login_url") or ""
    cookie_name   = cookie_name or auth_config.get("cookie_name") or ""

    missing = [
        k for k, v in {
            "auth.auth_base_url": auth_base_url,
            "auth.login_url": login_url,
            "auth.cookie_name": cookie_name,
        }.items()
        if not v
    ]
    if missing:
        raise RuntimeError(
            "Cookie auth misconfigured: missing "
            + ", ".join(missing)
            + " in load_profile.yml"
        )
    return auth_base_url, login_url, cookie_name


def _fetch_session_token(session: requests.Session, auth_base_url: str) -> str:
    """Exchange the test user's credentials for an Okta sessionToken.

    Okta's Session API step, identical for every app-side login flow — the
    sessionToken it returns is what lets the later authorize call skip the
    interactive login form.
    """
    try:
        username = os.environ["TEST_USER_EMAIL"]
        password = os.environ["TEST_USER_PASSWORD"]
    except KeyError as e:
        raise RuntimeError(
            f"Missing credential env var {e} — expected to be loaded from secret "
            f"'{auth_config.get('secret_name')}' via SecretManagerHelper"
        ) from e

    resp = session.post(
        f"{auth_base_url}/api/v1/authn",
        json={
            "username": username,
            "password": password,
            "multiOptionalFactorEnroll": True,
            "warnBeforePasswordExpired": True
        },
        headers={"Accept": "application/json", "Content-Type": "application/json"},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()

    if data.get("status") != "SUCCESS":
        raise RuntimeError(f"Unable to get session token: {data.get('status')}")

    return data["sessionToken"]


def _complete_authorize(session: requests.Session, okta_url: str, session_token: str) -> None:
    """Inject sessionToken into the authorize URL and follow the redirect chain.

    Okta sees a valid sessionToken, skips the login form, and redirects to the
    app's callback with an auth code; the app validates state, exchanges the
    code for tokens, and sets its session cookie on `session`.
    """
    parsed = urlparse(okta_url)
    params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
    params["sessionToken"] = session_token

    session.get(
        urlunparse(parsed._replace(query=urlencode(params))),
        allow_redirects=True,
    )


def login(
    auth_base_url: str | None = None,
    login_url: str | None = None,
    cookie_name: str | None = None,
) -> str | None:
    """Return a session cookie value using the profile's configured login flow.

    Dispatches on auth_config["login_flow"] — the app-side login differs by
    framework even though the Okta half is identical:
      * "dex"    — Okta One's Dex-backed app; GET /login returns a redirect
      * "authjs" — Auth.js / NextAuth v5 apps (e.g. Okta Studio); needs a CSRF
                   token and a form POST to start the flow

    This is the single entry point for every caller that needs a fresh cookie
    (ensure_fresh_session_cookie() on the master, refresh_cookie.py as a deploy
    pre-step), so adding a flow never means touching those call sites.
    """
    flow = auth_config.get("login_flow") or "dex"
    strategy = _LOGIN_FLOWS.get(flow)
    if strategy is None:
        raise ValueError(
            f"Unknown login_flow {flow!r}. Registered flows: {list(_LOGIN_FLOWS)}"
        )
    return strategy(auth_base_url, login_url, cookie_name)


def authenticate_cookie(
    auth_base_url: str | None = None,
    login_url: str | None = None,
    cookie_name: str | None = None,
) -> str | None:
    """Return a session cookie value via headless OIDC login.

    Combines Okta's Session API with the app's authorization code flow:
      1. POST /api/v1/authn with credentials → sessionToken
      2. GET /login on the app → registers auth state + PKCE verifier server-side,
         returns a redirect to Okta's authorize endpoint
      3. Inject sessionToken into that URL → Okta skips the login form and
         redirects to the callback with an auth code
      4. App callback validates state, exchanges code for tokens, sets session cookie

    The /login step is required — going directly to Okta bypasses the app's
    state registration, causing the callback to reject with "invalid or expired
    Auth state".

    auth_base_url/login_url/cookie_name let a caller target a specific
    environment's auth flow directly; any left unset fall back to
    auth_config's value (the base auth.* fields, or whatever the caller has
    already resolved for the current environment there).

    This is the "dex" login flow — reached via login() when the profile sets
    auth.login_flow: dex (the default). Test users never call this directly;
    they read the cookie it produces back out of Secrets Manager via
    _get_cached_cookie().
    """
    session = requests.Session()

    logger.info("[auth] Generating new session cookie (dex)...")

    auth_base_url, login_url, cookie_name = _resolve_auth_fields(
        auth_base_url, login_url, cookie_name
    )

    # 1. Exchange credentials for session token
    session_token = _fetch_session_token(session, auth_base_url)

    # 2. Get /login
    resp_login = session.get(login_url, allow_redirects=False)
    if resp_login.status_code not in (301, 302, 303, 307, 308):
        raise RuntimeError(
            f"/login returned HTTP {resp_login.status_code} instead of a redirect — "
            f"check LOGIN_URL and that the app is reachable"
        )
    okta_url = resp_login.headers["Location"]

    # 3 & 4. Inject session token, then callback sets the session cookie
    _complete_authorize(session, okta_url, session_token)

    logger.info("[auth] Generated new session cookie")

    return session.cookies.get(cookie_name)


def authenticate_cookie_authjs(
    auth_base_url: str | None = None,
    login_url: str | None = None,
    cookie_name: str | None = None,
) -> str | None:
    """Return a session cookie value via headless OIDC login against an
    Auth.js / NextAuth v5 app (e.g. Okta Studio).

    Same Okta half as the dex flow, different app half. Auth.js does not expose
    a GET endpoint that starts the flow — it requires a CSRF token and a form
    POST:
      1. GET  {login_url}/csrf → csrfToken (also sets the csrf cookie)
      2. POST {login_url}/signin/{provider} with that token → redirect to Okta's
         authorize endpoint, and sets the PKCE verifier + state cookies
      3. POST /api/v1/authn with credentials → sessionToken
      4. Inject sessionToken into the authorize URL → Okta skips the login form,
         the app callback exchanges the code and sets the session cookie

    Steps 1-2 are not optional: hitting the signin endpoint with GET returns
    `error=Configuration`, and POSTing without the token returns
    `error=MissingCSRF` — in both cases Auth.js never registers the
    server-side state or PKCE verifier, so the callback rejects the auth code.

    Here `login_url` is the Auth.js base route (e.g.
    https://studio.one.uat.atko.ai/api/auth), not a single /login endpoint.
    """
    session = requests.Session()

    logger.info("[auth] Generating new session cookie (authjs)...")

    auth_base_url, login_url, cookie_name = _resolve_auth_fields(
        auth_base_url, login_url, cookie_name
    )
    auth_base = login_url.rstrip("/")
    provider = auth_config.get("provider") or "okta"

    # 1. CSRF token — Auth.js rejects the signin POST without it
    resp_csrf = session.get(f"{auth_base}/csrf", timeout=30)
    resp_csrf.raise_for_status()
    try:
        csrf_token = resp_csrf.json()["csrfToken"]
    except (ValueError, KeyError) as e:
        raise RuntimeError(
            f"No csrfToken in {auth_base}/csrf response — check auth.login_url points at "
            f"the Auth.js base route (e.g. https://host/api/auth)"
        ) from e
    if not csrf_token:
        raise RuntimeError(f"{auth_base}/csrf returned an empty csrfToken")

    # 2. Begin the provider flow — registers state + PKCE verifier server-side
    resp_signin = session.post(
        f"{auth_base}/signin/{provider}",
        data={"csrfToken": csrf_token, "callbackUrl": auth_config.get("callback_url") or "/"},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        allow_redirects=False,
        timeout=30,
    )
    if resp_signin.status_code not in (301, 302, 303, 307, 308):
        raise RuntimeError(
            f"{auth_base}/signin/{provider} returned HTTP {resp_signin.status_code} instead "
            f"of a redirect — check auth.login_url and that provider {provider!r} exists "
            f"(see {auth_base}/providers)"
        )
    okta_url = resp_signin.headers["Location"]

    # Auth.js reports its own failures as a redirect to an error page rather than a
    # non-3xx status, so surface that error code instead of carrying on and failing
    # later with a confusing "cookie not found".
    error = parse_qs(urlparse(okta_url).query).get("error", [None])[0]
    if error:
        raise RuntimeError(
            f"Auth.js rejected the signin request: error={error} (redirected to {okta_url})"
        )

    # 3. Exchange credentials for session token
    session_token = _fetch_session_token(session, auth_base_url)

    # 4. Inject session token, then callback sets the session cookie
    _complete_authorize(session, okta_url, session_token)

    logger.info("[auth] Generated new session cookie")

    return session.cookies.get(cookie_name)


# Registered login flows, selected per-profile by auth.login_flow (see login()).
# Both entries take (auth_base_url, login_url, cookie_name) and return the cookie
# value, so login() can dispatch without knowing which app framework it's talking to.
_LOGIN_FLOWS = {
    "dex": authenticate_cookie,
    "authjs": authenticate_cookie_authjs,
}
