"""Tests for M2M-authorized agent access (Gate 2 admission + Gate 3 skip).

Validates the M2M-via-agent flow:
  - _PRIVATE_INDICES is a list of full index names (not a comma-joined string)
  - _space_filter admits private + public + employee clauses when
    is_authorized_m2m_agent=True, regardless of is_employee / allowed_spaces
  - run() skips Gate 3 BatchCheck when agent_id is set AND _os_search reports
    is_authorized_m2m_agent=True — even for has_explicit_acl=True docs
  - Salesforce + GDrive results surface when the agent maps to their
    data_source_ids
  - Backward compat: non-M2M and no-agent paths still run Gate 3

  python -m pytest tests/test_m2m_agent_access.py -v
"""
from unittest.mock import MagicMock, patch

import pytest

from src.query.query_handler import (
    SOURCE_INDEX_MAP,
    _EMPLOYEE_INDICES,
    _PRIVATE_INDICES,
    QueryHandler,
    _space_filter,
)


# ───────────────────────────────────────────────────────────────────
# 1. _PRIVATE_INDICES constant — must be list[str], not str
# ───────────────────────────────────────────────────────────────────

class TestPrivateIndicesConstant:

    def test_is_list_not_string(self):
        """`","`.join would produce a str — terms filter requires a list."""
        assert isinstance(_PRIVATE_INDICES, list), (
            f"Expected list[str], got {type(_PRIVATE_INDICES).__name__}: "
            f"{_PRIVATE_INDICES!r}"
        )

    def test_contains_salesforce_and_gdrive_index_names(self):
        assert SOURCE_INDEX_MAP["salesforce"] in _PRIVATE_INDICES
        assert SOURCE_INDEX_MAP["gdrive"]     in _PRIVATE_INDICES

    def test_contains_index_names_not_source_slugs(self):
        """Values must be full index names ('knowledge-salesforce'),
        not source slugs ('salesforce') — _index field stores the former."""
        for idx in _PRIVATE_INDICES:
            assert idx.startswith("knowledge-"), (
                f"_PRIVATE_INDICES entry {idx!r} must be a full index name "
                f"(knowledge-*), not a source slug"
            )


# ───────────────────────────────────────────────────────────────────
# 2. _space_filter — M2M-authorized agent path admits all three clauses
# ───────────────────────────────────────────────────────────────────

class TestSpaceFilterM2MAgent:

    def test_builds_three_clauses(self):
        flt = _space_filter([], is_employee=False, is_authorized_m2m_agent=True)
        assert flt is not None
        assert flt["bool"]["minimum_should_match"] == 1
        assert len(flt["bool"]["should"]) == 3

    def test_private_clause_filters_on_index_for_salesforce_and_gdrive(self):
        """M2M private clause must match docs in knowledge-salesforce AND
        knowledge-gdrive via the _index field (not space_id, which is empty
        for those sources)."""
        flt = _space_filter([], is_employee=False, is_authorized_m2m_agent=True)
        should = flt["bool"]["should"]
        priv_clauses = [
            c for c in should
            if "_index" in c.get("terms", {})
            and SOURCE_INDEX_MAP["salesforce"] in c["terms"]["_index"]
        ]
        assert len(priv_clauses) == 1, (
            f"Expected one private clause covering salesforce; got: {should}"
        )
        assert SOURCE_INDEX_MAP["gdrive"] in priv_clauses[0]["terms"]["_index"]

    def test_employee_clause_present_even_when_is_employee_false(self):
        """M2M overrides the is_employee gate — employee bypass still fires."""
        flt = _space_filter([], is_employee=False, is_authorized_m2m_agent=True)
        should = flt["bool"]["should"]
        emp_clauses = [
            c for c in should
            if "_index" in c.get("terms", {})
            and set(_EMPLOYEE_INDICES) & set(c["terms"]["_index"])
        ]
        assert len(emp_clauses) == 1
        assert set(_EMPLOYEE_INDICES).issubset(set(emp_clauses[0]["terms"]["_index"]))

    def test_public_clause_present(self):
        flt = _space_filter([], is_employee=False, is_authorized_m2m_agent=True)
        should = flt["bool"]["should"]
        pub_clauses = [
            c for c in should
            if "_index" in c.get("terms", {})
            and SOURCE_INDEX_MAP["public-okta"] in c["terms"]["_index"]
        ]
        assert len(pub_clauses) == 1

    def test_ignores_is_employee_and_allowed_spaces_inputs(self):
        """M2M agent path produces same 3-clause shape regardless of the
        is_employee flag or allowed_spaces list — agent context wins."""
        a = _space_filter([], is_employee=False, is_authorized_m2m_agent=True)
        b = _space_filter(["space:foo", "space:bar"], is_employee=True,
                          is_authorized_m2m_agent=True)
        assert len(a["bool"]["should"]) == 3
        assert len(b["bool"]["should"]) == 3


