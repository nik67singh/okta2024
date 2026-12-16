"""
Unit tests for tdi_ai_testing.locust.locust_user.AuthenticatedUser.

Coverage
--------
on_start / _verify_auth:
  - auth_method == "none" skips auth entirely, including the check
  - auth_check_endpoint unset skips the check but still applies auth
  - a healthy check response leaves the cookie alone
  - a 401/403 check response forces a fresh cookie via strategy(client, True)

The check goes through self.client (not a bare requests call) so Locust's
own connection/SSL error handling still applies — see locust_user.py's
docstring. Exclusion from the reporting "totals" is handled on the stats
side (locustfile.py), not by skipping Locust's HTTP client.

AuthenticatedUser is instantiated with object.__new__ to avoid Locust's real
User.__init__ (which requires a live Environment) — these tests only touch
on_start/_verify_auth, which depend on self.client, self.auth_method, and
self.auth_check_endpoint, all set directly on the bare instance.
"""

import sys
import types
from unittest.mock import MagicMock

import pytest

if "locust" not in sys.modules:
    _locust_stub = types.ModuleType("locust")
    _locust_stub.HttpUser = type("HttpUser", (), {})
    sys.modules["locust"] = _locust_stub

from tdi_ai_testing.locust.locust_user import AuthenticatedUser


def _make_user(auth_method="cookie", auth_check_endpoint=""):
    user = object.__new__(AuthenticatedUser)
    user.auth_method = auth_method
    user.auth_check_endpoint = auth_check_endpoint
    user.client = MagicMock()
    return user


def _mock_check_response(status_code):
    response = MagicMock()
    response.status_code = status_code
    response.__enter__ = MagicMock(return_value=response)
    response.__exit__ = MagicMock(return_value=False)
    return response


class TestOnStartAuthMethodNone:
    def test_skips_strategy_and_check(self):
        user = _make_user(auth_method="none", auth_check_endpoint="/health")
        user.on_start()
        user.client.get.assert_not_called()


class TestOnStartUnknownAuthMethod:
    def test_raises_value_error(self):
        user = _make_user(auth_method="bogus")
        with pytest.raises(ValueError, match="Unknown auth_method"):
            user.on_start()


class TestVerifyAuthEndpointUnset:
    def test_no_check_request_is_made(self, monkeypatch):
        user = _make_user(auth_method="cookie", auth_check_endpoint="")
        strategy = MagicMock()
        monkeypatch.setitem(AuthenticatedUser._AUTH_STRATEGIES, "cookie", strategy)

        user.on_start()

        strategy.assert_called_once_with(user.client, False)
        user.client.get.assert_not_called()


class TestVerifyAuthHealthyResponse:
    def test_success_leaves_cookie_alone(self, monkeypatch):
        user = _make_user(auth_method="cookie", auth_check_endpoint="/thread")
        strategy = MagicMock()
        monkeypatch.setitem(AuthenticatedUser._AUTH_STRATEGIES, "cookie", strategy)
        response = _mock_check_response(200)
        user.client.get.return_value = response

        user.on_start()

        strategy.assert_called_once_with(user.client, False)
        response.success.assert_called_once()
        response.failure.assert_not_called()


class TestVerifyAuthUnauthorizedResponse:
    @pytest.mark.parametrize("status_code", [401, 403])
    def test_forces_cookie_refresh(self, monkeypatch, status_code):
        user = _make_user(auth_method="cookie", auth_check_endpoint="/thread")
        strategy = MagicMock()
        monkeypatch.setitem(AuthenticatedUser._AUTH_STRATEGIES, "cookie", strategy)
        response = _mock_check_response(status_code)
        user.client.get.return_value = response

        user.on_start()

        assert strategy.call_args_list == [
            ((user.client, False),),
            ((user.client, True),),
        ]
        response.failure.assert_called_once()
        response.success.assert_not_called()
