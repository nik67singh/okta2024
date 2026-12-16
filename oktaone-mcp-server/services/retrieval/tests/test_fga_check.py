"""FGA (Gate 3) coverage.

Every result the retrieval pipeline returns for a real user passes through
_batch_check_fga → OpenFGA BatchCheck. These tests lock the invariants:

  * Docs the user is NOT allowed to see are dropped from the response.
  * A missing FGA answer (network error, timeout, unknown object) fails
    CLOSED — the doc is dropped, not silently allowed.
  * The M2M-with-agent path SKIPS Gate 3 (already covered in
    test_m2m_agent_access.py — mirrored here as a regression sanity check).
  * fga_object_id is what BatchCheck is keyed on — not doc_id, not chunk_id.
  * BatchCheck request shape (user id, relation, object list) matches the
    OpenFGA authorization model.
"""

from unittest.mock import MagicMock, patch
import pytest

from src.query.query_handler import QueryHandler


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_hit(doc_id: str, source_system: str = "confluence",
              data_source_id: str = "ds-1",
              fga_object_id: str | None = None,
              has_explicit_acl: bool = True) -> dict:
    """Minimal hit shape that survives the QueryResult builder + kNN floor."""
    return {
        "_id":    doc_id,
        "_index": f"knowledge-{source_system}",
        "_score": 0.9,
        "_source": {
            "chunk_id":       f"{doc_id}#0",
            "chunk_text":     "content",
            "source_system":  source_system,
            "source_tags":    [data_source_id],
            "fga_object_id":  fga_object_id or f"doc:{doc_id}",
            "has_explicit_acl": has_explicit_acl,
            "classification": "PUBLIC",
            "metadata": {
                "source_system":    source_system,
                "document_title":   f"Doc {doc_id}",
                "source_modified_at": "2026-01-01T00:00:00Z",
            },
        },
        "_explanation": {"details": [{"description": "knn", "value": 0.9}]},
    }


@pytest.fixture
def handler(monkeypatch):
    """QueryHandler with all IO stubbed. FGA is left un-mocked at the
    module level — individual tests wire _batch_check_fga per scenario
    so we can assert on both inputs (what got sent to OpenFGA) and
    outputs (which docs survived)."""
    monkeypatch.setenv("MIN_KNN_SCORE",       "0")
    monkeypatch.setenv("SEARCH_EXPLAIN",      "false")
    monkeypatch.setenv("OPENSEARCH_ENDPOINT", "https://stub")
    monkeypatch.setattr("src.query.query_handler._os_client", lambda: MagicMock())
    monkeypatch.setattr("src.query.query_handler.QueryHandler._write_audit",
                        lambda self, *a, **kw: None)

    h = QueryHandler()
    h.agent_config_cache = MagicMock()
    h.agent_config_cache.get.return_value = None
    h.space_cache = MagicMock()
    h.space_cache.get_allowed_spaces.return_value = []
    return h


# ---------------------------------------------------------------------------
# Gate 3 basic behavior
# ---------------------------------------------------------------------------

class TestGate3Filtering:
    """Real user path: Gate 3 must run and filter results by BatchCheck."""

    def test_denied_doc_dropped_from_response(self, handler):
        hits = [_make_hit("d1"), _make_hit("d2")]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        handler._batch_check_fga = MagicMock(
            return_value={"doc:d1": False, "doc:d2": True}
        )
        with patch("src.query.query_handler._embed", return_value=[0.0]):
            resp = handler.run(user_id="00u_alice", query_text="x")

        ids = {r.doc_id for r in resp.results}
        assert ids == {"d2"}, "denied doc must be dropped"
        assert resp.fga_filtered_count == 1

    def test_all_denied_returns_empty(self, handler):
        hits = [_make_hit("d1"), _make_hit("d2")]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        handler._batch_check_fga = MagicMock(
            return_value={"doc:d1": False, "doc:d2": False}
        )
        with patch("src.query.query_handler._embed", return_value=[0.0]):
            resp = handler.run(user_id="00u_alice", query_text="x")

        assert resp.results == []
        assert resp.fga_filtered_count == 2

    def test_all_allowed_returns_all(self, handler):
        hits = [_make_hit("d1"), _make_hit("d2")]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        handler._batch_check_fga = MagicMock(
            return_value={"doc:d1": True, "doc:d2": True}
        )
        with patch("src.query.query_handler._embed", return_value=[0.0]):
            resp = handler.run(user_id="00u_alice", query_text="x")

        assert {r.doc_id for r in resp.results} == {"d1", "d2"}
        assert resp.fga_filtered_count == 0


# ---------------------------------------------------------------------------
# Fail-closed semantics
# ---------------------------------------------------------------------------

