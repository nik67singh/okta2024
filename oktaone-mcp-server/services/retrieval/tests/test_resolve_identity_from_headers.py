"""Nail down the 4-source identity resolver. Any change to precedence
between x-user-id / Authorization / x-litellm-user-token / DEV_USER_ID
should break exactly one test here."""

from unittest.mock import patch
from src.mcp_server.server import _resolve_identity_from_headers, _M2M_ACTOR_IDS


class _H(dict):
    """Case-insensitive header stub that mimics Starlette's Headers.get."""
    def get(self, k, default=""):
        return super().get(k.lower(), default) or default
    def __init__(self, **kw): super().__init__({k.lower().replace("_","-"): v for k,v in kw.items()})


class TestIdentityPrecedence:
    def test_x_user_id_wins_over_jwt(self, monkeypatch):
        # ALB-injected x-user-id is the strongest signal — a JWT sub must NOT override it.
        monkeypatch.setattr("src.mcp_server.server._extract_bearer_claims",
                            lambda *_: {"sub": "should_not_win"})
        ident = _resolve_identity_from_headers(_H(x_user_id="alice",
                                                  authorization="Bearer x"))
        assert ident.user_id == "alice"

    def test_jwt_used_when_no_x_user_id(self, monkeypatch):
        monkeypatch.setattr("src.mcp_server.server._extract_bearer_claims",
                            lambda auth: {"sub": "00u_bob", "email": "b@x"} if auth else None)
        ident = _resolve_identity_from_headers(_H(authorization="Bearer x"))
        assert ident.user_id == "00u_bob"
        assert ident.email   == "b@x"

    def test_litellm_token_used_when_no_authorization(self, monkeypatch):
        monkeypatch.setattr("src.mcp_server.server._extract_bearer_claims",
                            lambda auth: {"sub": "00u_carol"} if "Bearer real" in auth else None)
        ident = _resolve_identity_from_headers(_H(x_litellm_user_token="real"))
        assert ident.user_id == "00u_carol"

    def test_dev_user_id_last_resort(self, monkeypatch):
        monkeypatch.setenv("DEV_USER_ID", "dev_user")
        ident = _resolve_identity_from_headers(_H())
        assert ident.user_id == "dev_user"
        assert ident.verified is False           # dev fallback must NOT be verified


class TestIdentityFlags:
    def test_is_delegated_true_for_m2m_actor(self):
        actor = next(iter(_M2M_ACTOR_IDS))
        ident = _resolve_identity_from_headers(_H(x_user_id=actor))
        assert ident.is_delegated is True

    def test_is_delegated_false_for_real_user(self):
        ident = _resolve_identity_from_headers(_H(x_user_id="00u_alice"))
        assert ident.is_delegated is False

    def test_is_delegated_false_when_jwt_sub_matches_m2m_actor(self, monkeypatch):
        """Belt-and-braces: an attacker who forged a JWT with sub=<m2m_actor_id>
        must NOT get is_delegated=True — that's only granted via x-user-id
        header (ALB-injected)."""
        actor = next(iter(_M2M_ACTOR_IDS))
        monkeypatch.setattr("src.mcp_server.server._extract_bearer_claims",
                            lambda *_: {"sub": actor})
        ident = _resolve_identity_from_headers(_H(authorization="Bearer x"))
        assert ident.is_delegated is False, (
            "M2M privilege must come from x-user-id, not JWT sub"
        )

    def test_agent_id_from_jwt_act_sub_when_no_header(self, monkeypatch):
        monkeypatch.setattr("src.mcp_server.server._extract_bearer_claims",
                            lambda *_: {"sub": "00u_alice",
                                        "act": {"sub": "agent-from-jwt"}})
        ident = _resolve_identity_from_headers(_H(authorization="Bearer x"))
        assert ident.agent_id == "agent-from-jwt"

    def test_alb_path_skips_bearer_extraction(self, monkeypatch):
        """ALB precedence + latency invariant: when x-user-id is present, the
        JWT extractor MUST NOT run. This is where the 5–50ms hot-path win
        comes from — if a future refactor reorders the resolver, this test
        catches the perf regression before it hits prod."""
        from unittest.mock import MagicMock
        from src.mcp_server import server

        fake = MagicMock(return_value={"sub": "should-not-be-used"})
        monkeypatch.setattr(server, "_extract_bearer_claims", fake)

        ident = server._resolve_identity_from_headers(_H(
            x_user_id="00u_alice",
            authorization="Bearer x.y.z",
        ))

        assert ident.user_id == "00u_alice"
        assert ident.verified is True
        fake.assert_not_called()

    def test_agent_id_from_verified_header_on_alb_path(self):
        """x-verified-agent-id is ALB-forwarded — only trusted when the ALB
        branch fires (x-user-id present). On raw Bearer requests it is
        ignored, otherwise a client could forge it by setting the header."""
        ident = _resolve_identity_from_headers(_H(
            x_user_id="00u_alice",
            x_verified_agent_id="agent-header",
        ))
        assert ident.agent_id == "agent-header"

    def test_verified_agent_id_header_wins_over_jwt_claims_on_bearer_path(self):
        """Bearer path: x-verified-agent-id (trusted upstream) takes precedence
        over JWT act.sub and cid."""
        headers = _H(authorization="Bearer eyJ...",
                     x_verified_agent_id="agent_from_header")
        with patch(
            "src.mcp_server.server._extract_bearer_claims",
            return_value={"sub": "00u_alice", "cid": "client_x",
                          "act": {"sub": "agent_from_jwt"}},
        ):
            ident = _resolve_identity_from_headers(headers)
        assert ident.agent_id     == "agent_from_header"
        assert ident.user_id      == "00u_alice"
        assert ident.verified     is True
        assert ident.is_delegated is False

    def test_bearer_path_falls_back_to_act_sub_when_no_header(self):
        """No x-verified-agent-id → use JWT act.sub (delegated auth)."""
        with patch(
            "src.mcp_server.server._extract_bearer_claims",
            return_value={"sub": "00u_alice",
                          "act": {"sub": "agent_from_jwt"},
                          "cid": "client_x"},
        ):
            ident = _resolve_identity_from_headers(_H(authorization="Bearer eyJ..."))
        assert ident.agent_id == "agent_from_jwt"

    def test_bearer_path_falls_back_to_cid_when_no_header_no_act(self):
        """No header, no act.sub → fall back to cid (pure M2M token)."""
        with patch(
            "src.mcp_server.server._extract_bearer_claims",
            return_value={"sub": "svc_account", "cid": "client_x"},
        ):
            ident = _resolve_identity_from_headers(_H(authorization="Bearer eyJ..."))
        assert ident.agent_id == "client_x"