# ───────────────────────────────────────────────────────────────────
# 3. _space_filter — Non-M2M paths must behave exactly as before
# ───────────────────────────────────────────────────────────────────

class TestSpaceFilterNonM2MBackwardCompat:

    def test_employee_with_grants_uses_space_id_for_private(self):
        """Standard employee path: private clause filters on `space_id`
        (NOT `_index`) — unchanged from pre-M2M behavior."""
        flt = _space_filter(["space:eng-confluence"], is_employee=True,
                            is_authorized_m2m_agent=False)
        should = flt["bool"]["should"]
        priv = [c for c in should if "space_id" in c.get("terms", {})]
        assert len(priv) == 1
        assert priv[0]["terms"]["space_id"] == ["space:eng-confluence"]

    def test_external_no_grants_returns_public_only(self):
        """Anonymous/external fallback: only public_clause survives."""
        flt = _space_filter([], is_employee=False, is_authorized_m2m_agent=False)
        assert flt is not None
        clauses = flt["bool"]["should"] if "bool" in flt else [flt]
        for c in clauses:
            indices = c.get("terms", {}).get("_index", [])
            # No private (salesforce/gdrive) or employee (confluence) leak
            assert SOURCE_INDEX_MAP["salesforce"] not in indices
            assert SOURCE_INDEX_MAP["confluence"] not in indices
            # No space_id clause without grants
            assert "space_id" not in c.get("terms", {})

    def test_employee_no_grants_gets_employee_plus_public_only(self):
        """Employee without FGA grants: employee + public, no private clause."""
        flt = _space_filter([], is_employee=True, is_authorized_m2m_agent=False)
        clauses = flt["bool"]["should"] if "bool" in flt else [flt]
        # No private clause built (allowed_spaces empty)
        for c in clauses:
            assert "space_id" not in c.get("terms", {})
            # No salesforce/gdrive admitted (those need allowed_spaces OR M2M)
            indices = c.get("terms", {}).get("_index", [])
            assert SOURCE_INDEX_MAP["salesforce"] not in indices
            assert SOURCE_INDEX_MAP["gdrive"]     not in indices


# ───────────────────────────────────────────────────────────────────
# 4. run() integration — Gate 3 skip behavior, _os_search mocked
# ───────────────────────────────────────────────────────────────────

def _make_hit(doc_id: str, source_system: str, data_source_id: str,
              has_explicit_acl: bool = False) -> dict:
    """Synthetic OS hit matching the live indexed schema."""
    return {
        "_id":    doc_id,
        "_index": SOURCE_INDEX_MAP[source_system],
        "_score": 0.95,
        "_source": {
            "chunk_id":         f"chunk-{doc_id}",
            "chunk_text":       f"Content from {source_system} {doc_id}",
            "source_tags":      [data_source_id],
            "has_explicit_acl": has_explicit_acl,
            "classification":   "INTERNAL",
            "fga_object_id":    f"doc:{doc_id}",
            "metadata": {
                "source_system":  source_system,
                "document_title": f"Doc {doc_id}",
            },
        },
        "_explanation": {},
    }


