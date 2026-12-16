"""
Unit tests for tdi_ai_testing.auth.

Coverage
--------
1. is_v4_endpoint  — URL detection logic
2. get_auth_headers — v3/v4 branching and missing-env-var guard
3. get_bearer_token — token exchange, caching, and cache refresh (expired token)
"""

import time
from unittest.mock import MagicMock, patch

import pytest

import tdi_ai_testing.auth.auth0_client as auth_module
from tdi_ai_testing.auth import get_auth_headers, get_bearer_token, is_v4_endpoint


# ─── Helpers ──────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def reset_module_caches(monkeypatch):
    """Isolate Auth0 configuration, reset caches, and reject unexpected AWS access."""
    for name in (
        "AUTH0_SECRET_NAME", "AUTH0_TOKEN_URL", "AUTH0_DOMAIN",
        "AUTH0_CLIENT_ID", "AUTH0_CLIENT_SECRET", "AUTH0_AUDIENCE",
        "AUTH0_AWS_PROFILE", "AwsSSOProfileName", "AWS_PROFILE",
        "AWS_DEFAULT_PROFILE", "Region", "AWS_REGION", "AWS_DEFAULT_REGION",
    ):
        monkeypatch.delenv(name, raising=False)

    auth_module._token_cache = {"token": None, "expires_at": 0.0}
    auth_module._credentials_cache = {}
    with patch(
        "tdi_ai_testing.aws.secret_manager_helper.SecretManagerHelper",
        side_effect=AssertionError("Unexpected Auth0 secret lookup"),
    ) as blocked_helper, patch(
        "tdi_ai_testing.aws.secret_manager_helper.boto3.Session",
        side_effect=AssertionError("Unexpected AWS session"),
    ) as blocked_session, patch(
        "tdi_ai_testing.aws.secret_manager_helper.boto3.client",
        side_effect=AssertionError("Unexpected AWS client"),
    ) as blocked_client:
        yield
        auth_module._token_cache = {"token": None, "expires_at": 0.0}
        auth_module._credentials_cache = {}
        # Also fail if application code catches the boundary's exception.
        blocked_helper.assert_not_called()
        blocked_session.assert_not_called()
        blocked_client.assert_not_called()


# ─── 1. is_v4_endpoint ────────────────────────────────────────────────────────

class TestIsV4Endpoint:
    def test_v4_url_returns_true(self):
        assert is_v4_endpoint("https://deploy-v4-prod.example.com/api") is True

    def test_v3_url_returns_false(self):
        assert is_v4_endpoint("https://deploy-v3-prod.example.com/api") is False

    def test_no_version_segment_returns_false(self):
        assert is_v4_endpoint("https://api.example.com/graphql") is False

    def test_empty_string_returns_false(self):
        assert is_v4_endpoint("") is False

    def test_v4_in_query_param_returns_true(self):
        # Detection is substring-based; query params also match intentionally
        assert is_v4_endpoint("https://example.com/?version=-v4-") is True

    def test_v4_uppercase_does_not_match(self):
        # Detection is case-sensitive
        assert is_v4_endpoint("https://deploy-V4-prod.example.com/api") is False


# ─── 2. get_auth_headers ──────────────────────────────────────────────────────

