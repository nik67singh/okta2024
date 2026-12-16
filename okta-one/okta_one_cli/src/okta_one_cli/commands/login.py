"""Login command — PKCE authorize with Okta, then exchange via the API."""

from __future__ import annotations

import http.server
import time
import urllib.parse
import webbrowser
from typing import Any

import httpx

from okta_one_cli.helpers.config_file import OktaOneConfig
from okta_one_cli.helpers.token import save_access_token
from okta_one_cli.helpers.console import console, print_error, print_success

CALLBACK_TIMEOUT_SECONDS = 20
CALLBACK_HOST = "localhost"
CALLBACK_PORT = 8765
CALLBACK_PATH = "/api/auth/callback"



def _exchange_code_via_api(api_base: str, code: str, state: str) -> dict[str, Any]:
    resp = httpx.post(
        f"{api_base}/api/v1/auth/exchange-code",
        json={"code": code, "state": state},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


class _CallbackHandler(http.server.BaseHTTPRequestHandler):
    """Minimal handler that captures the OAuth callback query params."""

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != CALLBACK_PATH:
            self._respond(404, "Not found")
            return

        params = dict(urllib.parse.parse_qsl(parsed.query))
        self.server._callback_params = params  # type: ignore[attr-defined]
        self._respond(200, "Login successful. You may close this tab.")

    def _respond(self, status: int, body: str) -> None:
        encoded = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, *args: Any) -> None:  # silence request logs
        pass



def login_main(args) -> None:
    config = OktaOneConfig()

    api_base = config.require_current_url()
    if not api_base:
        return
    api_base = api_base.rstrip("/")

    try:
        resp = httpx.get(f"{api_base}/api/v1/auth/login", params={"app": "cli"}, timeout=30)
        resp.raise_for_status()
    except Exception:
        print_error(f"Cannot reach {api_base}. Please check your network connection.")
        return

    redirect_url = resp.json().get("redirect_url")
    if not redirect_url:
        print_error("Login failed: API response missing redirect_url.")
        return

    state = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(redirect_url).query)).get("state")
    if not state:
        print_error("Login failed: redirect URL missing OAuth state.")
        return
    try:
        server = http.server.HTTPServer((CALLBACK_HOST, CALLBACK_PORT), _CallbackHandler)
    except OSError as e:
        print_error(f"Login failed: cannot listen on {CALLBACK_HOST}:{CALLBACK_PORT} ({e}).")
        return
    server._callback_params = None  # type: ignore[attr-defined]
    server.timeout = CALLBACK_TIMEOUT_SECONDS

    try:
        webbrowser.open(redirect_url)
        console.print("Browser opened for login. Waiting for callback...")

        deadline = time.monotonic() + CALLBACK_TIMEOUT_SECONDS
        while server._callback_params is None:
            if time.monotonic() >= deadline:
                print_error("Login failed: timed out waiting for callback.")
                return
            server.handle_request()

        params = server._callback_params  # type: ignore[attr-defined]
    finally:
        server.server_close()

    code = params.get("code")
    if not code:
        print_error(f"Login failed: {params.get('error_description', params.get('error', 'No code received'))}")
        return

    returned_state = params.get("state")
    if not returned_state or returned_state != state:
        print_error("Login failed: OAuth state mismatch (possible CSRF attempt).")
        return

    try:
        token_data = _exchange_code_via_api(api_base, code, state)
    except Exception as e:
        print_error(f"Token exchange failed: {e}")
        return

    access_token = token_data.get("access_token")
    if not access_token:
        print_error("Login failed: No access token in response.")
        return

    save_access_token(access_token)
    print_success("Login successful. Access token saved.")