@pytest.fixture
def handler(monkeypatch):
    """QueryHandler with all external I/O stubbed. Patches persist for the
    lifetime of the test — a previous version scoped them to a `with` block
    around __init__, but _embed is only called inside run(), so the real
    Bedrock client was being hit at query time."""
    monkeypatch.setenv("OPENSEARCH_ENDPOINT",    "https://stub")
    monkeypatch.setenv("AUTH0_FGA_STORE_ID",     "stub")
    monkeypatch.setenv("AUTH0_FGA_CLIENT_ID",    "stub")
    monkeypatch.setenv("AUTH0_FGA_CLIENT_SECRET","stub")
    monkeypatch.setenv("PRIVATE_INDICES",        "knowledge-salesforce,knowledge-gdrive")
    monkeypatch.setenv("EMPLOYEE_INDICES",       "knowledge-confluence,knowledge-servicenow")
    monkeypatch.setenv("MIN_KNN_SCORE",       "0")       # ← disable ann-floor filter
    monkeypatch.setenv("SEARCH_EXPLAIN",      "false")   # ← belt-and-braces (skips block too)

    # Neutralize every AWS-touching helper BEFORE constructing the handler
    # and keep them neutralized for the whole test.
    monkeypatch.setattr("src.query.query_handler._os_client", MagicMock())
    monkeypatch.setattr("src.query.query_handler._embed",
                        MagicMock(return_value=[0.0] * 1024))
    monkeypatch.setattr("src.query.query_handler._PRIVATE_INDICES",
                    ["knowledge-salesforce", "knowledge-gdrive"])

    h = QueryHandler()
    h.space_cache        = MagicMock(get_allowed_spaces=MagicMock(return_value=[]))
    h.agent_config_cache = MagicMock()
    h.agent_config_cache.get.return_value = [
        {"source": "salesforce", "data_source_id": "ds-sf-1"},
        {"source": "gdrive",     "data_source_id": "ds-gd-1"},
    ]
    h.collection_resolver = MagicMock(get=MagicMock(return_value=[]))
    h.kg_manager          = MagicMock(expand_query=MagicMock(side_effect=lambda q, **_: q))
    h._write_audit        = MagicMock()
    h._batch_check_fga    = MagicMock(return_value={})

    hits = [
        _make_hit("d1", "salesforce", "ds-sf-1", has_explicit_acl=True),
        _make_hit("d2", "gdrive",     "ds-gd-1", has_explicit_acl=True),
    ]
    h._os_search = MagicMock(return_value=(hits, "query"))
    return h


# Note: agent_cfg entries deliberately OMIT `access_model` so the
# access-model gate in run() is skipped (agent_access_models is empty).
# This keeps these tests focused on the Gate 3 skip behavior; the access-
# model gate has its own UUID-vs-slug issue tracked separately.

class TestRunSkipsGate3ForM2MAgent:
    """When is_delegated=True AND agent_id is set, the M2M-with-agent branch
    is taken: trust the agent's data_source_ids terms filter and skip Gate 3."""

    def test_batch_check_fga_not_called(self, handler):
        handler.run(
            user_id="langgraph_m2m_agent",
            query_text="anything",
            agent_id="hr_agent",
            is_delegated=True,                       # ← new authoritative flag
        )
        handler._batch_check_fga.assert_not_called()

    def test_salesforce_and_gdrive_both_surface_in_response(self, handler):
        resp = handler.run(user_id="langgraph_m2m_agent", query_text="anything",
                        agent_id="hr_agent", is_delegated=True)
        systems = {r.source_system for r in resp.results}
        assert systems == {"salesforce", "gdrive"}

    def test_agent_source_tags_passed_to_os_search(self, handler):
        handler.run(
            user_id="langgraph_m2m_agent",
            query_text="anything",
            agent_id="hr_agent",
            is_delegated=True,
        )
        # _os_search is called positionally:
        #   (query_text, embedding, k, source_systems, allowed_spaces,
        #    agent_source_tags, ...)  ← index 5
        # Use inspect.signature to stay robust against argument order changes.
        import inspect
        sig = inspect.signature(handler._os_search._mock_wraps
                                or QueryHandler._os_search)
        bound = sig.bind_partial(handler, *handler._os_search.call_args.args,
                                 **handler._os_search.call_args.kwargs)
        bound.apply_defaults()
        assert set(bound.arguments["agent_source_tags"]) == {"ds-sf-1", "ds-gd-1"}
        assert bound.arguments.get("is_authorized_m2m_agent") is True


