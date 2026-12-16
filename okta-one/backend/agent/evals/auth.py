"""
Okta OIDC Authorization Code + PKCE flow for eval authentication.

Self-contained auth helper committed inside backend/agent/evals/ — no
dependency on .localdev/ (which is gitignored and not present on all machines).

Tokens are cached to backend/agent/.okta_token_cache.json so that re-login
is not required on every eval run.  The cache file is gitignored.

Usage:
    from evals.auth import ensure_auth_token

    token = ensure_auth_token()                   # use cache or interactive login
    token = ensure_auth_token(force_login=True)   # force fresh login
    token = ensure_auth_token(cli_token="...")     # use explicit token directly

Environment variables (already required by the agent runtime — no new vars):
    ISSUER             – Okta issuer URL  (e.g. https://your-org.okta.com)
    OKTA_CLIENT_ID     – OIDC client ID
    OKTA_CLIENT_SECRET – OIDC client secret (required for confidential apps)
    OKTA_REDIRECT_PORT – Local callback server port (default: 8080)
"""

import base64
import hashlib
import http.server
import json
import os
import secrets
import sys
import time
import urllib.parse
import webbrowser
from pathlib import Path

_CLIENT_ID = os.getenv("OKTA_CLIENT_ID", "")
_CLIENT_SECRET = os.getenv("OKTA_CLIENT_SECRET", "")
_SCOPES = "openid profile email offline_access"
_REDIRECT_PORT = int(os.getenv("OKTA_REDIRECT_PORT", "8080"))
_REDIRECT_URI = f"http://localhost:{_REDIRECT_PORT}/authorization-code/callback"

# Cache lives at backend/agent/.okta_token_cache.json (gitignored)
_CACHE_PATH = Path(__file__).resolve().parents[1] / ".okta_token_cache.json"


def _load_cached_token() -> str | None:
    """Return cached access token if it exists and has >5 min remaining."""
    if not _CACHE_PATH.exists():
        return None
    try:
        data = json.loads(_CACHE_PATH.read_text())
        if data.get("expires_at", 0) > time.time() + 300:
            return data["access_token"]
    except (json.JSONDecodeError, KeyError):
        pass
    return None


def _save_cache(access_token: str, expires_in: int, refresh_token: str | None = None) -> None:
    _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    data: dict = {
        "access_token": access_token,
        "expires_at": time.time() + expires_in,
    }
    # Persist the refresh token; fall back to whatever is already cached so
    # it is never silently dropped when a refreshed response omits it.
    if refresh_token:
        data["refresh_token"] = refresh_token
    elif _CACHE_PATH.exists():
        try:
            existing = json.loads(_CACHE_PATH.read_text())
            if existing.get("refresh_token"):
                data["refresh_token"] = existing["refresh_token"]
        except Exception:
            pass
    _CACHE_PATH.write_text(json.dumps(data, indent=2))


