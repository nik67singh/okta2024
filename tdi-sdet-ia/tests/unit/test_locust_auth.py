"""
Unit tests for tdi_ai_testing.locust.auth.

Coverage
--------
1. _get_cached_cookie — in-memory cache, file cache (valid/expired/corrupt),
   and fall-through to Secrets Manager without worker login
2. authenticate_cookie — the 4-step headless OIDC login, happy path and error paths

Hostnames use the .invalid TLD (RFC 2606) — guaranteed never to resolve — since
these tests never make real network calls (requests.Session is fully mocked).
"""

import json
import os
import time
from unittest.mock import MagicMock, patch

import pytest

import tdi_ai_testing.locust.auth as auth


@pytest.fixture(autouse=True)
def reset_auth_state(monkeypatch, tmp_path):
    """Isolate every test from real caches, files, AWS, and ambient env vars."""
    auth._auth_cache = {}
    monkeypatch.setattr(auth, "_AUTH_CACHE_FILE", str(tmp_path / "auth_cache.json"))
    monkeypatch.setattr(auth, "_ensure_secrets_loaded", lambda: None)
    monkeypatch.setattr(auth, "auth_config", {
        "auth_base_url": "https://auth.invalid",
        "login_url": "https://app.invalid/login",
        "cookie_name": "session",
        "secret_name": "unit-test-cookie",
    })
    monkeypatch.delenv("SESSION_COOKIE", raising=False)
    monkeypatch.delenv("AWS_EXECUTION_ENV", raising=False)
    yield
    auth._auth_cache = {}


# ─── 1. _get_cached_cookie ──────────────────────────────────────────────────────

@pytest.fixture
def no_worker_login(monkeypatch):
    login_mocks = []
    for name in ("authenticate_cookie", "authenticate_cookie_authjs", "login"):
        mock_login = MagicMock(side_effect=AssertionError("Workers must not perform login"))
        monkeypatch.setattr(auth, name, mock_login)
        login_mocks.append(mock_login)
    monkeypatch.setattr(auth, "SecretManagerHelper", MagicMock(
        side_effect=AssertionError("Unexpected Secrets Manager access")
    ))
    yield
    for mock_login in login_mocks:
        mock_login.assert_not_called()


@pytest.mark.usefixtures("no_worker_login")
class TestGetCachedCookieIgnoresPrebaked:
    def test_session_cookie_ignored_even_in_ecs(self, monkeypatch):
        monkeypatch.setenv("SESSION_COOKIE", "prebaked-cookie")
        monkeypatch.setenv("AWS_EXECUTION_ENV", "AWS_ECS_FARGATE")
        with patch.object(auth, "_fetch_session_cookie_from_secret", return_value="fresh-cookie") as mock_fetch:
            result = auth._get_cached_cookie()
        assert result == "fresh-cookie"
        mock_fetch.assert_called_once_with()


@pytest.mark.usefixtures("no_worker_login")
class TestGetCachedCookieInMemory:
    def test_valid_in_memory_cache_is_used(self):
        auth._auth_cache = {"value": "cached-val", "expires_at": time.time() + 100}
        with patch.object(auth, "_fetch_session_cookie_from_secret") as mock_fetch:
            result = auth._get_cached_cookie()
        assert result == "cached-val"
        mock_fetch.assert_not_called()

    def test_expired_in_memory_cache_triggers_secret_fetch(self):
        auth._auth_cache = {"value": "old-val", "expires_at": time.time() - 10}
        with patch.object(auth, "_fetch_session_cookie_from_secret", return_value="new-val") as mock_fetch:
            result = auth._get_cached_cookie()
        assert result == "new-val"
        mock_fetch.assert_called_once_with()
        assert auth._auth_cache["value"] == "new-val"


@pytest.mark.usefixtures("no_worker_login")
class TestGetCachedCookieForce:
    def test_force_ignores_valid_in_memory_cache(self):
        auth._auth_cache = {"value": "cached-val", "expires_at": time.time() + 100}
        with patch.object(auth, "_fetch_session_cookie_from_secret", return_value="forced-val") as mock_fetch:
            result = auth._get_cached_cookie(force=True)
        assert result == "forced-val"
        mock_fetch.assert_called_once_with()
        assert auth._auth_cache["value"] == "forced-val"

    def test_force_ignores_valid_file_cache(self):
        with open(auth._AUTH_CACHE_FILE, "w") as f:
            json.dump({"value": "file-val", "expires_at": time.time() + 100}, f)

        with patch.object(auth, "_fetch_session_cookie_from_secret", return_value="forced-val") as mock_fetch:
            result = auth._get_cached_cookie(force=True)

        assert result == "forced-val"
        mock_fetch.assert_called_once_with()
        with open(auth._AUTH_CACHE_FILE) as f:
            assert json.load(f)["value"] == "forced-val"


