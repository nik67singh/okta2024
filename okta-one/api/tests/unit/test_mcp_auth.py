"""Unit tests for the MCP resource server's Okta token verifier."""

from __future__ import annotations

import time
from typing import Any
from unittest.mock import MagicMock, patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.mcp.auth import (
    OktaJwtVerifier,
    TrustedIssuer,
    missing_mcp_auth_settings,
    trusted_issuers,
)

ISSUER = "https://test.oktapreview.com/oauth2/ausTEST"
AUDIENCE = "api://okta-one-mcp"
CLIENT = "0oaTESTCLIENT"
XAA_ISSUER = "https://test.okta.com/oauth2/ausXAA"
XAA_AUDIENCE = "api://okta-one-mcp-xaa"
XAA_CLIENT = "0oaXAARESOURCE"
SCOPE = "dex:ask"
UID = "00uTESTUSER"


@pytest.fixture(scope="module")
def signing_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def xaa_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def other_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _issuer(
    name: str, issuer: str, audience: str, client: str, jwks_uri: str | None = None
) -> TrustedIssuer:
    return TrustedIssuer(
        name=name,
        issuer=issuer,
        audiences=(audience,),
        client_ids=frozenset({client}),
        jwks_uri=jwks_uri or f"{issuer}/v1/keys",
    )


OAUTH = _issuer("oauth", ISSUER, AUDIENCE, CLIENT)
XAA = _issuer("xaa", XAA_ISSUER, XAA_AUDIENCE, XAA_CLIENT)


def _jwks_clients(keys: dict[str, rsa.RSAPrivateKey]) -> Any:
    """Patch PyJWKClient so each JWKS URL serves the public part of its key."""

    def factory(uri: str, **_: Any) -> MagicMock:
        client = MagicMock()
        client.get_signing_key_from_jwt.return_value = MagicMock(key=keys[uri].public_key())
        return client

    return patch("app.mcp.auth.PyJWKClient", side_effect=factory)


@pytest.fixture()
def verifier(signing_key: rsa.RSAPrivateKey) -> OktaJwtVerifier:
    with _jwks_clients({OAUTH.jwks_uri: signing_key}):
        return OktaJwtVerifier(issuers=[OAUTH], required_scope=SCOPE)


@pytest.fixture()
def both(signing_key: rsa.RSAPrivateKey, xaa_key: rsa.RSAPrivateKey) -> OktaJwtVerifier:
    with _jwks_clients({OAUTH.jwks_uri: signing_key, XAA.jwks_uri: xaa_key}):
        return OktaJwtVerifier(issuers=[XAA, OAUTH], required_scope=SCOPE)


def _claims(**overrides: Any) -> dict[str, Any]:
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + 3600,
        "uid": UID,
        "sub": "test.user@example.com",
        "cid": CLIENT,
        "scp": [SCOPE, "offline_access"],
    }
    claims.update(overrides)
    return {k: v for k, v in claims.items() if v is not None}


def _token(key: rsa.RSAPrivateKey, **overrides: Any) -> str:
    return jwt.encode(_claims(**overrides), key, algorithm="RS256")


def _xaa_token(key: rsa.RSAPrivateKey, **overrides: Any) -> str:
    return _token(key, **{"iss": XAA_ISSUER, "aud": XAA_AUDIENCE, "cid": XAA_CLIENT, **overrides})


async def test_valid_token_returns_uid_as_subject(
    verifier: OktaJwtVerifier, signing_key: rsa.RSAPrivateKey
) -> None:
    token = await verifier.verify_token(_token(signing_key))

    assert token is not None
    assert token.subject == UID
    assert token.client_id == CLIENT
    assert SCOPE in token.scopes
    assert token.resource == AUDIENCE
    assert token.claims["via"] == "oauth"


