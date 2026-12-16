"""Unit tests for the optional agent token issuer in auth.authenticate()."""
import json
import os
import time

os.environ.setdefault("AUDIENCE", "test-audience")
os.environ.setdefault("ISSUER", "test-issuer")
os.environ.setdefault("JWKS_URI", "https://example.com/jwks")

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.authentication import AuthenticationError
from structlog.testing import capture_logs

import auth as auth_module

PRIMARY_ISSUER = os.environ["ISSUER"]
PRIMARY_AUDIENCE = os.environ["AUDIENCE"]
FB_ISSUER = "https://ooo-ai.oktapreview.com/oauth2/aus12tezmukuENKJC1d8"
FB_AUDIENCE = "https://one.dev.atko.ai"
FB_CLIENT = "wlp12xditxkf8GWIi1d8"
FB_SCOPE = "oktaone.agent.access"
KID = "test-kid"


def _new_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwks_for(private_key, kid=KID) -> dict:
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk.update({"kid": kid, "alg": "RS256", "use": "sig"})
    return {"keys": [jwk]}


def _token(private_key, **overrides) -> str:
    now = int(time.time())
    claims = {
        "iss": FB_ISSUER,
        "aud": FB_AUDIENCE,
        "sub": "user@example.com",
        "uid": "00u123",
        "cid": FB_CLIENT,
        "scp": [FB_SCOPE],
        "iat": now,
        "exp": now + 300,
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": KID})


@pytest.fixture(scope="module")
def key():
    return _new_key()


@pytest.fixture
def agent_token_on(monkeypatch, key):
    cfg = auth_module._load_agent_token_config(
        {
            "MCP_AGENT_TOKEN_ISSUER": FB_ISSUER,
            "MCP_AGENT_TOKEN_AUDIENCE": FB_AUDIENCE,
            "MCP_AGENT_TOKEN_CLIENT_IDS": FB_CLIENT,
            "MCP_AGENT_TOKEN_SCOPE": FB_SCOPE,
        }
    )
    monkeypatch.setattr(auth_module, "AGENT_TOKEN", cfg)
    calls = {"agent_token": 0, "primary": 0}

    async def fake_agent_token_jwks():
        calls["agent_token"] += 1
        return _jwks_for(key)

    async def fake_primary_jwks():
        calls["primary"] += 1
        return {"keys": []}

    monkeypatch.setattr(auth_module, "get_agent_token_jwks", fake_agent_token_jwks)
    monkeypatch.setattr(auth_module, "get_jwks", fake_primary_jwks)
    return calls


async def _auth(token):
    return await auth_module.authenticate(f"Bearer {token}")


# -- config parsing -----------------------------------------------------------


FULL_ENV = {
    "MCP_AGENT_TOKEN_ISSUER": FB_ISSUER + "/",
    "MCP_AGENT_TOKEN_AUDIENCE": FB_AUDIENCE,
    "MCP_AGENT_TOKEN_CLIENT_IDS": "a, b  c",
    "MCP_AGENT_TOKEN_SCOPE": FB_SCOPE,
}


def test_config_off_when_issuer_unset_or_blank():
    assert auth_module._load_agent_token_config({}) is None
    assert auth_module._load_agent_token_config({"MCP_AGENT_TOKEN_ISSUER": "  "}) is None


def test_config_parses_values_and_defaults_jwks_uri():
    cfg = auth_module._load_agent_token_config(FULL_ENV)
    assert cfg.issuer == FB_ISSUER
    assert cfg.audience == FB_AUDIENCE
    assert cfg.client_ids == frozenset({"a", "b", "c"})
    assert cfg.required_scope == FB_SCOPE
    assert cfg.jwks_uri == FB_ISSUER + "/v1/keys"


def test_config_explicit_jwks_uri():
    cfg = auth_module._load_agent_token_config(
        {**FULL_ENV, "MCP_AGENT_TOKEN_JWKS_URI": "https://keys.example.com/jwks"}
    )
    assert cfg.jwks_uri == "https://keys.example.com/jwks"


@pytest.mark.parametrize(
    "missing",
    ["MCP_AGENT_TOKEN_AUDIENCE", "MCP_AGENT_TOKEN_CLIENT_IDS", "MCP_AGENT_TOKEN_SCOPE"],
)
def test_config_missing_required_turns_the_check_off_and_names_the_variable(missing):
    env = {k: v for k, v in FULL_ENV.items() if k != missing}
    with capture_logs() as logs:
        assert auth_module._load_agent_token_config(env) is None
    assert missing in logs[0]["keys"]


def test_config_names_all_missing_variables():
    with capture_logs() as logs:
        assert auth_module._load_agent_token_config({"MCP_AGENT_TOKEN_ISSUER": FB_ISSUER}) is None
    assert logs[0]["log_level"] == "error"
    assert logs[0]["keys"] == ["MCP_AGENT_TOKEN_AUDIENCE", "MCP_AGENT_TOKEN_CLIENT_IDS", "MCP_AGENT_TOKEN_SCOPE"]


# -- feature off --------------------------------------------------------------


@pytest.mark.asyncio
async def test_agent_token_off_token_goes_to_primary_and_fails(monkeypatch, key):
    monkeypatch.setattr(auth_module, "AGENT_TOKEN", None)
    called = []

    async def primary_jwks():
        called.append("primary")
        return {"keys": []}

    monkeypatch.setattr(auth_module, "get_jwks", primary_jwks)
    with pytest.raises(AuthenticationError):
        await _auth(_token(key))
    assert called == ["primary"]


# -- feature on ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_agent_token_token_accepted(agent_token_on, key):
    token = _token(key)
    result = await _auth(token)
    assert result["identity"] == "00u123"
    assert result["permissions"] == [FB_SCOPE]
    assert result["raw_token"] == f"Bearer {token}"
    assert agent_token_on == {"agent_token": 1, "primary": 0}


@pytest.mark.asyncio
async def test_agent_token_issuer_match_ignores_trailing_slash_but_claims_check_is_strict(
    agent_token_on, key
):
    with pytest.raises(AuthenticationError, match="Invalid token issuer"):
        await _auth(_token(key, iss=FB_ISSUER + "/"))
    assert agent_token_on["agent_token"] == 1


@pytest.mark.asyncio
async def test_agent_token_scope_string_claim(agent_token_on, key):
    result = await _auth(_token(key, scp=None, scope=f"openid {FB_SCOPE}"))
    assert result["permissions"] == ["openid", FB_SCOPE]


@pytest.mark.asyncio
async def test_agent_token_identity_falls_back_to_sub(agent_token_on, key):
    result = await _auth(_token(key, uid=None))
    assert result["identity"] == "user@example.com"


@pytest.mark.asyncio
async def test_agent_token_rejects_wrong_cid(agent_token_on, key):
    with pytest.raises(AuthenticationError, match="Invalid token"):
        await _auth(_token(key, cid="other-client"))


@pytest.mark.asyncio
async def test_agent_token_rejects_missing_cid(agent_token_on, key):
    with pytest.raises(AuthenticationError, match="Invalid token"):
        await _auth(_token(key, cid=None))


@pytest.mark.asyncio
async def test_agent_token_rejects_missing_scope(agent_token_on, key):
    with pytest.raises(AuthenticationError, match="Invalid token"):
        await _auth(_token(key, scp=["other.scope"]))


@pytest.mark.asyncio
async def test_agent_token_rejects_wrong_audience(agent_token_on, key):
    with pytest.raises(AuthenticationError, match="Invalid token audience"):
        await _auth(_token(key, aud="https://elsewhere.example.com"))


@pytest.mark.asyncio
async def test_agent_token_rejects_primary_audience(agent_token_on, key):
    with pytest.raises(AuthenticationError, match="Invalid token audience"):
        await _auth(_token(key, aud=PRIMARY_AUDIENCE))


@pytest.mark.asyncio
async def test_agent_token_rejects_expired(agent_token_on, key):
    now = int(time.time())
    with pytest.raises(AuthenticationError, match="Token has expired"):
        await _auth(_token(key, iat=now - 600, exp=now - 300))


@pytest.mark.asyncio
async def test_agent_token_rejects_wrong_signing_key(agent_token_on):
    with pytest.raises(AuthenticationError, match="Invalid token"):
        await _auth(_token(_new_key()))


@pytest.mark.asyncio
async def test_primary_token_still_uses_primary_path(monkeypatch, agent_token_on):
    primary_key = _new_key()

    async def primary_jwks():
        agent_token_on["primary"] += 1
        return _jwks_for(primary_key)

    monkeypatch.setattr(auth_module, "get_jwks", primary_jwks)
    token = _token(
        primary_key,
        iss=PRIMARY_ISSUER,
        aud=PRIMARY_AUDIENCE,
        cid="not-a-agent token-client",
        scp=None,
        scope="read write",
    )
    result = await _auth(token)
    assert result["identity"] == "00u123"
    assert result["permissions"] == ["read", "write"]
    assert agent_token_on["primary"] == 1
    assert agent_token_on["agent_token"] == 0


@pytest.mark.asyncio
async def test_primary_issuer_token_signed_by_agent_token_key_is_rejected(
    monkeypatch, agent_token_on, key
):
    async def primary_jwks():
        return _jwks_for(_new_key())

    monkeypatch.setattr(auth_module, "get_jwks", primary_jwks)
    with pytest.raises(AuthenticationError):
        await _auth(_token(key, iss=PRIMARY_ISSUER, aud=PRIMARY_AUDIENCE))
    assert agent_token_on["agent_token"] == 0


# -- JWKS cache ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_jwks_cache_is_keyed_by_uri(monkeypatch):
    monkeypatch.setattr(auth_module, "_jwks_cache", {})
    fetched = []

    class FakeResponse:
        def __init__(self, url):
            self.url = url

        def raise_for_status(self):
            pass

        def json(self):
            return {"keys": [], "src": self.url}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, timeout=None):
            fetched.append(url)
            return FakeResponse(url)

    monkeypatch.setattr(auth_module.httpx, "AsyncClient", FakeClient)
    a = await auth_module._fetch_jwks("https://a.example.com/keys")
    b = await auth_module._fetch_jwks("https://b.example.com/keys")
    a2 = await auth_module._fetch_jwks("https://a.example.com/keys")
    assert a["src"] != b["src"]
    assert a2 is a
    assert fetched == ["https://a.example.com/keys", "https://b.example.com/keys"]
