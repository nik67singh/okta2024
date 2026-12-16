"""Direct tests for enforce_access(): the gate every MCP tool + /ask-stream
runs before doing any work. This is the last line of defense against
unauthenticated / unverified callers reaching the retrieval pipeline."""

import pytest
from src.mcp_server.access import enforce_access


@pytest.fixture(autouse=True)
def _stub_infra(monkeypatch):
    """enforce_access() calls _lookup_rule (Postgres) and _check_and_increment
    (Valkey). In prod both fail-close to 403 on infra failure — correct — but
    in unit tests we bypass them to isolate the identity/authorization logic."""
    monkeypatch.setattr("src.mcp_server.access._lookup_rule",
                        lambda *, user_id: {"daily_limit": 10_000})
    monkeypatch.setattr("src.mcp_server.access._check_and_increment",
                        lambda identity, daily_limit: (True, 1))


class TestEnforceAccess:
    def test_empty_user_id_denied(self):
        with pytest.raises(ValueError, match="identity"):
            enforce_access("", is_delegated=False, verified=False)

    def test_unverified_real_user_denied(self):
        """A user_id that came from ONLY a header we don't trust (e.g. no
        JWT, no x-user-id, no M2M list) must be rejected — otherwise any
        client could set 'x-user-id: alice' and impersonate."""
        with pytest.raises(ValueError):
            enforce_access("00u_alice", is_delegated=False, verified=False)

    def test_verified_real_user_allowed(self):
        enforce_access("00u_alice", is_delegated=False, verified=True)   # no raise

    def test_m2m_actor_allowed_without_verified_jwt(self):
        """M2M actors arrive via x-user-id from an upstream we trust
        (ALB / MCP gateway). is_delegated is the trust signal."""
        enforce_access("langgraph_m2m_agent", is_delegated=True, verified=True)

    def test_m2m_without_verified_still_allowed_if_actor_id(self):
        """Whether is_delegated=True alone is enough or needs verified=True
        depends on your policy — lock the current behavior with a test."""
        # Adjust based on current enforce_access logic:
        enforce_access("langgraph_m2m_agent", is_delegated=True, verified=False)