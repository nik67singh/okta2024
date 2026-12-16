"""Duplicate-chunk regression coverage for the retrieval pipeline.

These tests encode the invariant that `QueryHandler.run` must not return the
"same" chunk twice. Scenarios:

  1. Exact re-index dupes: identical parent + text, different doc_version (re-ingest without delete-by-query).
  2. Doc-level expansive dupes: many overlapping chunks of ONE parent document (sliding-window chunking overlap).
  3. Cross-index dupes: same logical chunk in two indices (legacy knowledge-en + per-source, or cross-source crawl).
  4. Sibling re-injection: `_fetch_siblings` surfacing a chunk that is already a top-k ranked result.
  5. Re-sort stability: recency / source-preference / rerank stages must not clone rows while re-ordering.

Dedup is implemented in QueryHandler (_collapse_duplicates + _diversify_by_parent
+ cross-parent sibling de-dup); these tests are the hard regression guard.

    python -m pytest tests/test_duplicate_results.py -v
"""
from collections import Counter
from unittest.mock import MagicMock, patch

import pytest

from src.query.query_handler import QueryHandler


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_hit(doc_id: str,
              *,
              source_system: str = "confluence",
              index: str | None = None,
              chunk_text: str = "content",
              content_url: str = "",
              parent_record_id: str = "",
              doc_version: int = 0,
              doc_version_indexed_at: str = "",
              score: float = 0.9) -> dict:
    """Minimal hit that survives the QueryResult builder + kNN floor.

    Public source (no explicit ACL, PUBLIC) so Gate 3 is a no-op and these
    tests isolate the dedup behavior, not FGA.
    """
    return {
        "_id":    doc_id,
        "_index": index or f"knowledge-{source_system}",
        "_score": score,
        "_source": {
            "chunk_id":           f"{doc_id}#0",
            "chunk_text":         chunk_text,
            "source_system":      source_system,
            "content_url":        content_url,
            "parent_record_id":   parent_record_id,
            "has_explicit_acl":   False,
            "classification":     "PUBLIC",
            "doc_version":        doc_version,
            "doc_version_indexed_at": doc_version_indexed_at,
            "metadata": {
                "source_system":      source_system,
                "document_title":     f"Doc {doc_id}",
                "source_url":         content_url,
                "source_modified_at": "2026-01-01T00:00:00Z",
                "parent_record_id":   parent_record_id,
            },
        },
        "_explanation": {"details": [{"description": "knn", "value": score}]},
    }


def _identity_key(r) -> tuple:
    """What SHOULD make two result rows "the same" for the user.

    A dedup implementation may reasonably collapse on any of these; the tests
    below check the strongest reasonable interpretation for each scenario.
    """
    return (r.parent_record_id or r.content_url or r.doc_id, r.chunk_text)


@pytest.fixture
def handler(monkeypatch):
    """QueryHandler with all IO stubbed; public docs so Gate 3 is inert.

    _os_search / _embed / _fetch_siblings / _write_audit are per-test wired.
    """
    monkeypatch.setenv("OPENSEARCH_ENDPOINT", "https://stub")
    monkeypatch.setenv("MIN_KNN_SCORE", "0")
    monkeypatch.setenv("SEARCH_EXPLAIN", "false")
    monkeypatch.setenv("RECENCY_WEIGHT", "0")  # no recency re-sort
    monkeypatch.setattr("src.query.query_handler._SOURCE_PREF_STEP", 0.0)  # no boost re-sort
    monkeypatch.setattr("src.query.query_handler._os_client", lambda: MagicMock())
    monkeypatch.setattr("src.query.query_handler.QueryHandler._write_audit",
                        lambda self, *a, **kw: None)

    h = QueryHandler()
    h.agent_config_cache = MagicMock()
    h.agent_config_cache.get.return_value = None
    h.collection_resolver = MagicMock()
    h.collection_resolver.get.return_value = []
    h.space_cache = MagicMock()
    h.space_cache.get_allowed_spaces.return_value = []
    # Default: no siblings unless a test opts in.
    h._fetch_siblings = MagicMock(return_value=[])
    return h


def _run(handler, hits, k=10, **kw):
    handler._os_search = MagicMock(return_value=(hits, "q"))
    with patch("src.query.query_handler._embed", return_value=[0.0]):
        return handler.run(user_id="00u_alice", query_text="x", k=k, **kw)


# ---------------------------------------------------------------------------
# Baseline: distinct chunks are never dropped (guards against over-dedup)
# ---------------------------------------------------------------------------