@pytest.mark.usefixtures("no_worker_login")
class TestGetCachedCookieFileCache:
    def test_valid_file_cache_is_used_and_populates_memory(self):
        with open(auth._AUTH_CACHE_FILE, "w") as f:
            json.dump({"value": "file-val", "expires_at": time.time() + 100}, f)

        with patch.object(auth, "_fetch_session_cookie_from_secret") as mock_fetch:
            result = auth._get_cached_cookie()

        assert result == "file-val"
        mock_fetch.assert_not_called()
        assert auth._auth_cache["value"] == "file-val"

    def test_expired_file_cache_is_ignored_and_rewritten(self):
        with open(auth._AUTH_CACHE_FILE, "w") as f:
            json.dump({"value": "stale-val", "expires_at": time.time() - 10}, f)

        with patch.object(auth, "_fetch_session_cookie_from_secret", return_value="brand-new") as mock_fetch:
            result = auth._get_cached_cookie()

        assert result == "brand-new"
        mock_fetch.assert_called_once_with()
        with open(auth._AUTH_CACHE_FILE) as f:
            assert json.load(f)["value"] == "brand-new"

    def test_corrupt_file_cache_is_swallowed(self):
        with open(auth._AUTH_CACHE_FILE, "w") as f:
            f.write("not valid json{{{")

        with patch.object(auth, "_fetch_session_cookie_from_secret", return_value="val") as mock_fetch:
            result = auth._get_cached_cookie()

        assert result == "val"
        mock_fetch.assert_called_once_with()

    def test_missing_file_cache_is_swallowed(self):
        # reset_auth_state points _AUTH_CACHE_FILE at a tmp_path file that's never created.
        with patch.object(auth, "_fetch_session_cookie_from_secret", return_value="val") as mock_fetch:
            result = auth._get_cached_cookie()
        assert result == "val"
        mock_fetch.assert_called_once_with()


@pytest.mark.usefixtures("no_worker_login")
class TestGetCachedCookieSecretFailure:
    @pytest.mark.parametrize("secret_data", [{}, {"SESSION_COOKIE": ""}])
    def test_missing_cookie_in_secret_raises_runtime_error(self, secret_data):
        with patch.object(auth, "SecretManagerHelper") as mock_helper:
            mock_helper.return_value.fetch_secrets.return_value = secret_data
            with pytest.raises(RuntimeError, match="SESSION_COOKIE not found"):
                auth._get_cached_cookie()
        mock_helper.return_value.fetch_secrets.assert_called_once_with(["unit-test-cookie"])
        assert auth._auth_cache == {}
        assert not os.path.exists(auth._AUTH_CACHE_FILE)


class TestInvalidateCache:
    def test_clears_memory_cache(self):
        auth._auth_cache = {"value": "stale-val", "expires_at": time.time() + 100}
        auth._invalidate_cache()
        assert auth._auth_cache == {}

    def test_removes_cache_file(self):
        with open(auth._AUTH_CACHE_FILE, "w") as f:
            json.dump({"value": "stale-val", "expires_at": time.time() + 100}, f)
        auth._invalidate_cache()
        assert not os.path.exists(auth._AUTH_CACHE_FILE)

    def test_missing_cache_file_is_swallowed(self):
        auth._invalidate_cache()  # _AUTH_CACHE_FILE was never created — should not raise


# ─── 2. authenticate_cookie ─────────────────────────────────────────────────────

class TestAuthenticateCookieHappyPath:
    def test_returns_final_session_cookie(self, monkeypatch):
        monkeypatch.setenv("TEST_USER_EMAIL", "user@test.invalid")
        monkeypatch.setenv("TEST_USER_PASSWORD", "hunter2")

        mock_session = MagicMock()
        authn_resp = MagicMock()
        authn_resp.json.return_value = {"status": "SUCCESS", "sessionToken": "tok123"}
        login_resp = MagicMock(status_code=302, headers={"Location": "https://okta.invalid/authorize?client_id=abc&redirect_uri=xyz"})
        callback_resp = MagicMock(status_code=200, url="https://app.invalid/callback", history=[])
        mock_session.post.return_value = authn_resp
        mock_session.get.side_effect = [login_resp, callback_resp]
        mock_session.cookies.get.return_value = "the-cookie-value"

        with patch.object(auth.requests, "Session", return_value=mock_session):
            result = auth.authenticate_cookie()

        assert result == "the-cookie-value"
        second_call_url = mock_session.get.call_args_list[1].args[0]
        assert "sessionToken=tok123" in second_call_url
        mock_session.cookies.get.assert_called_once_with("session")