# ───────────────────────────────────────────────────────────────────
# 5. Backward-compat: non-M2M and no-agent paths still run Gate 3
# ───────────────────────────────────────────────────────────────────

class TestRunRunsGate3OnNonM2MPaths:
    """Real users (is_delegated=False) always go through Gate 3 for any doc
    with has_explicit_acl=True — even when they carry an agent_id, even when
    they have a row in mcp_access_rules (the deleted _has_mcp_access path)."""

    def test_non_m2m_caller_with_agent_runs_gate3(self, handler):
        handler._batch_check_fga.return_value = {"doc:sf-1": True, "doc:gd-1": True}
        handler.run(
            user_id="00u_alice",
            query_text="anything",
            agent_id="hr_agent",
            is_delegated=False,                      # ← real user
        )
        handler._batch_check_fga.assert_called_once()

    def test_no_agent_id_runs_gate3_even_when_m2m_true(self, handler):
        """is_delegated=True alone does NOT skip Gate 3 — the skip requires
        BOTH the M2M flag AND an admin-configured agent scope."""
        handler._batch_check_fga.return_value = {"doc:sf-1": True, "doc:gd-1": True}
        handler.run(
            user_id="langgraph_m2m_agent",
            query_text="anything",
            agent_id=None,                           # ← no agent → Gate 3 runs
            is_delegated=True,
        )
        handler._batch_check_fga.assert_called_once()

    def test_non_m2m_caller_denied_doc_dropped_by_gate3(self, handler):
        handler._batch_check_fga.return_value = {"doc:d1": False, "doc:d2": True}
        resp = handler.run(
            user_id="00u_alice",
            query_text="anything",
            agent_id="hr_agent",
            is_delegated=False,
        )
        ids = {r.doc_id for r in resp.results}
        assert ids == {"d2"}
        assert resp.fga_filtered_count == 1


class TestSpaceFilterRequiresAgent:
    """Regression: is_delegated=True WITHOUT agent_id must NOT widen the
    space filter. Prior to the is_authorized_m2m_agent = bool(is_delegated
    and agent_id) fix, an M2M caller without agent got employee+private
    indices opened up, then Gate 3 denied everything (net zero) — but the
    two decisions were misaligned. This locks them together."""

    def test_m2m_without_agent_uses_normal_space_filter(self, handler):
        handler.run(user_id="langgraph_m2m_agent", query_text="x",
                    agent_id=None, is_delegated=True)
        # The value passed to _os_search's is_authorized_m2m_agent param
        args = handler._os_search.call_args.args
        # positional index depends on signature — use inspect.bind
        import inspect
        sig = inspect.signature(QueryHandler._os_search)
        bound = sig.bind(handler, *args, **handler._os_search.call_args.kwargs)
        bound.apply_defaults()
        assert bound.arguments["is_authorized_m2m_agent"] is False

    def test_real_user_with_agent_never_gets_m2m_exception(self, handler):
        handler.run(user_id="00u_alice", query_text="x",
                    agent_id="hr_agent", is_delegated=False)
        import inspect
        sig = inspect.signature(QueryHandler._os_search)
        bound = sig.bind(handler, *handler._os_search.call_args.args,
                                    **handler._os_search.call_args.kwargs)
        bound.apply_defaults()
        assert bound.arguments["is_authorized_m2m_agent"] is False