class TestDistinctChunksKept:
    def test_genuinely_distinct_chunks_all_survive(self, handler):
        hits = [
            _make_hit("a", parent_record_id="pa", chunk_text="alpha text"),
            _make_hit("b", parent_record_id="pb", chunk_text="beta text"),
            _make_hit("c", parent_record_id="pc", chunk_text="gamma text"),
        ]
        resp = _run(handler, hits)
        assert {r.doc_id for r in resp.results} == {"a", "b", "c"}

    def test_same_parent_different_text_is_not_a_duplicate(self, handler):
        """Two real, differing chunks of one doc are legitimately distinct —
        dedup must NOT collapse them to one."""
        hits = [
            _make_hit("a", parent_record_id="p1", chunk_text="section one body"),
            _make_hit("b", parent_record_id="p1", chunk_text="section two body"),
        ]
        resp = _run(handler, hits)
        assert {r.doc_id for r in resp.results} == {"a", "b"}


# ---------------------------------------------------------------------------
# No row is ever literally emitted twice (holds for current + future code)
# ---------------------------------------------------------------------------

class TestNoLiteralRowDuplication:
    def test_doc_ids_are_unique_in_results(self, handler):
        hits = [_make_hit(f"d{i}", parent_record_id=f"p{i}") for i in range(5)]
        resp = _run(handler, hits)
        ids = [r.doc_id for r in resp.results]
        assert len(ids) == len(set(ids)), f"row emitted twice: {ids}"

    def test_ranks_are_contiguous_and_unique(self, handler):
        hits = [_make_hit(f"d{i}", parent_record_id=f"p{i}") for i in range(5)]
        resp = _run(handler, hits)
        ranks = [r.rank for r in resp.results]
        assert ranks == list(range(1, len(ranks) + 1)), f"rank collision/gap: {ranks}"


# ---------------------------------------------------------------------------
# Exact re-index duplicates (stale version left behind)
# ---------------------------------------------------------------------------

class TestReindexStaleDuplicates:
    def test_stale_and_current_version_collapse_to_one(self, handler):
        """Same parent + identical text, two doc_versions (old copy not
        deleted on re-index). User should see it once."""
        hits = [
            _make_hit("old", parent_record_id="p1", chunk_text="same body",
                      doc_version=1, doc_version_indexed_at="2026-01-01T00:00:00Z",
                      score=0.8),
            _make_hit("new", parent_record_id="p1", chunk_text="same body",
                      doc_version=2, doc_version_indexed_at="2026-06-01T00:00:00Z",
                      score=0.9),
        ]
        resp = _run(handler, hits)
        keys = [_identity_key(r) for r in resp.results]
        assert len(keys) == len(set(keys)), "stale + current version both returned"

    def test_when_collapsed_the_newest_version_wins(self, handler):
        hits = [
            _make_hit("old", parent_record_id="p1", chunk_text="same body",
                      doc_version=1, score=0.95),          # older but higher score
            _make_hit("new", parent_record_id="p1", chunk_text="same body",
                      doc_version=7, score=0.5),
        ]
        resp = _run(handler, hits)
        assert len(resp.results) == 1
        assert resp.results[0].doc_version == 7, "must keep newest doc_version"


# ---------------------------------------------------------------------------
# Doc-level fan-out (overlapping sliding-window chunks)
# ---------------------------------------------------------------------------

class TestDocLevelFanout:
    def test_one_parent_does_not_dominate_topk(self, handler):
        """8 overlapping chunks of ONE parent + 2 other docs. A user asking
        for k=3 should not get 3 slices of the same document."""
        big = [_make_hit(f"p1c{i}", parent_record_id="p1",
                         chunk_text=f"overlap window {i}",
                         score=0.9 - i * 0.01) for i in range(8)]
        others = [
            _make_hit("q", parent_record_id="p2", chunk_text="other doc", score=0.4),
            _make_hit("r", parent_record_id="p3", chunk_text="third doc", score=0.3),
        ]
        resp = _run(handler, big + others, k=3)
        parents = [r.parent_record_id for r in resp.results]
        assert Counter(parents)["p1"] <= 1, (
            f"one document fanned out across top-k: {parents}"
        )

    def test_fanout_never_produces_identical_chunk_ids(self, handler):
        """Weaker invariant that holds regardless of dedup policy: the same
        chunk_id must never appear twice even amid heavy fan-out."""
        big = [_make_hit(f"p1c{i}", parent_record_id="p1",
                         chunk_text=f"window {i}") for i in range(6)]
        resp = _run(handler, big, k=10)
        chunk_ids = [r.chunk_id for r in resp.results]
        assert len(chunk_ids) == len(set(chunk_ids)), chunk_ids


# ---------------------------------------------------------------------------
# Cross-index duplicates (same chunk in two indices)
# ---------------------------------------------------------------------------

