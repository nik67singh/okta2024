"""Unit tests for OktaDirectoryClient's auth handling (okta_directory_client.py).

Two Okta requirements are exercised here, both against httpx.AsyncClient mocked via
unittest.mock.AsyncMock (this repo's convention — see test_rag_proxy_integration.py) rather
than through the route:

1. private_key_jwt (RFC 7523) — the token request is authenticated with a signed client
   assertion, not a client secret.
2. DPoP (RFC 9449) — every request (token + resource) carries a DPoP proof header, and the
   first attempt against a fresh nonce is refused with `use_dpop_nonce` + a `DPoP-Nonce`
   response header; the caller retries once with that nonce.
"""
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
import jwt as pyjwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from okta_directory_client import OktaDirectoryClient, get_okta_directory_client

TOKEN_URL = "https://example.okta.com/oauth2/v1/token"
ORG_URL = "https://example.okta.com"

_RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _client():
    return OktaDirectoryClient(
        org_url=ORG_URL,
        client_id="client-123",
        signing_key=_RSA_KEY,
        signing_alg="RS256",
        kid="test-kid",
        scope="okta.users.read",
        token_url=TOKEN_URL,
    )


def _resp(status, body, headers=None, request=None):
    return httpx.Response(
        status,
        json=body,
        headers=headers or {},
        request=request or httpx.Request("POST", TOKEN_URL),
    )


def _nonce_refused(next_nonce="nonce-1"):
    return _resp(400, {"error": "use_dpop_nonce"}, headers={"dpop-nonce": next_nonce})


def _rsa_public_key():
    return _RSA_KEY.public_key()


# ── private_key_jwt (client assertion) ────────────────────────────────────────


@pytest.mark.asyncio
async def test_token_request_authenticates_with_a_signed_client_assertion():
    client = _client()
    ok = _resp(200, {"access_token": "tok-1", "expires_in": 3600})

    with patch.object(httpx.AsyncClient, "post", AsyncMock(return_value=ok)) as post:
        await client._get_access_token()

    _, kwargs = post.call_args
    data = kwargs["data"]
    assert data["grant_type"] == "client_credentials"
    assert data["client_assertion_type"] == "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
    assert "client_secret" not in data

    assertion = data["client_assertion"]
    header = pyjwt.get_unverified_header(assertion)
    assert header["kid"] == "test-kid"
    # Verified with the RSA public key, proving it's signed by our private key, not just
    # decodable — a forged assertion would fail this call.
    claims = pyjwt.decode(assertion, _rsa_public_key(), algorithms=["RS256"], audience=TOKEN_URL)
    assert claims["iss"] == claims["sub"] == "client-123"
    assert claims["aud"] == TOKEN_URL


# ── DPoP ───────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_token_request_carries_a_dpop_proof_header():
    client = _client()
    ok = _resp(200, {"access_token": "tok-1", "expires_in": 3600}, headers={"dpop-nonce": "n2"})

    with patch.object(httpx.AsyncClient, "post", AsyncMock(return_value=ok)) as post:
        token = await client._get_access_token()

    assert token == "tok-1"
    _, kwargs = post.call_args
    proof = kwargs["headers"]["DPoP"]
    header = pyjwt.get_unverified_header(proof)
    assert header["typ"] == "dpop+jwt"
    assert header["alg"] == "ES256"
    assert "jwk" in header
    claims = pyjwt.decode(proof, options={"verify_signature": False})
    assert claims["htm"] == "POST"
    assert claims["htu"] == TOKEN_URL
    assert "ath" not in claims  # no access token exists yet at the token endpoint


@pytest.mark.asyncio
async def test_token_request_retries_once_on_use_dpop_nonce():
    client = _client()
    refused = _nonce_refused(next_nonce="server-nonce")
    ok = _resp(200, {"access_token": "tok-2", "expires_in": 3600})

    with patch.object(httpx.AsyncClient, "post", AsyncMock(side_effect=[refused, ok])) as post:
        token = await client._get_access_token()

    assert token == "tok-2"
    assert post.await_count == 2
    second_proof = post.call_args_list[1].kwargs["headers"]["DPoP"]
    claims = pyjwt.decode(second_proof, options={"verify_signature": False})
    assert claims["nonce"] == "server-nonce"


@pytest.mark.asyncio
async def test_token_is_cached_across_calls():
    client = _client()
    ok = _resp(200, {"access_token": "tok-3", "expires_in": 3600})

    with patch.object(httpx.AsyncClient, "post", AsyncMock(return_value=ok)) as post:
        first = await client._get_access_token()
        second = await client._get_access_token()

    assert first == second == "tok-3"
    assert post.await_count == 1


@pytest.mark.asyncio
async def test_resource_call_uses_dpop_authorization_scheme_and_ath_claim():
    client = _client()
    client._access_token = "tok-4"
    client._token_expiry = datetime.now() + timedelta(hours=1)

    users_resp = _resp(200, [{"id": "00u1", "status": "ACTIVE", "profile": {}}])

    with patch.object(httpx.AsyncClient, "get", AsyncMock(return_value=users_resp)) as get:
        users = await client.search_users(q="jane", search=None, limit=20)

    assert users == [{"id": "00u1", "status": "ACTIVE", "profile": {}}]
    _, kwargs = get.call_args
    assert kwargs["headers"]["Authorization"] == "DPoP tok-4"
    proof = kwargs["headers"]["DPoP"]
    claims = pyjwt.decode(proof, options={"verify_signature": False})
    assert claims["htm"] == "GET"
    assert claims["htu"] == f"{ORG_URL}/api/v1/users"
    assert "ath" in claims  # bound to the specific access token used


