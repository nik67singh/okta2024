"""Tests for identity resolution in src/mcp_server/server.py.

Covers all 5 paths documented in the module docstring:
  1. ALB                       — x-user-id header
  2. Direct Bearer             — Authorization: Bearer <Okta JWT>
  3. LiteLLM allowlisted       — X-Litellm-User-Token (JWT, renamed by litellm-mcp-patch)
  4. LiteLLM email-only        — X-Litellm-User-Email + non-JWT virtual key
  5. Dev fallback              — no headers at all → DEV_USER_ID

Plus an explicit fall-through case where both headers arrive but the token
fails to validate (virtual-key callers on an allowlisted server).

The three bearer/email side-effects are stubbed at the server module level
so the tests don't hit Okta JWKS or RDS.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest


# Imported lazily inside fixtures so the conftest env defaults apply first.
def _server_module():
    from src.mcp_server import server
    return server


# ── helpers ───────────────────────────────────────────────────────────────────

class _Headers(dict):
    """Case-insensitive header dict matching Starlette/FastMCP semantics."""
    def __init__(self, **kw):
        super().__init__({k.lower(): v for k, v in kw.items()})

    def get(self, key, default=None):
        return super().get(key.lower(), default)


def _ctx(**headers) -> SimpleNamespace:
    return SimpleNamespace(
        request_context=SimpleNamespace(
            request=SimpleNamespace(headers=_Headers(**headers))
        )
    )


@pytest.fixture
def stubs():
    """Stub the three external dependencies of the identity helpers.

    Yields a (bearer_sub, bearer_claims, resolve_email) triple of MagicMocks
    so each test can configure return values per-call.
    """
    server = _server_module()
    with patch.object(server, "_extract_bearer_sub") as bs, \
         patch.object(server, "_extract_bearer_claims") as bc, \
         patch.object(server, "_resolve_email") as re:
        bs.return_value = None
        bc.return_value = None
        re.return_value = None
        yield bs, bc, re


# ── Path 1: ALB ───────────────────────────────────────────────────────────────

class TestPathALB:
    """x-user-id header set → trusted upstream, no token parsing."""

    def test_user_id_returns_header(self, stubs):
        server = _server_module()
        ctx = _ctx(**{"x-user-id": "alb-uuid-1"})
        assert server._user_id(ctx) == "alb-uuid-1"

    def test_token_claims_returns_none(self, stubs):
        server = _server_module()
        ctx = _ctx(**{"x-user-id": "alb-uuid-1", "authorization": "Bearer xyz"})
        # Even if Authorization is present, ALB path short-circuits.
        assert server._token_claims(ctx) is None

    def test_agent_id_uses_verified_header(self, stubs):
        server = _server_module()
        ctx = _ctx(**{"x-user-id": "alb-uuid-1", "x-verified-agent-id": "agent-A"})
        assert server._agent_id(ctx) == "agent-A"

    def test_agent_id_none_when_no_verified_header(self, stubs):
        server = _server_module()
        ctx = _ctx(**{"x-user-id": "alb-uuid-1"})
        assert server._agent_id(ctx) is None


# ── Path 2: Direct Bearer ─────────────────────────────────────────────────────

class TestPathDirectBearer:
    """Authorization: Bearer <Okta JWT> — direct agent / OBO calls."""

    def test_user_id_extracts_sub(self, stubs):
        """Bearer JWT: sub comes from _extract_bearer_claims now
        (single-pass identity resolution; sub is one field of the claims dict)."""
        _, bc, _ = stubs                                    # bearer_claims mock
        bc.return_value = {"sub": "okta-sub-2"}
        server = _server_module()
        ctx = _ctx(authorization="Bearer tok")
        assert server._user_id(ctx) == "okta-sub-2"

    def test_agent_id_uses_act_sub(self, stubs):
        _, bc, _ = stubs
        bc.return_value = {"sub": "user-x", "act": {"sub": "agent-act"}}
        server = _server_module()
        ctx = _ctx(authorization="Bearer jwt-token")
        assert server._agent_id(ctx) == "agent-act"

    def test_agent_id_falls_back_to_cid(self, stubs):
        _, bc, _ = stubs
        bc.return_value = {"sub": "user-x", "cid": "client-id-7"}
        server = _server_module()
        ctx = _ctx(authorization="Bearer jwt-token")
        assert server._agent_id(ctx) == "client-id-7"

    def test_token_claims_returned_for_scope_check(self, stubs):
        _, bc, _ = stubs
        bc.return_value = {"sub": "u", "scp": ["rag:search"]}
        server = _server_module()
        ctx = _ctx(authorization="Bearer jwt-token")
        assert server._token_claims(ctx) == {"sub": "u", "scp": ["rag:search"]}


# ── Path 3: LiteLLM allowlisted (JWT renamed) ─────────────────────────────────

class TestPathLitellmJWT:
    """X-Litellm-User-Token holds the renamed Okta JWT (allowlisted servers)."""

    def test_user_id_parses_renamed_token(self, stubs):
        """x-litellm-user-token path — claims mock feeds the whole path."""
        _, bc, _ = stubs
        bc.return_value = {"sub": "litellm-jwt-sub"}
        server = _server_module()
        ctx = _ctx(**{
            "x-litellm-user-token": "renamed-jwt",
            "x-litellm-user-email": "user@okta.com",       # ignored — no email fallback
        })
        assert server._user_id(ctx) == "litellm-jwt-sub"

    def test_user_id_jwt_wins_over_email(self, stubs):
        """When both x-litellm-user-token and x-litellm-user-email are set,
        JWT wins. Email fallback was intentionally removed
        (see docstring at top of server.py)."""
        _, bc, _ = stubs
        bc.return_value = {"sub": "jwt-sub"}
        server = _server_module()
        ctx = _ctx(**{
            "x-litellm-user-token": "renamed-jwt",
            "x-litellm-user-email": "user@okta.com",
        })
        assert server._user_id(ctx) == "jwt-sub"

    def test_agent_id_extracts_from_renamed_token(self, stubs):
        _, bc, _ = stubs
        # Returns claims only when called with the renamed-token header.
        bc.side_effect = lambda h: {"cid": "litellm-client"} if h == "Bearer renamed-jwt" else None
        server = _server_module()
        ctx = _ctx(**{"x-litellm-user-token": "renamed-jwt"})
        assert server._agent_id(ctx) == "litellm-client"

    def test_token_claims_returned_from_renamed_token(self, stubs):
        _, bc, _ = stubs
        bc.side_effect = lambda h: {"sub": "u", "scp": ["rag:search"]} \
            if h == "Bearer renamed-jwt" else None
        server = _server_module()
        ctx = _ctx(**{"x-litellm-user-token": "renamed-jwt"})
        assert server._token_claims(ctx) == {"sub": "u", "scp": ["rag:search"]}


# ── Path 4: LiteLLM email-only (virtual key) ──────────────────────────────────

class TestPathLitellmEmail:
    """X-Litellm-User-Email present, no JWT (LiteLLM virtual-key caller)."""

    def test_user_id_does_not_resolve_email(self, stubs, monkeypatch):
        """Regression guard: x-litellm-user-email must NEVER produce a user_id
        from _user_id. The header is forgeable (set by any caller behind
        LiteLLM) and was intentionally removed as an identity source — see the
        server.py module docstring on "X-Litellm-User-Email is intentionally
        removed: user identity must come from a cryptographically signed
        token claim".

        _resolve_email is still imported (used by /ask-stream's raw HTTP
        handler around server.py:844, gated by LiteLLM virtual-key
        entitlement), but _user_id must NOT call it.
        """
        monkeypatch.setenv("DEV_USER_ID", "")    # hermetic: ignore local .env
        _, _, re = stubs
        re.side_effect = lambda e: "okta-uuid-from-email" if e == "user@okta.com" else None
        server = _server_module()
        ctx = _ctx(**{"x-litellm-user-email": "user@okta.com"})

        # Email alone → no identity → DEV_USER_ID default ("")
        assert server._user_id(ctx) == ""
        # Crucial assertion: _resolve_email must not be invoked from _user_id
        re.assert_not_called()

    def test_user_id_does_not_fall_through_to_email(self, stubs, monkeypatch):
        """Virtual key won't parse as JWT → _user_id returns DEV_USER_ID
        default. Must NOT fall through to email resolution. The virtual-key +
        email fallback would let any caller present arbitrary
        x-litellm-user-email and have it treated as authenticated identity.
        """
        monkeypatch.setenv("DEV_USER_ID", "")
        bs, _, re = stubs
        bs.return_value = None    # virtual key doesn't parse as JWT
        re.side_effect = lambda e: "uuid-from-email" if e == "user@okta.com" else None
        server = _server_module()
        ctx = _ctx(**{
            "x-litellm-user-token": "sk-litellm-virtual-key",
            "x-litellm-user-email": "user@okta.com",
        })

        assert server._user_id(ctx) == ""
        re.assert_not_called()

    def test_token_claims_none_skips_scope_check(self, stubs):
        """Email-only path returns None from _token_claims so check_tool_scope is a no-op,
        explicitly trusting LiteLLM as a pre-validated upstream."""
        server = _server_module()
        ctx = _ctx(**{"x-litellm-user-email": "user@okta.com"})
        assert server._token_claims(ctx) is None

    def test_agent_id_is_none(self, stubs):
        server = _server_module()
        ctx = _ctx(**{"x-litellm-user-email": "user@okta.com"})
        assert server._agent_id(ctx) is None


# ── Path 5: Dev fallback ──────────────────────────────────────────────────────

class TestPathDevFallback:
    """No identity headers — pure local / stdio testing."""

    def test_user_id_returns_dev_user(self, stubs, monkeypatch):
        monkeypatch.setenv("DEV_USER_ID", "dev-fallback-uuid")
        server = _server_module()
        ctx = _ctx()
        assert server._user_id(ctx) == "dev-fallback-uuid"

    def test_user_id_empty_when_dev_unset(self, stubs, monkeypatch):
        monkeypatch.setenv("DEV_USER_ID", "")
        server = _server_module()
        ctx = _ctx()
        assert server._user_id(ctx) == ""

    def test_agent_id_none(self, stubs):
        server = _server_module()
        assert server._agent_id(_ctx()) is None

    def test_token_claims_none(self, stubs):
        server = _server_module()
        assert server._token_claims(_ctx()) is None


# ───────────────────────────────────────────────────────────────────
# _is_delegated helper.
#
# Semantics under the new access model:
#   Delegated (M2M)  ⇔  x-user-id matches a well-known M2M actor id (_M2M_ACTOR_IDS).
#   Non-M2M x-user-id values are treated as ALB-forwarded end-user identities.
# Nothing else matters:
#   - JWT aud, act.sub, cid, OKTA_AUDIENCE_FALLBACK are all IRRELEVANT here.
#     Studio UI callers always have identity = jwt.sub (never delegated).
#     M2M callers always identify themselves via the x-user-id header
#     (there is no JWT on the M2M path — trust boundary is the ingress).
#   - x-verified-agent-id alone does NOT trigger delegation — it only
#     scopes source_tags; the caller is still the Studio user.
# ───────────────────────────────────────────────────────────────────

class TestIsDelegated:

    def test_x_user_id_present_true(self, stubs):
        """M2M path: x-user-id header set → delegated."""
        server = _server_module()
        ctx = _ctx(**{"x-user-id": "langgraph-m2m-agent"})
        assert server._is_delegated(ctx) is True

    def test_x_user_id_present_with_agent_header_true(self, stubs):
        """M2M path with agent scoping — still just delegated."""
        server = _server_module()
        ctx = _ctx(**{
            "x-user-id":            "langgraph-m2m-agent",
            "x-verified-agent-id":  "hr_agent",
        })
        assert server._is_delegated(ctx) is True

    def test_jwt_only_false(self, stubs):
        """Studio UI direct: bearer JWT, no x-user-id → NOT delegated."""
        _, bc, _ = stubs
        bc.return_value = {"sub": "00u_alice", "cid": "studio_client_id"}
        server = _server_module()
        ctx = _ctx(authorization="Bearer tok")
        assert server._is_delegated(ctx) is False

    def test_jwt_with_agent_picker_false(self, stubs):
        """Studio UI + agent picker (no x-user-id) → NOT delegated.
        Agent picker only scopes sources — caller identity is unchanged."""
        _, bc, _ = stubs
        bc.return_value = {"sub": "00u_alice"}
        server = _server_module()
        ctx = _ctx(authorization="Bearer tok",
                   **{"x-verified-agent-id": "hr_agent"})
        assert server._is_delegated(ctx) is False

    def test_jwt_with_act_claim_false(self, stubs):
        """Even a JWT with act.sub (RFC 8693 OBO shape) is not delegated
        unless x-user-id is also present. Under the new model, delegation
        is a header signal, not a JWT-shape signal."""
        _, bc, _ = stubs
        bc.return_value = {"sub": "00u_alice", "act": {"sub": "agent-cid"}}
        server = _server_module()
        ctx = _ctx(authorization="Bearer tok")
        assert server._is_delegated(ctx) is False

    def test_empty_x_user_id_false(self, stubs):
        """Empty header value → falsy → not delegated."""
        server = _server_module()
        ctx = _ctx(**{"x-user-id": ""})
        assert server._is_delegated(ctx) is False

    def test_no_headers_false(self, stubs):
        server = _server_module()
        ctx = _ctx()
        assert server._is_delegated(ctx) is False

    def test_no_ctx_false(self, stubs):
        server = _server_module()
        assert server._is_delegated(None) is False

    def test_no_request_context_false(self, stubs):
        """Guard the None-attribute path."""
        server = _server_module()
        class _Empty:
            request_context = None
        assert server._is_delegated(_Empty()) is False


# ── Edge case: virtual key + email on allowlisted server ──────────────────────

class TestVirtualKeyFallthrough:
    """Allowlisted server forwards both headers, but token is a LiteLLM
    virtual key (not a JWT). Bearer parse fails → identity is unresolved.
    
    Historical contract was "email lookup wins" — that was removed for
    security (x-litellm-user-email is forgeable). This class now pins the
    fail-closed contract: virtual-key-only callers must NOT yield a user_id
    derived from any header LiteLLM can stamp on a request.
    """

    def test_user_id_does_not_fall_through_to_email(self, stubs, monkeypatch):
        """Regression guard duplicated here (also present in
        TestPathLitellmEmail) because this class specifically exercises the
        BOTH-headers-present shape — the exact request shape an allowlisted
        server sees from a virtual-key caller. The duplication is intentional:
        if someone re-introduces email fallback, BOTH tests must be deleted
        before this regression can land."""
        monkeypatch.setenv("DEV_USER_ID", "")
        bs, _, re = stubs
        bs.return_value = None    # virtual key won't parse as JWT
        re.side_effect = lambda e: "uuid-from-email" if e == "user@okta.com" else None
        server = _server_module()
        ctx = _ctx(**{
            "x-litellm-user-token": "sk-litellm-virtual-key",
            "x-litellm-user-email": "user@okta.com",
        })

        assert server._user_id(ctx) == ""
        re.assert_not_called()

    def test_token_claims_none_when_virtual_key(self, stubs):
        """LiteLLM virtual key won't yield claims → _token_claims returns
        None → check_tool_scope is a no-op, trusting LiteLLM's upstream
        entitlement check on the virtual key."""
        _, bc, _ = stubs
        bc.return_value = None    # virtual key won't yield claims
        server = _server_module()
        ctx = _ctx(**{
            "x-litellm-user-token": "sk-litellm-virtual-key",
            "x-litellm-user-email": "user@okta.com",
        })
        assert server._token_claims(ctx) is None
