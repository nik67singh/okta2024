"""Unit tests for OktaAuth.get_user_info — field extraction from ID token claims."""

from __future__ import annotations

import urllib.parse
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.okta_auth import OktaAuth, OktaRefreshUnavailableError, browser_bound_nonce

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_okta_auth() -> OktaAuth:
    """Return an OktaAuth instance with a minimal settings stub."""
    settings = MagicMock()
    settings.okta_domain = "https://test.oktapreview.com"
    settings.okta_client_id = "test_client_id"
    settings.okta_client_secret = "test_secret"
    settings.okta_redirect_uri = "http://localhost:8000/api/v1/auth/callback"
    settings.okta_scopes = ["openid", "email", "profile"]
    # Patch PyJWKClient so no network call is made during construction
    with patch("app.services.okta_auth.PyJWKClient"):
        return OktaAuth(settings)


FULL_CLAIMS = {
    "sub": "00u_test_user_id",
    "email": "test.user@example.com",
    "name": "Test User",
    "country": "US",
    "state": "Test State",
    "department": "Engineering",
    "direct_report": False,
    "location": "Test Office (HQ)",
    "manager": "manager@example.com",
    "workerType": "EMPLOYEE",
    # Claims present in the token but NOT extracted (should be ignored)
    "amr": ["mfa", "pwd"],
    "aud": "test_client_id",
    "iss": "https://test.oktapreview.com",
    "nonce": "some-nonce",
    "ver": 1,
}


# ---------------------------------------------------------------------------
# Browser-bound nonce
# ---------------------------------------------------------------------------

def test_browser_bound_state_nonce_is_hash_of_returned_binding() -> None:
    auth = _make_okta_auth()

    state, binding = auth.generate_browser_bound_auth_state()

    assert state["nonce"] == browser_bound_nonce(binding)
    assert binding not in str(state)



# ---------------------------------------------------------------------------
# Happy path — all 9 fields present
# ---------------------------------------------------------------------------

def test_get_user_info_extracts_all_fields() -> None:
    """get_user_info returns all 9 configured fields when claims are fully populated."""
    auth = _make_okta_auth()

    with patch.object(auth, "decode_id_token", return_value=FULL_CLAIMS):
        result = auth.get_user_info("fake.id.token", expected_nonce="some-nonce")

    assert result["sub"] == FULL_CLAIMS["sub"]
    assert result["email"] == FULL_CLAIMS["email"]
    assert result["name"] == FULL_CLAIMS["name"]
    assert result["country"] == FULL_CLAIMS["country"]
    assert result["state"] == FULL_CLAIMS["state"]
    assert result["department"] == FULL_CLAIMS["department"]
    assert result["direct_report"] is False
    assert result["location"] == FULL_CLAIMS["location"]
    assert result["manager"] == FULL_CLAIMS["manager"]
    assert result["worker_type"] == FULL_CLAIMS["workerType"]


def test_get_user_info_maps_workerType_to_worker_type() -> None:
    """The Okta claim 'workerType' must be mapped to the snake_case key 'worker_type'."""
    auth = _make_okta_auth()

    with patch.object(auth, "decode_id_token", return_value=FULL_CLAIMS):
        result = auth.get_user_info("fake.id.token", expected_nonce="some-nonce")

    # Okta claim key must NOT leak into the result
    assert "workerType" not in result
    assert result["worker_type"] == "EMPLOYEE"


def test_get_user_info_does_not_expose_unextracted_claims() -> None:
    """Claims not in our extraction list (amr, aud, nonce, etc.) must not appear."""
    auth = _make_okta_auth()

    with patch.object(auth, "decode_id_token", return_value=FULL_CLAIMS):
        result = auth.get_user_info("fake.id.token", expected_nonce="some-nonce")

    unexpected = {"amr", "aud", "iss", "nonce", "ver", "given_name", "family_name"}
    assert unexpected.isdisjoint(result.keys()), (
        f"Unexpected keys found in user_info: {unexpected & result.keys()}"
    )


# ---------------------------------------------------------------------------
# Partial claims — fields absent from the token default gracefully
# ---------------------------------------------------------------------------

MINIMAL_CLAIMS = {
    "sub": "00u_minimal",
    "email": "minimal@example.com",
    "name": "Minimal User",
    # All org-specific fields absent (e.g. external IdP, non-Okta employee)
}