async def test_space_separated_scope_claim_is_accepted(
    verifier: OktaJwtVerifier, signing_key: rsa.RSAPrivateKey
) -> None:
    token = await verifier.verify_token(_token(signing_key, scp=None, scope=f"openid {SCOPE}"))

    assert token is not None
    assert SCOPE in token.scopes


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"aud": "api://another-resource"}, id="wrong-audience"),
        pytest.param({"iss": "https://test.oktapreview.com/oauth2/ausOTHER"}, id="wrong-issuer"),
        pytest.param({"exp": int(time.time()) - 60}, id="expired"),
        pytest.param({"uid": None}, id="no-uid"),
        pytest.param({"uid": "  "}, id="blank-uid"),
        pytest.param({"uid": 123}, id="non-string-uid"),
        pytest.param({"scp": ["openid", "offline_access"]}, id="missing-scope"),
        pytest.param({"cid": "0oaOTHERCLIENT"}, id="client-not-allowed"),
        pytest.param({"cid": None}, id="no-client"),
    ],
)
async def test_invalid_claims_are_rejected(
    verifier: OktaJwtVerifier, signing_key: rsa.RSAPrivateKey, overrides: dict[str, Any]
) -> None:
    assert await verifier.verify_token(_token(signing_key, **overrides)) is None


async def test_token_signed_by_another_key_is_rejected(
    verifier: OktaJwtVerifier, other_key: rsa.RSAPrivateKey
) -> None:
    assert await verifier.verify_token(_token(other_key)) is None


async def test_unsigned_token_is_rejected(verifier: OktaJwtVerifier) -> None:
    unsigned = jwt.encode(_claims(), key="", algorithm="none")

    assert await verifier.verify_token(unsigned) is None


async def test_hs256_token_is_rejected(verifier: OktaJwtVerifier) -> None:
    forged = jwt.encode(_claims(), key="a-shared-secret-of-enough-length", algorithm="HS256")

    assert await verifier.verify_token(forged) is None


async def test_malformed_token_is_rejected(verifier: OktaJwtVerifier) -> None:
    assert await verifier.verify_token("not-a-jwt") is None


async def test_jwks_unreachable_is_rejected(signing_key: rsa.RSAPrivateKey) -> None:
    jwks = MagicMock()
    jwks.get_signing_key_from_jwt.side_effect = jwt.exceptions.PyJWKClientConnectionError("down")
    with patch("app.mcp.auth.PyJWKClient", return_value=jwks):
        verifier = OktaJwtVerifier(issuers=[OAUTH], required_scope=SCOPE)

    assert await verifier.verify_token(_token(signing_key)) is None


async def test_xaa_and_direct_tokens_are_both_accepted(
    both: OktaJwtVerifier, signing_key: rsa.RSAPrivateKey, xaa_key: rsa.RSAPrivateKey
) -> None:
    direct = await both.verify_token(_token(signing_key))
    xaa = await both.verify_token(_xaa_token(xaa_key))

    assert direct is not None
    assert direct.claims["via"] == "oauth"
    assert xaa is not None
    assert xaa.claims["via"] == "xaa"
    assert xaa.subject == UID
    assert xaa.client_id == XAA_CLIENT
    assert xaa.resource == XAA_AUDIENCE


async def test_issuer_cannot_borrow_another_issuers_client(
    both: OktaJwtVerifier, xaa_key: rsa.RSAPrivateKey
) -> None:
    # An XAA token that carries the direct-OAuth client is not allowed.
    assert await both.verify_token(_xaa_token(xaa_key, cid=CLIENT)) is None


async def test_issuer_cannot_borrow_another_issuers_audience(
    both: OktaJwtVerifier, xaa_key: rsa.RSAPrivateKey
) -> None:
    assert await both.verify_token(_xaa_token(xaa_key, aud=AUDIENCE)) is None


async def test_token_signed_by_the_other_issuers_key_is_rejected(
    both: OktaJwtVerifier, signing_key: rsa.RSAPrivateKey
) -> None:
    # The claims name the XAA issuer, but the direct-OAuth issuer's key signed it.
    assert await both.verify_token(_xaa_token(signing_key)) is None