class TestGate3FailsClosed:
    """The single most important FGA property: unknown = deny."""

    def test_object_not_in_batch_response_is_denied(self, handler):
        """OpenFGA returned an answer for d1 but not d2 (e.g., unknown
        object type). d2 must be dropped, not silently kept."""
        hits = [_make_hit("d1"), _make_hit("d2")]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        handler._batch_check_fga = MagicMock(
            return_value={"doc:d1": True}   # ← d2 missing
        )
        with patch("src.query.query_handler._embed", return_value=[0.0]):
            resp = handler.run(user_id="00u_alice", query_text="x")

        ids = {r.doc_id for r in resp.results}
        assert ids == {"d1"}, "missing FGA answer must default-deny"

    def test_batch_check_exception_denies_all(self, handler):
        """OpenFGA transport error mid-request must not leak results."""
        hits = [_make_hit("d1"), _make_hit("d2")]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        handler._batch_check_fga = MagicMock(
            side_effect=RuntimeError("OpenFGA down")
        )
        with patch("src.query.query_handler._embed", return_value=[0.0]):
            resp = handler.run(user_id="00u_alice", query_text="x")

        assert resp.results == [], "FGA infra failure must fail-closed"

    def test_none_response_denies_all(self, handler):
        """Some clients return None instead of {} on error — same rule."""
        hits = [_make_hit("d1")]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        handler._batch_check_fga = MagicMock(return_value=None)
        with patch("src.query.query_handler._embed", return_value=[0.0]):
            resp = handler.run(user_id="00u_alice", query_text="x")
        assert resp.results == []


# ---------------------------------------------------------------------------
# Gate 3 keying
# ---------------------------------------------------------------------------

class TestGate3Keying:
    """Regression: Gate 3 must key on fga_object_id, not doc_id or chunk_id.
    A prior refactor accidentally keyed on doc_id, which silently allowed
    every doc whose fga_object_id != doc_id (e.g., 'doc:sf-1' vs 'd1')."""

    def test_fga_object_id_used_as_lookup_key(self, handler):
        hits = [
            _make_hit("d1", fga_object_id="doc:custom-1"),
            _make_hit("d2", fga_object_id="doc:custom-2"),
        ]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        handler._batch_check_fga = MagicMock(
            return_value={"doc:custom-1": True, "doc:custom-2": False}
        )
        with patch("src.query.query_handler._embed", return_value=[0.0]):
            resp = handler.run(user_id="00u_alice", query_text="x")

        # If Gate 3 keyed on doc_id, both would be denied (no d1/d2 keys
        # in the response) → empty results. That's the regression signal.
        assert {r.doc_id for r in resp.results} == {"d1"}

    def test_batch_check_called_with_fga_object_ids(self, handler):
        """Sanity: what we sent TO OpenFGA is the fga_object_id list."""
        hits = [
            _make_hit("d1", fga_object_id="doc:custom-1"),
            _make_hit("d2", fga_object_id="doc:custom-2"),
        ]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        handler._batch_check_fga = MagicMock(
            return_value={"doc:custom-1": True, "doc:custom-2": True}
        )
        with patch("src.query.query_handler._embed", return_value=[0.0]):
            handler.run(user_id="00u_alice", query_text="x")

        # First positional arg is typically the user, second the object list —
        # adjust indices to your actual _batch_check_fga signature.
        args, kwargs = handler._batch_check_fga.call_args
        # Pull the object list wherever your impl puts it:
        sent = kwargs.get("object_ids") or (args[1] if len(args) > 1 else None)
        assert set(sent) == {"doc:custom-1", "doc:custom-2"}


# ---------------------------------------------------------------------------
# Gate 3 caller identity
# ---------------------------------------------------------------------------

class TestGate3CallerIdentity:
    """Gate 3 must ask OpenFGA about the *real user*, never the M2M actor
    or the agent_id. A bug here would let an M2M caller inherit whatever
    permissions the actor_id happens to have in FGA (usually none — but
    'usually' is not a security guarantee)."""

    def test_user_id_forwarded_to_batch_check(self, handler):
        hits = [_make_hit("d1")]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        handler._batch_check_fga = MagicMock(return_value={"doc:d1": True})
        with patch("src.query.query_handler._embed", return_value=[0.0]):
            handler.run(user_id="00u_alice", query_text="x")

        args, kwargs = handler._batch_check_fga.call_args
        # First positional or 'user_id' kwarg — adjust to your signature
        sent_user = kwargs.get("user_id") or args[0]
        assert sent_user == "00u_alice"

    def test_agent_id_does_not_replace_user_id_in_gate3(self, handler):
        """When a real user passes agent_id, Gate 3 still asks about the
        user — agent_id only narrows source_systems, it never becomes
        the FGA subject."""
        handler.agent_config_cache.get.return_value = [
            {"source": "confluence", "scope": "internal",
             "data_source_id": "ds-1"}
        ]
        hits = [_make_hit("d1")]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        handler._batch_check_fga = MagicMock(return_value={"doc:d1": True})
        with patch("src.query.query_handler._embed", return_value=[0.0]):
            handler.run(user_id="00u_alice", query_text="x",
                        agent_id="hr_agent")

        args, kwargs = handler._batch_check_fga.call_args
        sent_user = kwargs.get("user_id") or args[0]
        assert sent_user == "00u_alice", \
            "Gate 3 must ask about the user, never the agent"