class TestAccessTokenEmailFallback:
    """Tests for the new JWT claim shape: access token where sub is email,
    uid may be absent, and email claim is missing. This supports chat agent
    and other callers using access tokens. Goal: ensure is_employee is properly
    determined by extracting the email from sub."""

    def test_sub_as_email_okta_domain_resolved_to_uuid(self, monkeypatch):
        """Access token: sub is @okta.com email, uid missing, _resolve_email
        succeeds → user_id becomes UUID, email set for is_employee check."""
        monkeypatch.setattr(
            "src.mcp_server.server._extract_bearer_claims",
            lambda *_: {"sub": "alice@okta.com"}
        )
        monkeypatch.setattr(
            "src.mcp_server.server._resolve_email",
            lambda e: "00u_alice_uuid" if "@okta.com" in e else None
        )
        ident = _resolve_identity_from_headers(_H(authorization="Bearer x"))
        assert ident.user_id == "00u_alice_uuid", "Should resolve to UUID"
        assert ident.email == "alice@okta.com", "Email extracted for is_employee check"
        assert ident.verified is True

    def test_sub_as_email_okta_domain_resolve_fails_fallback_to_email(self, monkeypatch):
        """Access token: sub is @okta.com email, uid missing, _resolve_email
        returns None → keep email as user_id to avoid empty string regression.
        Email still set for is_employee check."""
        monkeypatch.setattr(
            "src.mcp_server.server._extract_bearer_claims",
            lambda *_: {"sub": "alice@okta.com"}
        )
        monkeypatch.setattr(
            "src.mcp_server.server._resolve_email",
            lambda e: None  # Resolution fails
        )
        ident = _resolve_identity_from_headers(_H(authorization="Bearer x"))
        assert ident.user_id == "alice@okta.com", "Fallback to email"
        assert ident.email == "alice@okta.com", "Email extracted for is_employee check"
        assert ident.user_id != "", "Must never produce empty string"

    def test_sub_as_email_external_domain_no_uid(self, monkeypatch):
        """Access token: sub is external email, uid missing → keep email as
        user_id. Email is set so is_employee check can run (will be false for
        non-@okta.com)."""
        monkeypatch.setattr(
            "src.mcp_server.server._extract_bearer_claims",
            lambda *_: {"sub": "partner@external.com"}
        )
        monkeypatch.setattr(
            "src.mcp_server.server._resolve_email",
            lambda e: None
        )
        ident = _resolve_identity_from_headers(_H(authorization="Bearer x"))
        assert ident.user_id == "partner@external.com"
        assert ident.email == "partner@external.com", "Email extracted for is_employee check"

    def test_sub_as_email_with_uid_claim_present(self, monkeypatch):
        """Access token: sub is email, uid claim is present → uid takes
        precedence (Okta canonical form), email still set for employee check."""
        monkeypatch.setattr(
            "src.mcp_server.server._extract_bearer_claims",
            lambda *_: {
                "sub": "bob@okta.com",
                "uid": "00u_bob_uuid",
                "email": ""
            }
        )
        ident = _resolve_identity_from_headers(_H(authorization="Bearer x"))
        assert ident.user_id == "00u_bob_uuid", "uid claim takes precedence"
        assert ident.email == "bob@okta.com", "Email extracted for is_employee check"

    def test_email_claim_present_overrides_sub(self, monkeypatch):
        """Normal ID token: both email and sub present → email claim wins,
        is_employee check uses that email."""
        monkeypatch.setattr(
            "src.mcp_server.server._extract_bearer_claims",
            lambda *_: {
                "sub": "00u_alice_id",
                "email": "alice@okta.com"
            }
        )
        ident = _resolve_identity_from_headers(_H(authorization="Bearer x"))
        assert ident.user_id == "00u_alice_id"
        assert ident.email == "alice@okta.com"

    def test_non_email_sub_no_fallback(self, monkeypatch):
        """Non-email sub (UUID format) with missing email → no fallback,
        no is_employee check possible (user is external)."""
        monkeypatch.setattr(
            "src.mcp_server.server._extract_bearer_claims",
            lambda *_: {"sub": "00u_charlie"}
        )
        ident = _resolve_identity_from_headers(_H(authorization="Bearer x"))
        assert ident.user_id == "00u_charlie"
        assert ident.email == "", "No email fallback for non-email sub"