class TestCrossIndexDuplicates:
    def test_same_content_url_across_two_indices_collapses(self, handler):
        """Same public doc crawled into two indices → two hits, distinct
        _id, identical content_url + text. Should collapse to one."""
        hits = [
            _make_hit("okta1", source_system="public-okta",
                      index="knowledge-public-okta",
                      content_url="https://help.okta.com/x",
                      chunk_text="mfa reset steps"),
            _make_hit("dev1", source_system="public-developer",
                      index="knowledge-public-developer",
                      content_url="https://help.okta.com/x",
                      chunk_text="mfa reset steps"),
        ]
        resp = _run(handler, hits)
        urls = [r.content_url for r in resp.results]
        assert len(urls) == len(set(urls)), f"same URL surfaced twice: {urls}"

    def test_legacy_and_per_source_index_overlap_collapses(self, handler):
        hits = [
            _make_hit("c1", index="knowledge-en",
                      parent_record_id="p1", chunk_text="shared body"),
            _make_hit("c1b", index="knowledge-confluence",
                      parent_record_id="p1", chunk_text="shared body"),
        ]
        resp = _run(handler, hits)
        keys = [_identity_key(r) for r in resp.results]
        assert len(keys) == len(set(keys)), keys


# ---------------------------------------------------------------------------
# Sibling re-injection (_fetch_siblings)
# ---------------------------------------------------------------------------

class TestSiblingReinjection:
    def test_sibling_not_already_a_ranked_result(self, handler):
        """A sibling whose doc_id is already a ranked top-k result must not be
        attached again as related_chunk (that is a visible duplicate)."""
        ranked = [
            _make_hit("txt", parent_record_id="p1", chunk_text="main text"),
            _make_hit("img", parent_record_id="p1", chunk_text="figure caption"),
        ]

        # Simulate _fetch_siblings echoing back the already-ranked 'img' doc.
        def fake_siblings(parent_id, exclude_ids, max_siblings=10):
            all_media = [{"doc_id": "img", "chunk_id": "img#0",
                          "s3_key": "k/img.png", "source_type": "image",
                          "chunk_text": "figure caption"}]
            return [m for m in all_media if m["doc_id"] not in exclude_ids]

        handler._fetch_siblings = MagicMock(side_effect=fake_siblings)
        resp = _run(handler, ranked, k=10)

        ranked_ids = {r.doc_id for r in resp.results}
        for r in resp.results:
            sib_ids = {s.get("doc_id") for s in (r.related_chunks or [])}
            assert not (sib_ids & ranked_ids), (
                f"sibling duplicates a ranked result: {sib_ids & ranked_ids}"
            )

    def test_same_sibling_not_attached_to_multiple_parents(self, handler):
        """One media chunk must not be attached as a sibling under two
        different ranked parents (double render of the same asset)."""
        ranked = [
            _make_hit("a", parent_record_id="p1", chunk_text="doc a"),
            _make_hit("b", parent_record_id="p2", chunk_text="doc b"),
        ]
        shared = {"doc_id": "shared_img", "chunk_id": "shared_img#0",
                  "s3_key": "k/shared.png", "source_type": "image",
                  "chunk_text": "shared figure"}
        handler._fetch_siblings = MagicMock(return_value=[shared])
        resp = _run(handler, ranked, k=10)

        owners = [r.doc_id for r in resp.results
                  if any(s.get("s3_key") == "k/shared.png"
                         for s in (r.related_chunks or []))]
        assert len(owners) <= 1, (
            f"same sibling asset attached to multiple parents: {owners}"
        )


# ---------------------------------------------------------------------------
# Re-sort stages must not clone rows
# ---------------------------------------------------------------------------

class TestResortStability:
    def test_recency_boost_preserves_row_count_and_uniqueness(self, handler, monkeypatch):
        handler.recency_weight = 0.5
        hits = [_make_hit(f"d{i}", parent_record_id=f"p{i}",
                          score=0.9 - i * 0.1) for i in range(4)]
        resp = _run(handler, hits, k=10)
        ids = [r.doc_id for r in resp.results]
        assert sorted(ids) == ["d0", "d1", "d2", "d3"]
        assert len(ids) == len(set(ids))

    def test_source_pref_boost_preserves_row_count_and_uniqueness(self, handler, monkeypatch):
        monkeypatch.setenv("SOURCE_PREF_STEP", "0.1")
        hits = [
            _make_hit("a", source_system="confluence", parent_record_id="p1"),
            _make_hit("b", source_system="servicenow", parent_record_id="p2"),
        ]
        resp = _run(handler, hits, k=10,
                    source_systems=["servicenow", "confluence"])
        ids = [r.doc_id for r in resp.results]
        assert sorted(ids) == ["a", "b"]
        assert len(ids) == len(set(ids))

    def test_rerank_preserves_row_uniqueness(self, handler):
        hits = [_make_hit(f"d{i}", parent_record_id=f"p{i}") for i in range(3)]

        def fake_rerank(query_text, candidates, k):
            # Return candidates reordered — must not duplicate any.
            return list(reversed(candidates))[:k]

        handler._cohere_rerank = MagicMock(side_effect=fake_rerank)
        resp = _run(handler, hits, k=10, enable_reranking=True)
        ids = [r.doc_id for r in resp.results]
        assert len(ids) == len(set(ids)), ids