def test_get_user_info_defaults_missing_string_fields_to_empty_string() -> None:
    """Optional string fields default to '' when absent from the token."""
    auth = _make_okta_auth()

    with patch.object(auth, "decode_id_token", return_value=MINIMAL_CLAIMS):
        result = auth.get_user_info("fake.id.token", expected_nonce="some-nonce")

    assert result["country"] == ""
    assert result["state"] == ""
    assert result["department"] == ""
    assert result["location"] == ""
    assert result["manager"] == ""
    assert result["worker_type"] == ""


def test_get_user_info_defaults_direct_report_to_false() -> None:
    """direct_report defaults to False when the claim is absent."""
    auth = _make_okta_auth()

    with patch.object(auth, "decode_id_token", return_value=MINIMAL_CLAIMS):
        result = auth.get_user_info("fake.id.token", expected_nonce="some-nonce")

    assert result["direct_report"] is False


def test_get_user_info_sub_is_none_when_absent() -> None:
    """sub returns None when not present (unusual but should not raise)."""
    auth = _make_okta_auth()

    with patch.object(auth, "decode_id_token", return_value={}):
        result = auth.get_user_info("fake.id.token", expected_nonce="some-nonce")

    assert result["sub"] is None


# ---------------------------------------------------------------------------
# Return shape — always has exactly the expected keys
# ---------------------------------------------------------------------------

EXPECTED_KEYS = {
    "sub", "email", "name", "country", "state",
    "department", "direct_report", "location", "manager", "worker_type",
    "employee_number",
}


@pytest.mark.parametrize("claims", [FULL_CLAIMS, MINIMAL_CLAIMS, {}])
def test_get_user_info_always_returns_expected_keys(claims: dict) -> None:
    """get_user_info always returns exactly the documented keys regardless of input."""
    auth = _make_okta_auth()

    with patch.object(auth, "decode_id_token", return_value=claims):
        result = auth.get_user_info("fake.id.token", expected_nonce="some-nonce")

    assert set(result.keys()) == EXPECTED_KEYS


# ---------------------------------------------------------------------------
# OIDC authorize / code exchange — redirect URI handling
# ---------------------------------------------------------------------------


def _mock_httpx_client(mock_response: MagicMock) -> MagicMock:
    """Return a MagicMock usable as ``async with httpx.AsyncClient(...) as c``."""
    client = MagicMock()
    client.post = AsyncMock(return_value=mock_response)
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)
    return client


def _response(status: int, body: dict | None = None, text: str = "") -> MagicMock:
    r = MagicMock()
    r.status_code = status
    r.json.return_value = body if body is not None else {}
    r.text = text or (str(body) if body else "")
    return r


def test_get_authorization_url_uses_provided_redirect_uri() -> None:
    auth = _make_okta_auth()
    redirect_uri = "http://localhost:8765/api/auth/callback"

    url = auth.get_authorization_url(
        {"state": "state-1", "nonce": "nonce-1", "code_challenge": "challenge-1"},
        redirect_uri,
    )

    params = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert params["redirect_uri"] == [redirect_uri]
    assert params["prompt"] == ["login"]


def test_get_authorization_url_supports_silent_prompt() -> None:
    auth = _make_okta_auth()

    url = auth.get_authorization_url(
        {"state": "state-1", "nonce": "nonce-1", "code_challenge": "challenge-1"},
        "http://localhost:8765/api/auth/callback",
        prompt="none",
    )

    params = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert params["prompt"] == ["none"]


@pytest.mark.asyncio
async def test_exchange_code_posts_provided_redirect_uri() -> None:
    auth = _make_okta_auth()
    redirect_uri = "http://localhost:8765/api/auth/callback"
    client = _mock_httpx_client(_response(200, {"access_token": "at"}))

    with patch("app.services.okta_auth.httpx.AsyncClient", return_value=client):
        result = await auth.exchange_code("code-1", "verifier-1", redirect_uri)

    assert result == {"access_token": "at"}
    sent_data = client.post.await_args.kwargs["data"]
    assert sent_data["grant_type"] == "authorization_code"
    assert sent_data["code"] == "code-1"
    assert sent_data["code_verifier"] == "verifier-1"
    assert sent_data["redirect_uri"] == redirect_uri