def _run_login() -> str:
    """Run interactive OIDC Authorization Code + PKCE flow via browser."""
    issuer = (os.getenv("ISSUER") or "").strip().rstrip("/")
    if not issuer:
        raise RuntimeError("[auth] ISSUER env var required for Okta login")

    # ── PKCE parameters ────────────────────────────────────────────────────────
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).rstrip(b"=").decode()
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)

    # ── Okta org authorization server endpoints ────────────────────────────────
    auth_url = f"{issuer}/oauth2/v1/authorize?" + urllib.parse.urlencode({
        "client_id": _CLIENT_ID,
        "response_type": "code",
        "scope": _SCOPES,
        "redirect_uri": _REDIRECT_URI,
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    token_url = f"{issuer}/oauth2/v1/token"

    # ── Local callback server ──────────────────────────────────────────────────
    captured_code: list[str | None] = [None]

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" in qs and qs.get("state", [None])[0] == state:
                captured_code[0] = qs["code"][0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(
                    b"<h1>Login successful!</h1><p>You can close this tab.</p>"
                )
            else:
                self.send_response(400)
                self.end_headers()
                err = qs.get(
                    "error_description",
                    qs.get("error", ["Unknown error"]),
                )[0]
                self.wfile.write(f"Login failed: {err}".encode())

        def log_message(self, *_args):  # noqa: N802
            pass  # suppress noisy server logs

    try:
        srv = http.server.HTTPServer(("127.0.0.1", _REDIRECT_PORT), _Handler)
    except OSError as exc:
        print(
            "[auth] ERROR: Failed to start local Okta callback server on "
            f"127.0.0.1:{_REDIRECT_PORT}: {exc}"
        )
        print(
            "[auth] Try setting OKTA_REDIRECT_PORT to a different unused local "
            "port and retrying."
        )
        sys.exit(1)
    srv.timeout = 120

    print("[auth] Opening browser for Okta login...")
    print(f"[auth] If browser doesn't open, visit:\n  {auth_url}\n")
    webbrowser.open(auth_url)

    srv.handle_request()
    srv.server_close()

    if not captured_code[0]:
        raise RuntimeError("[auth] No authorization code received")

    # ── Exchange code for tokens ───────────────────────────────────────────────
    import httpx  # already an agent dependency  # noqa: PLC0415

    token_data = {
        "grant_type": "authorization_code",
        "code": captured_code[0],
        "redirect_uri": _REDIRECT_URI,
        "client_id": _CLIENT_ID,
        "code_verifier": verifier,
    }
    if _CLIENT_SECRET:
        token_data["client_secret"] = _CLIENT_SECRET

    resp = httpx.post(token_url, data=token_data, timeout=10.0)
    if resp.status_code != 200:
        hint = ""
        if resp.status_code == 401 and not _CLIENT_SECRET:
            hint = (
                "\n[auth] HINT: This Okta app may require a client_secret. "
                "Set OKTA_CLIENT_SECRET in your .env file."
            )
        raise RuntimeError(
            f"[auth] Token exchange failed ({resp.status_code}): {resp.text}{hint}"
        )
    body = resp.json()

    access_token = body["access_token"]
    expires_in = body.get("expires_in", 3600)
    _save_cache(access_token, expires_in, refresh_token=body.get("refresh_token"))
    print(f"[auth] Token acquired and cached (expires in {expires_in}s)")
    return access_token


def _load_refresh_token() -> str | None:
    """Return the cached refresh token, if any."""
    if not _CACHE_PATH.exists():
        return None
    try:
        return json.loads(_CACHE_PATH.read_text()).get("refresh_token")
    except Exception:
        return None


def _try_silent_refresh() -> str | None:
    """Silently obtain a new access token using the cached refresh token.

    Returns the new access token on success, or None if the refresh token is
    absent, expired, or the Okta request fails.  Never opens a browser.
    """
    import httpx  # already an agent dependency  # noqa: PLC0415

    refresh_token = _load_refresh_token()
    if not refresh_token:
        return None

    issuer = (os.getenv("ISSUER") or "").strip().rstrip("/")
    if not issuer:
        return None

    token_data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": _CLIENT_ID,
        "scope": _SCOPES,
    }
    if _CLIENT_SECRET:
        token_data["client_secret"] = _CLIENT_SECRET

    try:
        resp = httpx.post(f"{issuer}/oauth2/v1/token", data=token_data, timeout=10.0)
        if resp.status_code == 200:
            body = resp.json()
            access_token = body["access_token"]
            expires_in = body.get("expires_in", 3600)
            # Some IdPs rotate the refresh token on each use
            _save_cache(access_token, expires_in, refresh_token=body.get("refresh_token"))
            print(f"[auth] Token silently refreshed (expires in {expires_in}s)")
            return access_token
    except Exception as exc:  # noqa: BLE001
        print(f"[auth] Silent refresh attempt failed: {exc}")
    return None


def refresh_auth_token() -> str | None:
    """Public helper: silently refresh the access token using the cached
    refresh token.  Returns the new access token, or None if refresh is
    unavailable (e.g. no cached refresh token, Okta error).  Never opens
    a browser — the caller must handle the None case.
    """
    return _try_silent_refresh()


def ensure_auth_token(
    cli_token: str | None = None,
    force_login: bool = False,
) -> str | None:
    """Return a valid Okta access token, acquiring one interactively if needed.

    Priority:
      1. cli_token (--auth-token flag)
      2. Cached token from backend/agent/.okta_token_cache.json (unless force_login)
      3. Silent token refresh via cached refresh_token (unless force_login)
      4. Interactive browser login via OIDC auth-code + PKCE
    """
    if cli_token:
        print("[auth] Using provided auth token")
        return cli_token

    if not force_login:
        cached = _load_cached_token()
        if cached:
            print("[auth] Using cached Okta token")
            return cached

        refreshed = _try_silent_refresh()
        if refreshed:
            return refreshed

    return _run_login()