class TestGetAuthHeaders:
    def test_returns_empty_when_no_auth0_config_present(self, monkeypatch):
        monkeypatch.delenv("AUTH0_SECRET_NAME", raising=False)
        monkeypatch.delenv("AUTH0_TOKEN_URL", raising=False)
        monkeypatch.delenv("AUTH0_DOMAIN", raising=False)
        assert get_auth_headers(endpoint="https://deploy-v4-x.example.com") == {}

    def test_returns_bearer_header_for_v4_endpoint_via_auth0_domain_env(self, monkeypatch):
        """Legacy env-only path: AUTH0_DOMAIN alone (no SECRET_NAME, no TOKEN_URL) triggers auth."""
        monkeypatch.setenv("AUTH0_DOMAIN", "https://auth.example.com")
        monkeypatch.setenv("AUTH0_CLIENT_ID", "cid")
        monkeypatch.setenv("AUTH0_CLIENT_SECRET", "csecret")
        monkeypatch.delenv("AUTH0_SECRET_NAME", raising=False)
        monkeypatch.delenv("AUTH0_TOKEN_URL", raising=False)

        mock_resp = MagicMock()
        mock_resp.json.return_value = {"access_token": "tok-domain", "expires_in": 3600}
        mock_resp.raise_for_status = MagicMock()

        with patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=mock_resp) as mock_post:
            headers = get_auth_headers(endpoint="https://deploy-v4-x.example.com")

        assert headers == {"Authorization": "Bearer tok-domain"}
        args, _ = mock_post.call_args
        assert args[0] == "https://auth.example.com/oauth/token"

    def test_returns_empty_for_v3_endpoint_even_with_token_url(self, monkeypatch):
        monkeypatch.setenv("AUTH0_TOKEN_URL", "https://auth.example.com/oauth/token")
        assert get_auth_headers(endpoint="https://deploy-v3-x.example.com") == {}

    def test_returns_empty_for_v3_endpoint_even_with_secret_name(self, monkeypatch):
        monkeypatch.setenv("AUTH0_SECRET_NAME", "my-auth0-secret")
        assert get_auth_headers(endpoint="https://deploy-v3-x.example.com") == {}

    def test_returns_empty_for_unrecognised_endpoint(self, monkeypatch):
        monkeypatch.setenv("AUTH0_TOKEN_URL", "https://auth.example.com/oauth/token")
        assert get_auth_headers(endpoint="https://plain.example.com/api") == {}

    def test_returns_bearer_header_for_v4_endpoint_via_env_vars(self, monkeypatch):
        """Legacy path: credentials supplied via individual env vars."""
        monkeypatch.setenv("AUTH0_TOKEN_URL", "https://auth.example.com/oauth/token")
        monkeypatch.setenv("AUTH0_CLIENT_ID", "cid")
        monkeypatch.setenv("AUTH0_CLIENT_SECRET", "csecret")

        mock_resp = MagicMock()
        mock_resp.json.return_value = {"access_token": "tok123", "expires_in": 3600}
        mock_resp.raise_for_status = MagicMock()

        with patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=mock_resp):
            headers = get_auth_headers(endpoint="https://deploy-v4-x.example.com")

        assert headers == {"Authorization": "Bearer tok123"}

    def test_returns_bearer_header_for_v4_endpoint_via_secret_name(self, monkeypatch):
        """Preferred path: all credentials fetched from Secrets Manager."""
        monkeypatch.setenv("AUTH0_SECRET_NAME", "my-auth0-secret")
        monkeypatch.delenv("AUTH0_TOKEN_URL", raising=False)

        secret_data = {
            "AUTH0_CLIENT_ID": "cid-from-secret",
            "AUTH0_CLIENT_SECRET": "csec-from-secret",
            "AUTH0_DOMAIN": "https://example.us.auth0.com",
            "AUTH0_AUDIENCE": "https://api.example.com",
        }
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"access_token": "tok-secret", "expires_in": 3600}
        mock_resp.raise_for_status = MagicMock()

        with patch("tdi_ai_testing.aws.secret_manager_helper.SecretManagerHelper") as mock_sm_cls, \
             patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=mock_resp):
            mock_sm = MagicMock()
            mock_sm_cls.return_value = mock_sm
            mock_sm.fetch_secrets.return_value = secret_data

            headers = get_auth_headers(endpoint="https://deploy-v4-x.example.com")

        assert headers == {"Authorization": "Bearer tok-secret"}
        mock_sm_cls.assert_called_once_with(overrides={})
        mock_sm.fetch_secrets.assert_called_once_with(["my-auth0-secret"])

    def test_returns_bearer_header_when_no_endpoint_given(self, monkeypatch):
        """Backward-compat: endpoint=None uses AUTH0_TOKEN_URL presence as trigger."""
        monkeypatch.setenv("AUTH0_TOKEN_URL", "https://auth.example.com/oauth/token")
        monkeypatch.setenv("AUTH0_CLIENT_ID", "cid")
        monkeypatch.setenv("AUTH0_CLIENT_SECRET", "csecret")

        mock_resp = MagicMock()
        mock_resp.json.return_value = {"access_token": "tok_bc", "expires_in": 3600}
        mock_resp.raise_for_status = MagicMock()

        with patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=mock_resp):
            headers = get_auth_headers()

        assert headers == {"Authorization": "Bearer tok_bc"}


# ─── 3. get_bearer_token — exchange, caching, refresh ─────────────────────────