# ---------------------------------------------------------------------------
# refresh_access_token + revoke_token — httpx client mocking
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_refresh_access_token_returns_body_on_200() -> None:
    auth = _make_okta_auth()
    client = _mock_httpx_client(
        _response(200, {"access_token": "at-new", "expires_in": 3600}),
    )

    with patch("app.services.okta_auth.httpx.AsyncClient", return_value=client):
        result = await auth.refresh_access_token("rt-original")

    assert result == {"access_token": "at-new", "expires_in": 3600}
    # Request went to the token endpoint with grant_type=refresh_token
    sent_data = client.post.await_args.kwargs["data"]
    assert sent_data["grant_type"] == "refresh_token"
    assert sent_data["refresh_token"] == "rt-original"
    assert sent_data["client_id"] == "test_client_id"


@pytest.mark.asyncio
async def test_refresh_access_token_returns_none_when_okta_rejects_the_grant() -> None:
    auth = _make_okta_auth()
    client = _mock_httpx_client(_response(400, {"error": "invalid_grant"}))

    with patch("app.services.okta_auth.httpx.AsyncClient", return_value=client):
        result = await auth.refresh_access_token("rt-revoked")

    assert result is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "body"),
    [(500, {"error": "server_error"}), (503, {}), (429, {"error": "rate_limited"}), (400, {"error": "invalid_request"})],
)
async def test_refresh_access_token_raises_when_okta_cannot_answer(status: int, body: dict) -> None:
    # Anything but invalid_grant says nothing about the refresh token itself.
    auth = _make_okta_auth()
    client = _mock_httpx_client(_response(status, body))

    with (
        patch("app.services.okta_auth.httpx.AsyncClient", return_value=client),
        pytest.raises(OktaRefreshUnavailableError),
    ):
        await auth.refresh_access_token("rt")


@pytest.mark.asyncio
async def test_refresh_access_token_raises_on_network_error() -> None:
    import httpx

    auth = _make_okta_auth()
    client = MagicMock()
    client.post = AsyncMock(side_effect=httpx.ConnectError("no route to host"))
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)

    with (
        patch("app.services.okta_auth.httpx.AsyncClient", return_value=client),
        pytest.raises(OktaRefreshUnavailableError),
    ):
        await auth.refresh_access_token("rt")


@pytest.mark.asyncio
async def test_revoke_token_returns_true_on_2xx() -> None:
    auth = _make_okta_auth()
    client = _mock_httpx_client(_response(200, {}))

    with patch("app.services.okta_auth.httpx.AsyncClient", return_value=client):
        ok = await auth.revoke_token("rt", "refresh_token")

    assert ok is True
    sent_data = client.post.await_args.kwargs["data"]
    assert sent_data["token"] == "rt"
    assert sent_data["token_type_hint"] == "refresh_token"


@pytest.mark.asyncio
async def test_revoke_token_returns_false_on_non_2xx() -> None:
    auth = _make_okta_auth()
    client = _mock_httpx_client(_response(500, {"error": "server_error"}))

    with patch("app.services.okta_auth.httpx.AsyncClient", return_value=client):
        ok = await auth.revoke_token("rt", "refresh_token")

    assert ok is False


@pytest.mark.asyncio
async def test_revoke_token_returns_false_on_network_error() -> None:
    import httpx

    auth = _make_okta_auth()
    client = MagicMock()
    client.post = AsyncMock(side_effect=httpx.ConnectError("no route"))
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.services.okta_auth.httpx.AsyncClient", return_value=client):
        ok = await auth.revoke_token("rt", "refresh_token")

    assert ok is False


# ---------------------------------------------------------------------------
# verify_access_token — Phase 2 JWT verification for the MCP path
# ---------------------------------------------------------------------------


def test_verify_access_token_returns_claims_on_success() -> None:
    """Happy path: PyJWKClient returns a signing key and jwt.decode succeeds."""
    auth = _make_okta_auth()
    fake_claims = {
        "iss": "https://test.oktapreview.com",
        "aud": "https://test.oktapreview.com",
        "cid": "test_client_id",
        "sub": "00u_user_1",
        "exp": 1_800_000_000,
        "iat": 1_799_999_000,
    }
    fake_signing_key = MagicMock()
    fake_signing_key.key = "fake-public-key"
    auth._oidc_jwks_client.get_signing_key_from_jwt = MagicMock(
        return_value=fake_signing_key,
    )
    with patch("app.services.okta_auth.jwt.decode", return_value=fake_claims):
        claims = auth.verify_access_token("eyJ.fake.token")
    assert claims == fake_claims


