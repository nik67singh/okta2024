"""check_tool_scope() validates the JWT's scp/scope claim against
TOOL_REQUIRED_SCOPE. Missing/None claims → no-op (ALB/M2M paths).
Wrong scope → ValueError."""

import pytest
from src.mcp_server.access import check_tool_scope, TOOL_REQUIRED_SCOPE

_TOOL = "search_knowledge_base"
_REQ  = TOOL_REQUIRED_SCOPE[_TOOL]        # "rag:search"


@pytest.fixture(autouse=True)
def _enable_scope_check(monkeypatch):
    """check_tool_scope() is feature-flagged off by default (warn-only rollout).
    These tests validate the *enforcing* behavior — flip the flag on."""
    monkeypatch.setenv("ENABLE_SCOPE_CHECK", "true")


class TestCheckToolScope:
    def test_none_claims_is_noop(self):
        check_tool_scope(_TOOL, None)                       # ALB path

    def test_missing_scp_claim_denied(self):
        with pytest.raises(ValueError, match="scope"):
            check_tool_scope(_TOOL, {"sub": "alice"})

    def test_correct_scope_allowed(self):
        check_tool_scope(_TOOL, {"scp": [_REQ]})

    def test_scope_string_form_also_accepted(self):
        check_tool_scope(_TOOL, {"scope": f"foo {_REQ} bar"})

    def test_wrong_scope_denied(self):
        with pytest.raises(ValueError):
            check_tool_scope(_TOOL, {"scp": ["some:other:scope"]})

    def test_unregistered_tool_is_noop(self):
        check_tool_scope("__no_such_tool__", {"scp": ["anything"]})


class TestScopeCheckFeatureFlag:
    """Lock the flag-off default so the rollout state is explicit."""

    def test_disabled_by_default(self, monkeypatch):
        monkeypatch.delenv("ENABLE_SCOPE_CHECK", raising=False)
        # No exception even with clearly-wrong scope
        check_tool_scope(_TOOL, {"scp": ["wrong"]})

    def test_disabled_when_flag_not_true(self, monkeypatch):
        monkeypatch.setenv("ENABLE_SCOPE_CHECK", "false")
        check_tool_scope(_TOOL, {"scp": ["wrong"]})