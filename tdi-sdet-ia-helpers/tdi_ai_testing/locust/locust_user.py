"""
AuthenticatedUser — abstract Locust HttpUser with pluggable authentication.

on_start applies the auth_method named in the load profile before any tasks
run, then — if auth_check_endpoint is set — makes one lightweight request to
confirm the session actually works. An unauthorized/unauthenticated response
there forces a fresh cookie before the user's task loop begins.

The check goes through self.client (not a bare requests call) so it keeps
Locust's built-in handling of connection/SSL errors — self.client.request()
catches those internally and records a failed request rather than raising,
which is what stops one bad connection from killing the whole user. It's
still excluded from the reporting "totals" (see AUTH_CHECK_STAT_NAME in
locustfile.py), just not by skipping Locust's HTTP client entirely.

To add a new auth method, define a @staticmethod that accepts a
requests.Session and a force_refresh flag, and register it in _AUTH_STRATEGIES.
"""
import logging

import requests

from locust import HttpUser
from typing import Callable

import tdi_ai_testing.locust.auth as _auth
from tdi_ai_testing.locust.auth import _ensure_secrets_loaded, _get_cached_cookie

logger = logging.getLogger(__name__)


# Stat-name suffix marking a request as the startup auth check rather than a load-test
# query — read back by locustfile.py (_auth_check_deltas, _track_status_codes) to
# exclude it from reporting totals and the status-code breakdown.
AUTH_CHECK_NAME_SUFFIX = " [auth-check]"


class AuthenticatedUser(HttpUser):
    abstract = True

    auth_method: str = "cookie"
    auth_check_endpoint: str = ""

    def on_start(self) -> None:
        # Custom override cookie from the web UI: no login, no auth check — every request
        # from this session carries the pasted cookie as its Cookie header.
        if _auth.static_cookie_active():
            self.client.cookies.clear()
            self.client.headers["Cookie"] = _auth.static_cookie_header()
            return

        if self.auth_method == "none":
            return

        strategy = self._AUTH_STRATEGIES.get(self.auth_method)
        if strategy is None:
            raise ValueError(
                f"Unknown auth_method {self.auth_method!r}. "
                f"Registered strategies: {list(self._AUTH_STRATEGIES)}"
            )
        strategy(self.client, False)
        self._verify_auth(strategy)

    def _verify_auth(self, strategy: "Callable[[requests.Session, bool], None]") -> None:
        if not self.auth_check_endpoint:
            return

        with self.client.get(
            self.auth_check_endpoint,
            name=f"{self.auth_check_endpoint}{AUTH_CHECK_NAME_SUFFIX}",
            catch_response=True,
        ) as response:
            if response.status_code in (401, 403):
                response.failure(f"HTTP {response.status_code}")
                logger.warning(
                    "Auth check got HTTP %d on %s — forcing a cookie refresh",
                    response.status_code, self.auth_check_endpoint,
                )
                strategy(self.client, True)
            else:
                response.success()

    @staticmethod
    def _apply_cookie_auth(client: requests.Session, force_refresh: bool = False) -> None:
        _ensure_secrets_loaded()
        cookie_value = _get_cached_cookie(force=force_refresh)

        cookie_name = _auth.auth_config.get("cookie_name", "")
        if not cookie_name:
            raise ValueError("auth.cookie_name must be set for cookie authentication")

        client.cookies.set(cookie_name, cookie_value)

    _AUTH_STRATEGIES: dict[str, Callable[[requests.Session, bool], None]] = {
        "cookie": _apply_cookie_auth,
    }