def test_verify_access_token_raises_when_cid_is_another_app() -> None:
    """A token that is signature/iss/aud-valid but was minted for a *different*
    app in the same Okta org (different ``cid``) must be rejected."""
    auth = _make_okta_auth()
    # Signature, issuer, and audience all pass — only cid differs. This is the
    # cross-app token-replay scenario the org-level AS makes possible.
    other_app_claims = {
        "iss": "https://test.oktapreview.com",
        "aud": "https://test.oktapreview.com",
        "cid": "some_other_app_client_id",
        "sub": "00u_user_1",
        "exp": 1_800_000_000,
        "iat": 1_799_999_000,
    }
    fake_signing_key = MagicMock()
    fake_signing_key.key = "fake-public-key"
    auth._oidc_jwks_client.get_signing_key_from_jwt = MagicMock(
        return_value=fake_signing_key,
    )
    with patch("app.services.okta_auth.jwt.decode", return_value=other_app_claims):
        with pytest.raises(ValueError, match="not issued for this application"):
            auth.verify_access_token("eyJ.fake.token")


def test_verify_access_token_raises_when_cid_missing() -> None:
    """A token with no ``cid`` claim at all must be rejected, not treated as
    a match against a falsy client_id."""
    auth = _make_okta_auth()
    claims_without_cid = {
        "iss": "https://test.oktapreview.com",
        "aud": "https://test.oktapreview.com",
        "sub": "00u_user_1",
        "exp": 1_800_000_000,
        "iat": 1_799_999_000,
    }
    fake_signing_key = MagicMock()
    fake_signing_key.key = "fake-public-key"
    auth._oidc_jwks_client.get_signing_key_from_jwt = MagicMock(
        return_value=fake_signing_key,
    )
    with patch("app.services.okta_auth.jwt.decode", return_value=claims_without_cid):
        with pytest.raises(ValueError, match="not issued for this application"):
            auth.verify_access_token("eyJ.fake.token")


def test_verify_access_token_raises_on_invalid_signature() -> None:
    """A PyJWTError subclass (e.g. InvalidSignatureError) must become ValueError."""
    import jwt as pyjwt

    auth = _make_okta_auth()
    fake_signing_key = MagicMock()
    fake_signing_key.key = "fake-public-key"
    auth._oidc_jwks_client.get_signing_key_from_jwt = MagicMock(
        return_value=fake_signing_key,
    )
    with patch(
        "app.services.okta_auth.jwt.decode",
        side_effect=pyjwt.InvalidSignatureError("bad sig"),
    ):
        with pytest.raises(ValueError, match="Access token verification failed"):
            auth.verify_access_token("eyJ.fake.token")


def test_verify_access_token_raises_on_expired() -> None:
    import jwt as pyjwt

    auth = _make_okta_auth()
    fake_signing_key = MagicMock()
    fake_signing_key.key = "fake-public-key"
    auth._oidc_jwks_client.get_signing_key_from_jwt = MagicMock(
        return_value=fake_signing_key,
    )
    with patch(
        "app.services.okta_auth.jwt.decode",
        side_effect=pyjwt.ExpiredSignatureError("exp in past"),
    ):
        with pytest.raises(ValueError, match="Access token verification failed"):
            auth.verify_access_token("eyJ.fake.token")


def test_verify_access_token_raises_on_audience_mismatch() -> None:
    import jwt as pyjwt

    auth = _make_okta_auth()
    fake_signing_key = MagicMock()
    fake_signing_key.key = "fake-public-key"
    auth._oidc_jwks_client.get_signing_key_from_jwt = MagicMock(
        return_value=fake_signing_key,
    )
    with patch(
        "app.services.okta_auth.jwt.decode",
        side_effect=pyjwt.InvalidAudienceError("wrong aud"),
    ):
        with pytest.raises(ValueError, match="Access token verification failed"):
            auth.verify_access_token("eyJ.fake.token")