class TestGetBearerToken:
    def _mock_post(self, token="access_token_xyz", expires_in=3600):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"access_token": token, "expires_in": expires_in}
        mock_resp.raise_for_status = MagicMock()
        return mock_resp

    def test_exchanges_credentials_and_returns_token(self, monkeypatch):
        monkeypatch.setenv("AUTH0_TOKEN_URL", "https://auth.example.com/oauth/token")
        monkeypatch.setenv("AUTH0_CLIENT_ID", "my-client-id")
        monkeypatch.setenv("AUTH0_CLIENT_SECRET", "my-client-secret")
        monkeypatch.delenv("AUTH0_AUDIENCE", raising=False)

        with patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=self._mock_post()) as mock_post:
            token = get_bearer_token()

        assert token == "access_token_xyz"
        mock_post.assert_called_once()

    def test_includes_audience_when_set(self, monkeypatch):
        monkeypatch.setenv("AUTH0_TOKEN_URL", "https://auth.example.com/oauth/token")
        monkeypatch.setenv("AUTH0_CLIENT_ID", "cid")
        monkeypatch.setenv("AUTH0_CLIENT_SECRET", "csec")
        monkeypatch.setenv("AUTH0_AUDIENCE", "https://api.example.com")

        with patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=self._mock_post()) as mock_post:
            get_bearer_token()

        _, kwargs = mock_post.call_args
        assert kwargs["json"]["audience"] == "https://api.example.com"

    def test_cached_token_avoids_second_http_call(self, monkeypatch):
        monkeypatch.setenv("AUTH0_TOKEN_URL", "https://auth.example.com/oauth/token")
        monkeypatch.setenv("AUTH0_CLIENT_ID", "cid")
        monkeypatch.setenv("AUTH0_CLIENT_SECRET", "csec")

        with patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=self._mock_post("tok1")) as mock_post:
            first = get_bearer_token()
            second = get_bearer_token()

        assert first == second == "tok1"
        assert mock_post.call_count == 1  # only one HTTP call

    def test_expired_cache_triggers_refresh(self, monkeypatch):
        monkeypatch.setenv("AUTH0_TOKEN_URL", "https://auth.example.com/oauth/token")
        monkeypatch.setenv("AUTH0_CLIENT_ID", "cid")
        monkeypatch.setenv("AUTH0_CLIENT_SECRET", "csec")

        # Pre-populate cache with an already-expired token
        auth_module._token_cache = {"token": "old_token", "expires_at": time.time() - 1}

        with patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=self._mock_post("new_token")) as mock_post:
            token = get_bearer_token()

        assert token == "new_token"
        mock_post.assert_called_once()

    def test_token_url_derived_from_bare_domain_in_secret(self, monkeypatch):
        """Bare hostname AUTH0_DOMAIN → https://<domain>/oauth/token."""
        monkeypatch.setenv("AUTH0_SECRET_NAME", "my-auth0-secret")
        monkeypatch.delenv("AUTH0_TOKEN_URL", raising=False)
        monkeypatch.delenv("AUTH0_DOMAIN", raising=False)

        secret_data = {
            "AUTH0_CLIENT_ID": "cid",
            "AUTH0_CLIENT_SECRET": "csec",
            "AUTH0_DOMAIN": "example.us.auth0.com",
            "AUTH0_AUDIENCE": "https://api.example.com",
        }
        with patch("tdi_ai_testing.aws.secret_manager_helper.SecretManagerHelper") as mock_sm_cls, \
             patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=self._mock_post()) as mock_post:
            mock_sm = MagicMock()
            mock_sm_cls.return_value = mock_sm
            mock_sm.fetch_secrets.return_value = secret_data

            get_bearer_token()

        mock_sm_cls.assert_called_once_with(overrides={})
        mock_sm.fetch_secrets.assert_called_once_with(["my-auth0-secret"])
        args, _ = mock_post.call_args
        assert args[0] == "https://example.us.auth0.com/oauth/token"

    def test_token_url_derived_from_domain_with_scheme_in_secret(self, monkeypatch):
        """domain stored with https:// prefix (e.g. from Auth0 dashboard) is handled correctly."""
        monkeypatch.setenv("AUTH0_SECRET_NAME", "my-auth0-secret")
        monkeypatch.delenv("AUTH0_TOKEN_URL", raising=False)
        monkeypatch.delenv("AUTH0_DOMAIN", raising=False)

        secret_data = {
            "AUTH0_CLIENT_ID": "cid",
            "AUTH0_CLIENT_SECRET": "csec",
            "AUTH0_DOMAIN": "https://example.us.auth0.com",  # already has scheme
            "AUTH0_AUDIENCE": "https://api.example.com",
        }
        with patch("tdi_ai_testing.aws.secret_manager_helper.SecretManagerHelper") as mock_sm_cls, \
             patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=self._mock_post()) as mock_post:
            mock_sm = MagicMock()
            mock_sm_cls.return_value = mock_sm
            mock_sm.fetch_secrets.return_value = secret_data

            get_bearer_token()

        mock_sm_cls.assert_called_once_with(overrides={})
        mock_sm.fetch_secrets.assert_called_once_with(["my-auth0-secret"])
        args, _ = mock_post.call_args
        assert args[0] == "https://example.us.auth0.com/oauth/token"

    def test_audience_fetched_from_secret(self, monkeypatch):
        """audience key in secret is used when AUTH0_AUDIENCE env var is absent."""
        monkeypatch.setenv("AUTH0_SECRET_NAME", "my-auth0-secret")
        monkeypatch.delenv("AUTH0_TOKEN_URL", raising=False)
        monkeypatch.delenv("AUTH0_AUDIENCE", raising=False)

        secret_data = {
            "AUTH0_CLIENT_ID": "cid",
            "AUTH0_CLIENT_SECRET": "csec",
            "AUTH0_DOMAIN": "example.us.auth0.com",
            "AUTH0_AUDIENCE": "https://api.from-secret.com",
        }
        with patch("tdi_ai_testing.aws.secret_manager_helper.SecretManagerHelper") as mock_sm_cls, \
             patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=self._mock_post()) as mock_post:
            mock_sm = MagicMock()
            mock_sm_cls.return_value = mock_sm
            mock_sm.fetch_secrets.return_value = secret_data

            get_bearer_token()

        mock_sm_cls.assert_called_once_with(overrides={})
        mock_sm.fetch_secrets.assert_called_once_with(["my-auth0-secret"])
        _, kwargs = mock_post.call_args
        assert kwargs["json"]["audience"] == "https://api.from-secret.com"

    def test_secret_audience_takes_precedence_over_env(self, monkeypatch):
        monkeypatch.setenv("AUTH0_SECRET_NAME", "my-auth0-secret")
        monkeypatch.setenv("AUTH0_AUDIENCE", "https://api.from-env.example.com")
        secret_data = {
            "AUTH0_CLIENT_ID": "cid",
            "AUTH0_CLIENT_SECRET": "csec",
            "AUTH0_DOMAIN": "example.us.auth0.com",
            "AUTH0_AUDIENCE": "https://api.from-secret.example.com",
        }

        with patch("tdi_ai_testing.aws.secret_manager_helper.SecretManagerHelper") as mock_sm_cls, \
             patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=self._mock_post()) as mock_post:
            mock_sm = MagicMock()
            mock_sm_cls.return_value = mock_sm
            mock_sm.fetch_secrets.return_value = secret_data

            get_bearer_token()

        mock_sm_cls.assert_called_once_with(overrides={})
        mock_sm.fetch_secrets.assert_called_once_with(["my-auth0-secret"])
        _, kwargs = mock_post.call_args
        assert kwargs["json"]["audience"] == "https://api.from-secret.example.com"

    def test_empty_secret_audience_falls_back_to_env(self, monkeypatch):
        monkeypatch.setenv("AUTH0_SECRET_NAME", "my-auth0-secret")
        monkeypatch.setenv("AUTH0_AUDIENCE", "https://api.from-env.example.com")
        secret_data = {
            "AUTH0_CLIENT_ID": "cid",
            "AUTH0_CLIENT_SECRET": "csec",
            "AUTH0_DOMAIN": "example.us.auth0.com",
            "AUTH0_AUDIENCE": "",
        }

        with patch("tdi_ai_testing.aws.secret_manager_helper.SecretManagerHelper") as mock_sm_cls, \
             patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=self._mock_post()) as mock_post:
            mock_sm = MagicMock()
            mock_sm_cls.return_value = mock_sm
            mock_sm.fetch_secrets.return_value = secret_data

            get_bearer_token()

        mock_sm_cls.assert_called_once_with(overrides={})
        mock_sm.fetch_secrets.assert_called_once_with(["my-auth0-secret"])
        _, kwargs = mock_post.call_args
        assert kwargs["json"]["audience"] == "https://api.from-env.example.com"

    def test_raises_when_token_url_missing(self, monkeypatch):
        monkeypatch.delenv("AUTH0_TOKEN_URL", raising=False)
        monkeypatch.delenv("AUTH0_DOMAIN", raising=False)
        monkeypatch.delenv("AUTH0_SECRET_NAME", raising=False)
        with pytest.raises(ValueError, match="Auth0 token URL not found"):
            get_bearer_token()

    def test_raises_when_credentials_missing(self, monkeypatch):
        monkeypatch.setenv("AUTH0_TOKEN_URL", "https://auth.example.com/oauth/token")
        monkeypatch.delenv("AUTH0_CLIENT_ID", raising=False)
        monkeypatch.delenv("AUTH0_CLIENT_SECRET", raising=False)
        monkeypatch.delenv("AUTH0_SECRET_NAME", raising=False)

        with pytest.raises(ValueError, match="Auth0 credentials not found"):
            get_bearer_token()

    def test_raises_on_http_error(self, monkeypatch):
        import requests

        monkeypatch.setenv("AUTH0_TOKEN_URL", "https://auth.example.com/oauth/token")
        monkeypatch.setenv("AUTH0_CLIENT_ID", "cid")
        monkeypatch.setenv("AUTH0_CLIENT_SECRET", "csec")

        mock_resp = MagicMock()
        mock_resp.raise_for_status.side_effect = requests.HTTPError("401 Unauthorized")

        with patch("tdi_ai_testing.auth.auth0_client._requests.post", return_value=mock_resp):
            with pytest.raises(requests.HTTPError):
                get_bearer_token()