class TestAuthenticateCookieOverrides:
    def test_explicit_params_override_auth_config(self, monkeypatch):
        monkeypatch.setenv("TEST_USER_EMAIL", "user@test.invalid")
        monkeypatch.setenv("TEST_USER_PASSWORD", "hunter2")

        mock_session = MagicMock()
        authn_resp = MagicMock()
        authn_resp.json.return_value = {"status": "SUCCESS", "sessionToken": "tok123"}
        login_resp = MagicMock(status_code=302, headers={"Location": "https://okta.invalid/authorize?client_id=abc&redirect_uri=xyz"})
        callback_resp = MagicMock(status_code=200, url="https://env.invalid/callback", history=[])
        mock_session.post.return_value = authn_resp
        mock_session.get.side_effect = [login_resp, callback_resp]
        mock_session.cookies.get.return_value = "env-cookie-value"

        with patch.object(auth.requests, "Session", return_value=mock_session):
            result = auth.authenticate_cookie(
                auth_base_url="https://env-auth.invalid",
                login_url="https://env.invalid/login",
                cookie_name="env_session",
            )

        assert result == "env-cookie-value"
        assert mock_session.post.call_args.args[0] == "https://env-auth.invalid/api/v1/authn"
        mock_session.get.assert_any_call("https://env.invalid/login", allow_redirects=False)
        mock_session.cookies.get.assert_called_once_with("env_session")

    def test_omitted_params_fall_back_to_auth_config(self, monkeypatch):
        monkeypatch.setenv("TEST_USER_EMAIL", "user@test.invalid")
        monkeypatch.setenv("TEST_USER_PASSWORD", "hunter2")

        mock_session = MagicMock()
        authn_resp = MagicMock()
        authn_resp.json.return_value = {"status": "SUCCESS", "sessionToken": "tok123"}
        login_resp = MagicMock(status_code=302, headers={"Location": "https://okta.invalid/authorize?client_id=abc&redirect_uri=xyz"})
        callback_resp = MagicMock(status_code=200, url="https://app.invalid/callback", history=[])
        mock_session.post.return_value = authn_resp
        mock_session.get.side_effect = [login_resp, callback_resp]
        mock_session.cookies.get.return_value = "base-cookie-value"

        with patch.object(auth.requests, "Session", return_value=mock_session):
            result = auth.authenticate_cookie()

        assert result == "base-cookie-value"
        assert mock_session.post.call_args.args[0] == "https://auth.invalid/api/v1/authn"
        mock_session.get.assert_any_call("https://app.invalid/login", allow_redirects=False)
        mock_session.cookies.get.assert_called_once_with("session")

    def test_missing_override_and_no_auth_config_raises_runtime_error(self, monkeypatch):
        monkeypatch.setenv("TEST_USER_EMAIL", "user@test.invalid")
        monkeypatch.setenv("TEST_USER_PASSWORD", "hunter2")
        monkeypatch.setattr(auth, "auth_config", {})
        with pytest.raises(RuntimeError, match="misconfigured"):
            auth.authenticate_cookie(auth_base_url="https://env-auth.invalid")


