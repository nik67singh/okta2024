import pytest
from unittest.mock import patch
from app.auth.context import RequestAuth, request_auth
from app.auth.manager import AuthManager


def test_get_headers_uses_app_token_from_context():
    manager = AuthManager()

    token_reset = request_auth.set(RequestAuth(app_token="sn_access_token_xyz", okta_token="okta_jwt"))
    try:
        headers = manager.get_headers()
    finally:
        request_auth.reset(token_reset)

    assert headers["Authorization"] == "Bearer sn_access_token_xyz"
    assert headers["Content-Type"] == "application/json"
    assert headers["Accept"] == "application/json"


def test_get_headers_raises_without_context():
    manager = AuthManager()

    token_reset = request_auth.set(None)
    try:
        with pytest.raises(ValueError, match="app_token"):
            manager.get_headers()
    finally:
        request_auth.reset(token_reset)


def test_get_headers_raises_with_empty_app_token():
    manager = AuthManager()

    token_reset = request_auth.set(RequestAuth(app_token="", okta_token="okta_jwt"))
    try:
        with pytest.raises(ValueError, match="app_token"):
            manager.get_headers()
    finally:
        request_auth.reset(token_reset)


def test_get_headers_makes_no_external_calls():
    """AuthManager must never make outbound HTTP calls; the token is provided by the caller."""
    manager = AuthManager()

    token_reset = request_auth.set(RequestAuth(app_token="sn_token", okta_token="okta_jwt"))
    try:
        with patch("requests.post") as mock_post, patch("requests.get") as mock_get:
            manager.get_headers()
    finally:
        request_auth.reset(token_reset)

    mock_post.assert_not_called()
    mock_get.assert_not_called()