async def test_unverified_issuer_never_selects_a_new_jwks_url(
    signing_key: rsa.RSAPrivateKey,
) -> None:
    with patch("app.mcp.auth.PyJWKClient") as jwk_client:
        jwk_client.return_value.get_signing_key_from_jwt.return_value = MagicMock(
            key=signing_key.public_key()
        )
        verifier = OktaJwtVerifier(issuers=[OAUTH], required_scope=SCOPE)
        result = await verifier.verify_token(_token(signing_key, iss="https://evil.example"))

    assert result is None
    assert [c.args[0] for c in jwk_client.call_args_list] == [OAUTH.jwks_uri]
    jwk_client.return_value.get_signing_key_from_jwt.assert_not_called()


def test_verifier_needs_an_issuer() -> None:
    with pytest.raises(ValueError, match="trusted issuer"):
        OktaJwtVerifier(issuers=[], required_scope=SCOPE)


def _settings(**overrides: Any) -> MagicMock:
    settings = MagicMock()
    values: dict[str, Any] = {
        "mcp_public_base_url": "http://localhost:8090",
        "mcp_oauth_scope": SCOPE,
        "mcp_oauth_issuer": ISSUER,
        "mcp_oauth_audience": AUDIENCE,
        "mcp_oauth_client_ids": [CLIENT],
        "mcp_xaa_enabled": False,
        "mcp_xaa_issuer": "",
        "mcp_xaa_audience": "",
        "mcp_xaa_client_ids": [],
        "mcp_xaa_jwks_uri": "",
    }
    values.update(overrides)
    for name, value in values.items():
        setattr(settings, name, value)
    return settings


XAA_SETTINGS = {
    "mcp_xaa_enabled": True,
    "mcp_xaa_issuer": XAA_ISSUER,
    "mcp_xaa_audience": XAA_AUDIENCE,
    "mcp_xaa_client_ids": [XAA_CLIENT],
}


def test_trusted_issuers_lists_xaa_first() -> None:
    issuers = trusted_issuers(_settings(**XAA_SETTINGS))

    assert [entry.name for entry in issuers] == ["xaa", "oauth"]
    assert issuers[0].client_ids == frozenset({XAA_CLIENT})
    assert issuers[0].jwks_uri == f"{XAA_ISSUER}/v1/keys"


def test_xaa_jwks_uri_override_is_used() -> None:
    issuers = trusted_issuers(
        _settings(**XAA_SETTINGS, mcp_xaa_jwks_uri="https://keys.example/jwks")
    )

    assert issuers[0].jwks_uri == "https://keys.example/jwks"


def test_xaa_only_service_has_one_issuer() -> None:
    settings = _settings(**XAA_SETTINGS, mcp_oauth_issuer="", mcp_oauth_client_ids=[])

    assert [entry.name for entry in trusted_issuers(settings)] == ["xaa"]
    assert missing_mcp_auth_settings(settings) == []


def test_complete_settings_have_nothing_missing() -> None:
    assert missing_mcp_auth_settings(_settings()) == []
    assert missing_mcp_auth_settings(_settings(**XAA_SETTINGS)) == []


@pytest.mark.parametrize(
    ("overrides", "missing"),
    [
        pytest.param({"mcp_oauth_client_ids": []}, ["MCP_OAUTH_CLIENT_IDS"], id="oauth-no-clients"),
        pytest.param(
            {"mcp_oauth_issuer": ""},
            ["MCP_OAUTH_ISSUER"],
            id="no-issuer-at-all",
        ),
        pytest.param(
            {**XAA_SETTINGS, "mcp_xaa_client_ids": []},
            ["MCP_XAA_CLIENT_IDS"],
            id="xaa-no-clients",
        ),
        pytest.param(
            {**XAA_SETTINGS, "mcp_xaa_issuer": "", "mcp_xaa_audience": ""},
            ["MCP_XAA_ISSUER", "MCP_XAA_AUDIENCE"],
            id="xaa-half-configured",
        ),
    ],
)
def test_half_configured_settings_are_reported(
    overrides: dict[str, Any], missing: list[str]
) -> None:
    assert missing_mcp_auth_settings(_settings(**overrides)) == missing