class TestAuthenticateCookieErrors:
    def test_missing_credentials_raises_runtime_error(self, monkeypatch):
        monkeypatch.delenv("TEST_USER_EMAIL", raising=False)
        monkeypatch.delenv("TEST_USER_PASSWORD", raising=False)
        with pytest.raises(RuntimeError, match="Missing credential"):
            auth.authenticate_cookie()

    def test_missing_auth_config_raises_runtime_error(self, monkeypatch):
        monkeypatch.setenv("TEST_USER_EMAIL", "user@test.invalid")
        monkeypatch.setenv("TEST_USER_PASSWORD", "hunter2")
        monkeypatch.setattr(auth, "auth_config", {})
        with pytest.raises(RuntimeError, match="misconfigured"):
            auth.authenticate_cookie()

    def test_non_success_authn_status_raises_runtime_error(self, monkeypatch):
        monkeypatch.setenv("TEST_USER_EMAIL", "user@test.invalid")
        monkeypatch.setenv("TEST_USER_PASSWORD", "hunter2")

        mock_session = MagicMock()
        authn_resp = MagicMock()
        authn_resp.json.return_value = {"status": "MFA_REQUIRED"}
        mock_session.post.return_value = authn_resp

        with patch.object(auth.requests, "Session", return_value=mock_session):
            with pytest.raises(RuntimeError, match="Unable to get session token"):
                auth.authenticate_cookie()

    def test_login_non_redirect_raises_runtime_error(self, monkeypatch):
        monkeypatch.setenv("TEST_USER_EMAIL", "user@test.invalid")
        monkeypatch.setenv("TEST_USER_PASSWORD", "hunter2")

        mock_session = MagicMock()
        authn_resp = MagicMock()
        authn_resp.json.return_value = {"status": "SUCCESS", "sessionToken": "tok123"}
        mock_session.post.return_value = authn_resp
        mock_session.get.return_value = MagicMock(status_code=200)

        with patch.object(auth.requests, "Session", return_value=mock_session):
            with pytest.raises(RuntimeError, match="did not redirect|instead of a redirect"):
                auth.authenticate_cookie()


# ─── 3. authenticate_cookie_authjs ──────────────────────────────────────────────
#
# The Auth.js flow makes two POSTs (signin, then authn) and two GETs (csrf, then the
# authorize follow), so these tests assert on the *order* of those calls — getting
# csrf/signin out of order is exactly the bug that makes Auth.js reject the auth code.

AUTHJS_CONFIG = {
    "auth_base_url": "https://auth.invalid",
    "login_url": "https://studio.invalid/api/auth",
    "cookie_name": "__Secure-authjs.session-token",
    "login_flow": "authjs",
}

AUTHORIZE_URL = "https://okta.invalid/oauth2/v1/authorize?client_id=abc&code_challenge=xyz"


def _authjs_session(
    csrf_json: dict | None = None,
    signin_resp: MagicMock | None = None,
    cookie_value: str = "authjs-cookie-value",
    csrf_not_json: bool = False,
) -> MagicMock:
    """Build a mock Session wired for the 4-step Auth.js flow.

    GETs, in order:  csrf → authorize-follow
    POSTs, in order: signin → authn
    """
    mock_session = MagicMock()

    csrf_resp = MagicMock(status_code=200)
    if csrf_not_json:
        csrf_resp.json.side_effect = ValueError("not json")
    else:
        csrf_resp.json.return_value = {"csrfToken": "csrf-tok"} if csrf_json is None else csrf_json
    callback_resp = MagicMock(status_code=200, url="https://studio.invalid/", history=[])
    mock_session.get.side_effect = [csrf_resp, callback_resp]

    if signin_resp is None:
        signin_resp = MagicMock(status_code=302, headers={"Location": AUTHORIZE_URL})
    authn_resp = MagicMock(status_code=200)
    authn_resp.json.return_value = {"status": "SUCCESS", "sessionToken": "tok123"}
    mock_session.post.side_effect = [signin_resp, authn_resp]

    mock_session.cookies.get.return_value = cookie_value
    return mock_session


@pytest.fixture
def authjs_creds(monkeypatch):
    monkeypatch.setenv("TEST_USER_EMAIL", "user@test.invalid")
    monkeypatch.setenv("TEST_USER_PASSWORD", "hunter2")
    monkeypatch.setattr(auth, "auth_config", dict(AUTHJS_CONFIG))