# ---------------------------------------------------------------------------
# M2M skip regression
# ---------------------------------------------------------------------------

class TestGate3SkippedForAuthorizedM2M:
    """Mirrors test_m2m_agent_access.py — kept here so anyone reading
    the FGA test file sees the ONE exception to Gate 3."""

    def test_m2m_with_agent_skips_batch_check(self, handler):
        handler.agent_config_cache.get.return_value = [
            {"source": "salesforce", "scope": "internal",
             "data_source_id": "ds-sf-1"}
        ]
        hits = [_make_hit("d1", source_system="salesforce",
                          data_source_id="ds-sf-1")]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        handler._batch_check_fga = MagicMock(return_value={})
        with patch("src.query.query_handler._embed", return_value=[0.0]):
            resp = handler.run(user_id="langgraph_m2m_agent",
                               query_text="x",
                               agent_id="hr_agent",
                               is_delegated=True)

        assert {r.doc_id for r in resp.results} == {"d1"}
        handler._batch_check_fga.assert_not_called()

    def test_m2m_without_agent_still_runs_gate3(self, handler):
        """Belt-and-braces: is_delegated=True alone must NOT skip Gate 3.
        The invariant is is_authorized_m2m_agent = bool(is_delegated
        AND agent_id) — both required."""
        hits = [_make_hit("d1")]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        # M2M actor has no FGA tuples → BatchCheck denies everything
        handler._batch_check_fga = MagicMock(return_value={"doc:d1": False})
        with patch("src.query.query_handler._embed", return_value=[0.0]):
            resp = handler.run(user_id="langgraph_m2m_agent",
                               query_text="x",
                               agent_id=None,
                               is_delegated=True)

        assert resp.results == []
        handler._batch_check_fga.assert_called_once()


# ---------------------------------------------------------------------------
# BatchCheck request shape (contract with OpenFGA authorization model)
# ---------------------------------------------------------------------------

class TestBatchCheckRequestShape:
    """These tests protect the contract between us and the FGA model.
    If the relation name changes or the user prefix drifts, retrieval
    silently returns zero results across the board. Lock the wire format."""

    def test_relation_is_can_read(self):
        """The FGA relation is a hardcoded string literal in _async_batch_check.
        Changing it silently breaks retrieval for every real user (BatchCheck
        returns all-deny against a non-existent relation). Lock the constant
        at the source level — coordinate with the OpenFGA authorization model
        before touching this."""
        import inspect
        from src.query import query_handler
        src = inspect.getsource(query_handler.QueryHandler._async_batch_check)
        assert 'relation="can_read"' in src or "relation='can_read'" in src, (
            "FGA relation constant drifted in _async_batch_check — "
            "coordinate with the OpenFGA model before changing"
        )

    def test_user_prefix_is_user(self):
        """Same locking pattern for the 'user:' subject prefix. OpenFGA
        subjects are typed — a missing 'user:' prefix makes every check
        silently return not-found (= deny)."""
        import inspect
        from src.query import query_handler
        src = inspect.getsource(query_handler.QueryHandler._async_batch_check)
        assert 'f"user:{user_id}"' in src or "'user:' + user_id" in src, (
            "FGA subject prefix drifted — OpenFGA needs typed 'user:<id>' form"
        )


# ---------------------------------------------------------------------------
# has_explicit_acl short-circuit (if your pipeline uses it)
# ---------------------------------------------------------------------------

class TestExplicitAclShortCircuit:
    """Some docs (public knowledge, marketing pages) have
    has_explicit_acl=False and should bypass Gate 3 as PUBLIC.
    Remove this class if your pipeline doesn't implement the shortcut."""

    def test_public_doc_bypasses_fga(self, handler):
        hits = [_make_hit("d1", has_explicit_acl=False)]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        handler._batch_check_fga = MagicMock(return_value={})   # never asked

        with patch("src.query.query_handler._embed", return_value=[0.0]):
            resp = handler.run(user_id="00u_alice", query_text="x")

        assert {r.doc_id for r in resp.results} == {"d1"}
        # If Gate 3 is called with an empty list, that's fine; if it's
        # not called at all, even better. Loosen if needed:
        if handler._batch_check_fga.called:
            args, kwargs = handler._batch_check_fga.call_args
            obj_list = kwargs.get("object_ids") or args[1]
            assert obj_list == [], "public doc must not be sent to FGA"

    def test_mixed_public_and_private_only_asks_fga_for_private(self, handler):
        hits = [
            _make_hit("d1", has_explicit_acl=False),   # public
            _make_hit("d2", has_explicit_acl=True),    # private
        ]
        handler._os_search = MagicMock(return_value=(hits, "q"))
        handler._batch_check_fga = MagicMock(return_value={"doc:d2": True})
        with patch("src.query.query_handler._embed", return_value=[0.0]):
            resp = handler.run(user_id="00u_alice", query_text="x")

        assert {r.doc_id for r in resp.results} == {"d1", "d2"}
        args, kwargs = handler._batch_check_fga.call_args
        obj_list = kwargs.get("object_ids") or args[1]
        assert set(obj_list) == {"doc:d2"}