@pytest.mark.asyncio
async def test_resource_call_retries_once_on_use_dpop_nonce():
    client = _client()
    client._access_token = "tok-5"
    client._token_expiry = datetime.now() + timedelta(hours=1)

    refused = _nonce_refused(next_nonce="resource-nonce")
    ok = _resp(200, [])

    with patch.object(httpx.AsyncClient, "get", AsyncMock(side_effect=[refused, ok])) as get:
        await client.search_users(q="jane", search=None, limit=20)

    assert get.await_count == 2
    second_proof = get.call_args_list[1].kwargs["headers"]["DPoP"]
    claims = pyjwt.decode(second_proof, options={"verify_signature": False})
    assert claims["nonce"] == "resource-nonce"


# ── active-only filtering ───────────────────────────────────────────────────────
# Okta rejects `q` combined with `search` in one request, so the two params enforce
# active-only differently: `search` gets the status clause ANDed in server-side; `q` goes
# out unfiltered and results are filtered by `status` client-side afterward.


@pytest.mark.asyncio
async def test_search_param_gets_active_filter_anded_in_server_side():
    client = _client()
    client._access_token = "tok-6"
    client._token_expiry = datetime.now() + timedelta(hours=1)
    ok = _resp(200, [])

    with patch.object(httpx.AsyncClient, "get", AsyncMock(return_value=ok)) as get:
        await client.search_users(q=None, search='profile.department eq "Eng"', limit=20)

    _, kwargs = get.call_args
    assert kwargs["params"]["search"] == '(profile.department eq "Eng") and status eq "ACTIVE"'
    assert "q" not in kwargs["params"]


@pytest.mark.asyncio
async def test_q_only_sends_no_status_filter_param_but_drops_inactive_results():
    client = _client()
    client._access_token = "tok-7"
    client._token_expiry = datetime.now() + timedelta(hours=1)
    ok = _resp(
        200,
        [
            {"status": "ACTIVE", "profile": {"firstName": "Jane"}},
            {"status": "SUSPENDED", "profile": {"firstName": "Bob"}},
            {"status": "DEPROVISIONED", "profile": {"firstName": "Eve"}},
        ],
    )

    with patch.object(httpx.AsyncClient, "get", AsyncMock(return_value=ok)) as get:
        users = await client.search_users(q="j", search=None, limit=20)

    _, kwargs = get.call_args
    assert kwargs["params"]["q"] == "j"
    assert "search" not in kwargs["params"]
    assert users == [{"status": "ACTIVE", "profile": {"firstName": "Jane"}}]


# ── get_okta_directory_client / Secrets Manager wiring ────────────────────────


@pytest.fixture(autouse=True)
def reset_singleton():
    import okta_directory_client as mod
    mod._client = None
    yield
    mod._client = None


def _rsa_jwk(kid="secret-kid"):
    import base64
    import json as _json

    pub = _RSA_KEY.public_key().public_numbers()
    priv = _RSA_KEY.private_numbers()

    def b64u(n):
        length = (n.bit_length() + 7) // 8
        return base64.urlsafe_b64encode(n.to_bytes(length, "big")).rstrip(b"=").decode()

    jwk = {
        "kty": "RSA",
        "n": b64u(pub.n),
        "e": b64u(pub.e),
        "d": b64u(priv.d),
        "p": b64u(priv.p),
        "q": b64u(priv.q),
        "dp": b64u(priv.dmp1),
        "dq": b64u(priv.dmq1),
        "qi": b64u(priv.iqmp),
        "kid": kid,
    }
    return _json.dumps(jwk)


def test_not_configured_when_org_url_missing():
    import okta_directory_client as mod
    from okta_directory_client import OktaDirectoryNotConfigured

    with patch.object(mod, "OKTA_ORG_URL", ""), patch.object(
        mod, "OKTA_DIRECTORY_CLIENT_ID", "svc-app-1"
    ), patch.object(mod, "OKTA_DIRECTORY_PRIVATE_KEY_JWK", _rsa_jwk()):
        with pytest.raises(OktaDirectoryNotConfigured):
            get_okta_directory_client()


def test_not_configured_when_client_id_missing():
    import okta_directory_client as mod
    from okta_directory_client import OktaDirectoryNotConfigured

    with patch.object(mod, "OKTA_ORG_URL", ORG_URL), patch.object(
        mod, "OKTA_DIRECTORY_CLIENT_ID", ""
    ), patch.object(mod, "OKTA_DIRECTORY_PRIVATE_KEY_JWK", _rsa_jwk()):
        with pytest.raises(OktaDirectoryNotConfigured):
            get_okta_directory_client()


def test_not_configured_when_private_key_jwk_malformed():
    import okta_directory_client as mod
    from okta_directory_client import OktaDirectoryNotConfigured

    with patch.object(mod, "OKTA_ORG_URL", ORG_URL), patch.object(
        mod, "OKTA_DIRECTORY_CLIENT_ID", "svc-app-1"
    ), patch.object(mod, "OKTA_DIRECTORY_PRIVATE_KEY_JWK", "not-json"):
        with pytest.raises(OktaDirectoryNotConfigured):
            get_okta_directory_client()


def test_builds_client_from_private_key_jwk_env_var():
    import okta_directory_client as mod

    with patch.object(mod, "OKTA_ORG_URL", ORG_URL), patch.object(
        mod, "OKTA_DIRECTORY_CLIENT_ID", "svc-app-1"
    ), patch.object(mod, "OKTA_DIRECTORY_PRIVATE_KEY_JWK", _rsa_jwk(kid="secret-kid")):
        client = get_okta_directory_client()

    assert client.client_id == "svc-app-1"
    assert client.signing_alg == "RS256"
    assert client.kid == "secret-kid"