class TestAuthenticateCookieAuthjsHappyPath:
    def test_returns_final_session_cookie(self, authjs_creds):
        mock_session = _authjs_session()

        with patch.object(auth.requests, "Session", return_value=mock_session):
            result = auth.authenticate_cookie_authjs()

        assert result == "authjs-cookie-value"
        mock_session.cookies.get.assert_called_once_with("__Secure-authjs.session-token")

    def test_csrf_is_fetched_before_signin_is_posted(self, authjs_creds):
        mock_session = _authjs_session()

        with patch.object(auth.requests, "Session", return_value=mock_session):
            auth.authenticate_cookie_authjs()

        # csrf must be the FIRST call — Auth.js rejects a signin POST without the token.
        assert mock_session.get.call_args_list[0].args[0] == "https://studio.invalid/api/auth/csrf"
        signin_call = mock_session.post.call_args_list[0]
        assert signin_call.args[0] == "https://studio.invalid/api/auth/signin/okta"
        assert signin_call.kwargs["data"]["csrfToken"] == "csrf-tok"
        assert signin_call.kwargs["allow_redirects"] is False

    def test_session_token_is_injected_into_authorize_url(self, authjs_creds):
        mock_session = _authjs_session()

        with patch.object(auth.requests, "Session", return_value=mock_session):
            auth.authenticate_cookie_authjs()

        # authn is the second POST, and its token rides the authorize URL on the final GET.
        assert mock_session.post.call_args_list[1].args[0] == "https://auth.invalid/api/v1/authn"
        follow_url = mock_session.get.call_args_list[1].args[0]
        assert "sessionToken=tok123" in follow_url
        assert "code_challenge=xyz" in follow_url  # PKCE params preserved

    def test_provider_is_configurable(self, authjs_creds, monkeypatch):
        auth.auth_config["provider"] = "okta-custom"
        mock_session = _authjs_session()

        with patch.object(auth.requests, "Session", return_value=mock_session):
            auth.authenticate_cookie_authjs()

        assert mock_session.post.call_args_list[0].args[0].endswith("/signin/okta-custom")

    def test_trailing_slash_in_login_url_is_normalised(self, authjs_creds):
        auth.auth_config["login_url"] = "https://studio.invalid/api/auth/"
        mock_session = _authjs_session()

        with patch.object(auth.requests, "Session", return_value=mock_session):
            auth.authenticate_cookie_authjs()

        assert mock_session.get.call_args_list[0].args[0] == "https://studio.invalid/api/auth/csrf"


class TestAuthenticateCookieAuthjsErrors:
    def test_missing_csrf_token_raises_runtime_error(self, authjs_creds):
        mock_session = _authjs_session(csrf_json={})

        with patch.object(auth.requests, "Session", return_value=mock_session):
            with pytest.raises(RuntimeError, match="csrfToken"):
                auth.authenticate_cookie_authjs()

    def test_blank_csrf_token_raises_runtime_error(self, authjs_creds):
        mock_session = _authjs_session(csrf_json={"csrfToken": ""})

        with patch.object(auth.requests, "Session", return_value=mock_session):
            with pytest.raises(RuntimeError, match="csrfToken"):
                auth.authenticate_cookie_authjs()

    def test_non_json_csrf_response_raises_runtime_error(self, authjs_creds):
        mock_session = _authjs_session(csrf_not_json=True)

        with patch.object(auth.requests, "Session", return_value=mock_session):
            with pytest.raises(RuntimeError, match="csrfToken"):
                auth.authenticate_cookie_authjs()

    def test_signin_non_redirect_raises_runtime_error(self, authjs_creds):
        mock_session = _authjs_session(signin_resp=MagicMock(status_code=200, headers={}))

        with patch.object(auth.requests, "Session", return_value=mock_session):
            with pytest.raises(RuntimeError, match="instead of a redirect"):
                auth.authenticate_cookie_authjs()

    def test_authjs_error_redirect_is_surfaced(self, authjs_creds):
        # Auth.js reports its own failures as a 302 to an error page, not a 4xx — so this
        # must fail loudly here rather than later with a confusing "cookie not found".
        error_redirect = MagicMock(
            status_code=302,
            headers={"Location": "https://studio.invalid/api/auth/error?error=Configuration"},
        )
        mock_session = _authjs_session(signin_resp=error_redirect)

        with patch.object(auth.requests, "Session", return_value=mock_session):
            with pytest.raises(RuntimeError, match="error=Configuration|Configuration"):
                auth.authenticate_cookie_authjs()

    def test_missing_csrf_error_redirect_is_surfaced(self, authjs_creds):
        error_redirect = MagicMock(
            status_code=302,
            headers={"Location": "https://studio.invalid/signin?error=MissingCSRF"},
        )
        mock_session = _authjs_session(signin_resp=error_redirect)

        with patch.object(auth.requests, "Session", return_value=mock_session):
            with pytest.raises(RuntimeError, match="MissingCSRF"):
                auth.authenticate_cookie_authjs()

    def test_cookie_absent_after_callback_returns_none(self, authjs_creds):
        # login() is what turns this None into a RuntimeError for callers (see
        # ensure_fresh_session_cookie); the flow itself just reports what it found.
        mock_session = _authjs_session(cookie_value=None)

        with patch.object(auth.requests, "Session", return_value=mock_session):
            assert auth.authenticate_cookie_authjs() is None

    def test_missing_credentials_raises_runtime_error(self, monkeypatch):
        monkeypatch.setattr(auth, "auth_config", dict(AUTHJS_CONFIG))
        monkeypatch.delenv("TEST_USER_EMAIL", raising=False)
        monkeypatch.delenv("TEST_USER_PASSWORD", raising=False)
        mock_session = _authjs_session()

        with patch.object(auth.requests, "Session", return_value=mock_session):
            with pytest.raises(RuntimeError, match="Missing credential"):
                auth.authenticate_cookie_authjs()

    def test_missing_auth_config_raises_runtime_error(self, monkeypatch):
        monkeypatch.setenv("TEST_USER_EMAIL", "user@test.invalid")
        monkeypatch.setenv("TEST_USER_PASSWORD", "hunter2")
        monkeypatch.setattr(auth, "auth_config", {"login_flow": "authjs"})
        with pytest.raises(RuntimeError, match="misconfigured"):
            auth.authenticate_cookie_authjs()


