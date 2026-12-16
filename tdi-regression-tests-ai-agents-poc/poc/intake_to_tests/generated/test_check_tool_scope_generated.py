"""Generated from intake 'mcp-tool-scope' by /test-from-intake.

Tests the real check_tool_scope() in oktaone-mcp-server/services/retrieval.
Run ONLY with the command in poc/intake_to_tests/README.md (from the
retrieval service directory). Edits are overwritten by the next run.
"""
import re
from pathlib import Path

import pytest

from src.mcp_server import access
from src.mcp_server.access import check_tool_scope

# Expected policy, copied from the intake (NOT from TOOL_REQUIRED_SCOPE),
# so a wrong entry in the implementation's policy dict makes a test fail.
EXPECTED_TOOL_SCOPES = {
    "search_knowledge_base": "rag:search",
    "list_sources": "rag:search",
    "ask_rag_agent": "rag:search",
    "ask_rag_agent_streaming": "rag:search",
    "get_answer_sources": "rag:audit",
    "write_document": "rag:write",
    "flush_cache": "rag:admin",
    "fga_check": "rag:admin",
    "fga_list_tuples": "rag:admin",
    "list_recent_queries": "rag:audit",
    "ingestion_stats": "rag:admin",
    "list_user_prompts": "rag:search",
    "save_user_prompt": "rag:search",
    "delete_user_prompt": "rag:search",
}
RAG_SCOPES = ["rag:search", "rag:audit", "rag:write", "rag:admin"]

ALLOWED_CASES = list(EXPECTED_TOOL_SCOPES.items())
WRONG_SCOPE_CASES = [
    (tool, required, other)
    for tool, required in EXPECTED_TOOL_SCOPES.items()
    for other in RAG_SCOPES
    if other != required
]


def denied(tool, required, *extra):
    """Expect a ValueError whose message names the tool, then the required scope."""
    parts = [tool, required, *extra]
    pattern = ".*".join(re.escape(p) for p in parts)
    return pytest.raises(ValueError, match=pattern)


@pytest.fixture(autouse=True)
def scope_check_on(monkeypatch):
    """Enforcement on for every test; flag tests override it. monkeypatch restores it afterwards."""
    monkeypatch.setenv("ENABLE_SCOPE_CHECK", "true")


def test_imports_selected_source_file(request):
    """Guard: the 'src' package really is the selected retrieval service checkout."""
    assert request.config.inipath is not None, "run with the documented command (-c pyproject.toml)"
    expected = request.config.inipath.parent / "src/mcp_server/access.py"
    assert Path(access.__file__).resolve() == expected.resolve()


# REQ-01: the exact required scope in the scp list is allowed.
@pytest.mark.parametrize(
    "tool, required",
    ALLOWED_CASES,
    ids=[f"REQ-01-{tool}" for tool, _ in ALLOWED_CASES],
)
def test_req01_required_scope_in_scp_is_allowed(tool, required):
    assert check_tool_scope(tool, {"scp": [required]}) is None


# REQ-02: any other rag scope is denied, and the error names the tool and required scope.
@pytest.mark.parametrize(
    "tool, required, other",
    WRONG_SCOPE_CASES,
    ids=[f"REQ-02-{tool}-with-{other}" for tool, _, other in WRONG_SCOPE_CASES],
)
def test_req02_other_rag_scope_is_denied(tool, required, other):
    with denied(tool, required):
        check_tool_scope(tool, {"scp": [other]})


# REQ-03: the required scope in the space-separated 'scope' string is allowed.
@pytest.mark.parametrize(
    "tool, required",
    ALLOWED_CASES,
    ids=[f"REQ-03-{tool}" for tool, _ in ALLOWED_CASES],
)
def test_req03_required_scope_in_scope_string_is_allowed(tool, required):
    assert check_tool_scope(tool, {"scope": f"openid {required} profile"}) is None


# REQ-04: scopes from scp and scope are combined.
@pytest.mark.parametrize(
    "claims",
    [
        {"scp": ["rag:admin"], "scope": "rag:search"},
        {"scp": ["rag:search"], "scope": "rag:admin"},
    ],
    ids=["REQ-04-required-only-in-scp", "REQ-04-required-only-in-scope-string"],
)
def test_req04_scp_and_scope_are_combined(claims):
    assert check_tool_scope("flush_cache", claims) is None


# REQ-05: only an exact, case-sensitive match counts.
@pytest.mark.parametrize(
    "lookalike",
    ["rag:search-extra", "rag:searc", "RAG:SEARCH"],
    ids=["REQ-05-suffix", "REQ-05-truncated", "REQ-05-uppercase"],
)
def test_req05_lookalike_scope_is_denied(lookalike):
    with denied("search_knowledge_base", "rag:search"):
        check_tool_scope("search_knowledge_base", {"scp": [lookalike]})


# REQ-06: scp as a plain string (not a list) is ignored.
def test_req06_scp_as_string_is_ignored():
    with denied("search_knowledge_base", "rag:search"):
        check_tool_scope("search_knowledge_base", {"scp": "rag:search"})


# REQ-07: no scope claims at all -> denied, and the message says the token has none.
def test_req07_no_scope_claims_message_says_none():
    with denied("flush_cache", "rag:admin", "none"):
        check_tool_scope("flush_cache", {"sub": "alice"})


# REQ-08: the enable flag is case-insensitive.
@pytest.mark.parametrize("flag", ["TRUE", "True"], ids=["REQ-08-TRUE", "REQ-08-True"])
def test_req08_flag_is_case_insensitive(monkeypatch, flag):
    monkeypatch.setenv("ENABLE_SCOPE_CHECK", flag)
    with denied("flush_cache", "rag:admin"):
        check_tool_scope("flush_cache", {"scp": ["rag:search"]})


# REQ-09: only the word 'true' enables enforcement; other values leave it off.
@pytest.mark.parametrize(
    "flag",
    [" true", "1", "yes"],
    ids=["REQ-09-leading-space", "REQ-09-one", "REQ-09-yes"],
)
def test_req09_other_flag_values_leave_enforcement_off(monkeypatch, flag):
    monkeypatch.setenv("ENABLE_SCOPE_CHECK", flag)
    assert check_tool_scope("flush_cache", {"scp": ["rag:search"]}) is None