# ─── 4. login() dispatch ────────────────────────────────────────────────────────
#
# _LOGIN_FLOWS captures the flow functions by reference at import time (same pattern as
# locust_user._AUTH_STRATEGIES), so these patch the registry rather than the module
# attributes — that's the seam dispatch actually reads.

@pytest.fixture
def flows(monkeypatch):
    """Swap _LOGIN_FLOWS for mocks, returning {"dex": mock, "authjs": mock}."""
    mocks = {
        "dex": MagicMock(return_value="dex-cookie"),
        "authjs": MagicMock(return_value="authjs-cookie"),
    }
    monkeypatch.setattr(auth, "_LOGIN_FLOWS", mocks)
    return mocks


class TestLoginDispatch:
    def test_dex_is_the_default_when_login_flow_is_unset(self, monkeypatch, flows):
        monkeypatch.setattr(auth, "auth_config", {})
        assert auth.login() == "dex-cookie"
        flows["dex"].assert_called_once()
        flows["authjs"].assert_not_called()

    def test_explicit_dex_dispatches_to_dex_flow(self, monkeypatch, flows):
        monkeypatch.setattr(auth, "auth_config", {"login_flow": "dex"})
        assert auth.login() == "dex-cookie"
        flows["dex"].assert_called_once()
        flows["authjs"].assert_not_called()

    def test_authjs_dispatches_to_authjs_flow(self, monkeypatch, flows):
        monkeypatch.setattr(auth, "auth_config", {"login_flow": "authjs"})
        assert auth.login() == "authjs-cookie"
        flows["authjs"].assert_called_once()
        flows["dex"].assert_not_called()

    def test_blank_login_flow_falls_back_to_dex(self, monkeypatch, flows):
        # An environment override that resolves to "" must not blow up — treat it as unset.
        monkeypatch.setattr(auth, "auth_config", {"login_flow": ""})
        assert auth.login() == "dex-cookie"
        flows["dex"].assert_called_once()

    def test_unknown_login_flow_raises_value_error_listing_valid_flows(self, monkeypatch, flows):
        monkeypatch.setattr(auth, "auth_config", {"login_flow": "saml"})
        with pytest.raises(ValueError, match="Unknown login_flow"):
            auth.login()

    def test_overrides_are_passed_through_to_the_flow(self, monkeypatch, flows):
        monkeypatch.setattr(auth, "auth_config", {"login_flow": "authjs"})
        auth.login(
            auth_base_url="https://a.invalid",
            login_url="https://b.invalid/api/auth",
            cookie_name="c",
        )
        assert flows["authjs"].call_args.args == (
            "https://a.invalid", "https://b.invalid/api/auth", "c",
        )

    def test_real_registry_maps_flows_to_their_functions(self):
        """Guards the registry the mocked tests above replace."""
        assert auth._LOGIN_FLOWS["dex"] is auth.authenticate_cookie
        assert auth._LOGIN_FLOWS["authjs"] is auth.authenticate_cookie_authjs

    def test_registry_covers_every_schema_login_flow(self):
        """_LOGIN_FLOWS must stay in sync with the schema's auth.login_flow enum —
        a profile that validates should never dispatch to a missing flow."""
        import yaml
        from pathlib import Path

        schema_path = Path(auth.__file__).parent / "load_profile.schema.yml"
        schema = yaml.safe_load(schema_path.read_text())
        enum = schema["properties"]["auth"]["properties"]["login_flow"]["enum"]
        assert set(enum) == set(auth._LOGIN_FLOWS)
