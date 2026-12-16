"""Mocked-integration tests for _fetch_siblings, _os_search, _batch_check_fga,
and _apply_source_preference_boost — the four biggest 0%/low-coverage gaps.
No real OpenSearch/FGA network calls; all I/O is mocked at the boundary."""
import os
import json
from unittest.mock import MagicMock, AsyncMock, patch
import pytest
from src.query.query_handler import QueryHandler, QueryResult, _FGA_CACHE

def _make_result(source_system, combined_score=1.0, doc_id="d"):
    return QueryResult(
        rank=0, doc_id=doc_id, chunk_id=None, title="", content_url="",
        chunk_text="", space_key="", source_system=source_system,
        version_number=0, author_email="", s3_key="",
        bm25_score=0.0, ann_score=0.0, combined_score=combined_score,
        fga_object_id="", fga_permitted=True,
    )

def _handler(local=True):
    h = QueryHandler.__new__(QueryHandler)
    h.local = local
    h.os = None
    h._os_base = "https://localhost:9200"
    h.kg_manager = MagicMock()
    return h

# ── _apply_source_preference_boost ─────────────────────────────────────
class TestSourcePreferenceBoost:
    def test_none_pref_order_is_noop(self):
        h = _handler()
        results = [_make_result("gdrive")]
        out = h._apply_source_preference_boost(results, None)
        assert out is results
        assert out[0].combined_score == 1.0
    
    def test_single_source_pref_is_noop(self):
        """len(pref_order) < 2 → no-op even if provided, per docstring."""
        h = _handler()
        results = [_make_result("gdrive")]
        out = h._apply_source_preference_boost(results, ["gdrive"])
        assert out[0].combined_score == 1.0
    
    def test_first_preferred_source_gets_largest_boost(self):
        h = _handler()
        gdrive = _make_result("gdrive",     combined_score=1.0, doc_id="g")
        conf   = _make_result("confluence", combined_score=1.0, doc_id="c")
        out = h._apply_source_preference_boost([conf, gdrive], ["gdrive", "confluence"])
        assert out[0].doc_id == "g"
        assert out[0].combined_score > out[1].combined_score
        # last preference (confluence, i=1, N=2) gets zero boost: 1+step*(2-1-1)=1
        assert out[1].combined_score == pytest.approx(1.0)
    
    def test_boost_magnitude_matches_formula(self):
        from src.query.query_handler import _SOURCE_PREF_STEP
        h = _handler()
        gdrive = _make_result("gdrive", combined_score=2.0, doc_id="g")
        out = h._apply_source_preference_boost([gdrive], ["gdrive", "confluence"])
        # i=0, N=2 → multiplier = 1 + step*(2-1-0) = 1+step
        expected = 2.0 * (1.0 + _SOURCE_PREF_STEP * 1)
        assert out[0].combined_score == pytest.approx(expected)
    
    def test_unmatched_source_left_unboosted(self):
        h = _handler()
        unknown = _make_result("totally-unknown", combined_score=1.0)
        out = h._apply_source_preference_boost([unknown], ["gdrive", "confluence"])
        assert out[0].combined_score == 1.0
    
    def test_disabled_via_env_step_zero(self, monkeypatch):
        # _SOURCE_PREF_STEP is read at import time from env; verify the
        # runtime guard `_SOURCE_PREF_STEP <= 0` short-circuits directly.
        import src.query.query_handler as qh
        original = qh._SOURCE_PREF_STEP
        qh._SOURCE_PREF_STEP = 0.0
        try:
            h = _handler()
            gdrive = _make_result("gdrive", combined_score=1.0, doc_id="g")
            conf   = _make_result("confluence", combined_score=1.0, doc_id="c")
            out = h._apply_source_preference_boost([conf, gdrive], ["gdrive", "confluence"])
            assert out[0].combined_score == 1.0
            assert out[1].combined_score == 1.0
        finally:
            qh._SOURCE_PREF_STEP = original

# ── _fetch_siblings ──────────────────────────────────────────────────
class TestFetchSiblings:
    def _os_response(self, hits):
        return {"hits": {"hits": hits}}
    
    def _sibling_hit(self, doc_id, s3_key, chunk_text, source_type="image"):
        return {
            "_id": doc_id,
            "_source": {
                "doc_id": doc_id, "s3_key": s3_key, "chunk_text": chunk_text,
                "source_type": source_type, "content_url": "", "title": "",
            },
        }
    
    def test_local_path_calls_requests_post_with_correct_body_shape(self, monkeypatch):
        monkeypatch.setenv("OPENSEARCH_USER", "u")
        monkeypatch.setenv("OPENSEARCH_PASS", "p")
        h = _handler(local=True)
        mock_resp = MagicMock()
        mock_resp.json.return_value = self._os_response([])
        with patch("requests.post", return_value=mock_resp) as post_mock:
            out = h._fetch_siblings("parent-1", exclude_ids=set())
        assert out == []
        called_body = post_mock.call_args.kwargs["json"]
        assert called_body["query"]["bool"]["must"][0] == {"term": {"parent_record_id": "parent-1"}}
        assert called_body["query"]["bool"]["must"][1] == {"terms": {"source_type": ["image", "video_segment"]}}
    
    def test_non_local_path_uses_os_client(self):
        h = _handler(local=False)
        h.os = MagicMock()
        h.os.search.return_value = self._os_response([])
        out = h._fetch_siblings("parent-1", exclude_ids={"already-ranked-1"})
        assert out == []
        call_kwargs = h.os.search.call_args.kwargs
        assert call_kwargs["index"]
        assert "parent_record_id" in json.dumps(call_kwargs["body"])
        excluded = call_kwargs["body"]["query"]["bool"]["must_not"][0]["ids"]["values"]
        assert "already-ranked-1" in excluded
    
    def test_dedup_prefers_richer_text_over_placeholder(self):
        """Two chunks share s3_key: chunk 0 is the alt-text placeholder,
        chunk 1 has the real vision-model description. Must keep chunk 1's text."""
        h = _handler(local=False)
        h.os = MagicMock()
        h.os.search.return_value = self._os_response([
            self._sibling_hit("img-0", "s3/img.png", "[Image: photo.png]"),
            self._sibling_hit("img-1", "s3/img.png", "A detailed description of the photo content."),
        ])
        out = h._fetch_siblings("parent-1", exclude_ids=set())
        assert len(out) == 1
        assert out[0]["chunk_text"] == "A detailed description of the photo content."
    
    def test_dedup_keeps_placeholder_when_only_option(self):
        h = _handler(local=False)
        h.os = MagicMock()
        h.os.search.return_value = self._os_response([
            self._sibling_hit("img-0", "s3/img.png", "[Image: photo.png]"),
        ])
        out = h._fetch_siblings("parent-1", exclude_ids=set())
        assert out[0]["chunk_text"] == "[Image: photo.png]"
    
    def test_dedup_prefers_longer_non_placeholder_over_shorter_non_placeholder(self):
        h = _handler(local=False)
        h.os = MagicMock()
        h.os.search.return_value = self._os_response([
            self._sibling_hit("img-0", "s3/img.png", "short desc"),
            self._sibling_hit("img-1", "s3/img.png", "a much longer and more detailed description"),
        ])
        out = h._fetch_siblings("parent-1", exclude_ids=set())
        assert out[0]["chunk_text"] == "a much longer and more detailed description"
    
    def test_max_siblings_caps_output(self):
        h = _handler(local=False)
        h.os = MagicMock()
        hits = [self._sibling_hit(f"img-{i}", f"s3/img{i}.png", f"desc {i}") for i in range(20)]
        h.os.search.return_value = self._os_response(hits)
        out = h._fetch_siblings("parent-1", exclude_ids=set(), max_siblings=3)
        assert len(out) == 3
    
    def test_falls_back_to_doc_id_key_when_s3_key_missing(self):
        h = _handler(local=False)
        h.os = MagicMock()
        hit = {"_id": "img-x", "_source": {"chunk_text": "no s3 key here"}}
        h.os.search.return_value = self._os_response([hit])
        out = h._fetch_siblings("parent-1", exclude_ids=set())
        assert len(out) == 1
    
    def test_exception_returns_empty_list_not_raises(self):
        h = _handler(local=False)
        h.os = MagicMock()
        h.os.search.side_effect = RuntimeError("OpenSearch down")
        out = h._fetch_siblings("parent-1", exclude_ids=set())
        assert out == []
    
# ── _os_search ───────────────────────────────────────────────────────
class TestOsSearch:
    def _handler_with_env(self, monkeypatch, local=True):
        monkeypatch.setenv("OPENSEARCH_USER", "u")
        monkeypatch.setenv("OPENSEARCH_PASS", "p")
        return _handler(local=local)
    
    def test_local_path_posts_to_correct_index_and_pipeline(self, monkeypatch):
        h = self._handler_with_env(monkeypatch)
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"hits": {"hits": [{"_id": "d1"}]}}
        with patch("requests.post", return_value=mock_resp) as post_mock:
            hits, expanded = h._os_search("query", [0.1, 0.2], k=5,
                                           source_systems=["confluence"])
        assert hits == [{"_id": "d1"}]
        assert expanded == "query"  # no KG expansion requested
        url = post_mock.call_args.args[0]
        assert "knowledge-confluence" in url
        assert "search_pipeline=rrf-pipeline" in url
        assert "ignore_unavailable=true" in url
    
    def test_non_local_path_uses_os_client_with_params(self):
        h = _handler(local=False)
        h.os = MagicMock()
        h.os.search.return_value = {"hits": {"hits": []}}
        hits, expanded = h._os_search("q", [0.1], k=3)
        call_kwargs = h.os.search.call_args.kwargs
        assert call_kwargs["params"]["search_pipeline"] == "rrf-pipeline"
        assert call_kwargs["params"]["ignore_unavailable"] == "true"
    
    def test_hybrid_query_shape_has_bm25_and_knn_subqueries(self, monkeypatch):
        h = self._handler_with_env(monkeypatch)
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"hits": {"hits": []}}
        with patch("requests.post", return_value=mock_resp) as post_mock:
            h._os_search("query text", [0.1, 0.2], k=5)
        body = post_mock.call_args.kwargs["json"]
        queries = body["query"]["hybrid"]["queries"]
        assert len(queries) == 2
        assert "match" in json.dumps(queries[0]) or "bool" in queries[0]
        assert "knn" in json.dumps(queries[1])
    
    def test_media_exclusion_filter_always_present(self, monkeypatch):
        """all_filters always has ≥1 entry: the media must_not clause is
        appended unconditionally, so combined_filter is never None in practice."""
        h = self._handler_with_env(monkeypatch)
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"hits": {"hits": []}}
        with patch("requests.post", return_value=mock_resp) as post_mock:
            h._os_search("q", [0.1], k=5, allowed_spaces=[], agent_source_tags=None)
        body = post_mock.call_args.kwargs["json"]
        combined = body["query"]["hybrid"]["queries"][0]
        assert "image" in json.dumps(combined)
        assert "video_segment" in json.dumps(combined)
    
    def test_agent_source_tags_added_as_terms_filter(self, monkeypatch):
        h = self._handler_with_env(monkeypatch)
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"hits": {"hits": []}}
        with patch("requests.post", return_value=mock_resp) as post_mock:
            h._os_search("q", [0.1], k=5, agent_source_tags=["ds-123"])
        body = post_mock.call_args.kwargs["json"]
        assert "ds-123" in json.dumps(body)
    
    def test_kg_expansion_called_with_single_source_endpoint(self, monkeypatch):
        h = self._handler_with_env(monkeypatch)
        h.kg_manager.expand_query.return_value = "expanded query text"
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"hits": {"hits": []}}
        with patch("requests.post", return_value=mock_resp):
            hits, expanded = h._os_search("orig", [0.1], k=5,
                                           source_systems=["confluence"],
                                           use_kg_expansion=True)
        h.kg_manager.expand_query.assert_called_once_with("orig", endpoint="confluence")
        assert expanded == "expanded query text"
    
    def test_kg_expansion_skipped_when_multiple_sources(self, monkeypatch):
        h = self._handler_with_env(monkeypatch)
        h.kg_manager.expand_query.return_value = "expanded"
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"hits": {"hits": []}}
        with patch("requests.post", return_value=mock_resp):
            h._os_search("orig", [0.1], k=5,
                         source_systems=["confluence", "servicenow"],
                         use_kg_expansion=True)
        h.kg_manager.expand_query.assert_called_once_with("orig", endpoint=None)
    
    def test_explain_disabled_via_env(self, monkeypatch):
        monkeypatch.setenv("SEARCH_EXPLAIN", "false")
        h = self._handler_with_env(monkeypatch)
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"hits": {"hits": []}}
        with patch("requests.post", return_value=mock_resp) as post_mock:
            h._os_search("q", [0.1], k=5)
        body = post_mock.call_args.kwargs["json"]
        assert body["explain"] is False

# ── _batch_check_fga ─────────────────────────────────────────────────
class TestBatchCheckFga:
    def setup_method(self):
        _FGA_CACHE.clear()  # module-level cache — reset between tests

    def test_empty_ids_returns_empty_dict_without_calling_fga(self):
        h = _handler()
        result = h._batch_check_fga("user1", [])
        assert result == {}

    def test_filters_out_falsy_ids(self):
        h = _handler()
        # Configure mock_check as an AsyncMock that resolves to a dictionary
        mock_check = AsyncMock(return_value={"valid-id": True})
        
        with patch.object(h, "_async_batch_check", mock_check):
            res = h._batch_check_fga("user1", ["", None, "valid-id"])

        # 1. Assert only valid (truthy) IDs were passed to _async_batch_check
        mock_check.assert_called_once_with("user1", ["valid-id"])
        
        # 2. Assert falsy IDs were filtered out
        assert "" not in res
        assert None not in res
        assert res.get("valid-id") is True

    def test_cache_hit_skips_async_check_entirely(self):
        h = _handler()
        from src.query.query_handler import _fga_cache_set
        _fga_cache_set("user1", {"doc:1": True})
        with patch.object(h, "_async_batch_check") as mock_check:
            result = h._batch_check_fga("user1", ["doc:1"])
        mock_check.assert_not_called()
        assert result == {"doc:1": True}
    
    def test_cache_miss_calls_async_check_and_populates_cache(self):
        h = _handler()
        async def fake_check(user_id, ids):
            return {i: True for i in ids}
        with patch.object(h, "_async_batch_check", side_effect=fake_check):
            result = h._batch_check_fga("user1", ["doc:new"])
        assert result == {"doc:new": True}
        from src.query.query_handler import _fga_cache_get
        assert _fga_cache_get("user1", "doc:new") is True
    
    def test_mixed_cached_and_uncached_merges_correctly(self):
        h = _handler()
        from src.query.query_handler import _fga_cache_set
        _fga_cache_set("user1", {"doc:cached": True})
        async def fake_check(user_id, ids):
            assert ids == ["doc:uncached"]
            return {"doc:uncached": False}
        with patch.object(h, "_async_batch_check", side_effect=fake_check):
            result = h._batch_check_fga("user1", ["doc:cached", "doc:uncached"])
        assert result == {"doc:cached": True, "doc:uncached": False}
    
    def test_duplicate_ids_deduplicated_before_check(self):
        h = _handler()
        seen_ids = []
        async def fake_check(user_id, ids):
            seen_ids.extend(ids)
            return {i: True for i in ids}
        with patch.object(h, "_async_batch_check", side_effect=fake_check):
            h._batch_check_fga("user1", ["doc:1", "doc:1", "doc:1"])
        assert seen_ids == ["doc:1"]
    
    def test_runtime_error_falls_back_to_thread_pool(self):
        """Simulates calling from inside an already-running event loop
        (e.g. if this were ever awaited from async context) — asyncio.run
        raises RuntimeError, triggering the ThreadPoolExecutor fallback."""
        h = _handler()
        call_count = {"n": 0}
        def fake_asyncio_run(coro):
            call_count["n"] += 1
            if call_count["n"] == 1:
                coro.close()  # avoid "coroutine was never awaited" warning
                raise RuntimeError("cannot be called from a running event loop")
            import asyncio as _a
            return _a.get_event_loop().run_until_complete(coro) if False else {"doc:1": True}
        async def fake_check(user_id, ids):
            return {"doc:1": True}
        with patch.object(h, "_async_batch_check", side_effect=fake_check), \
             patch("asyncio.run", side_effect=fake_asyncio_run):
            result = h._batch_check_fga("user1", ["doc:1"])
        assert result == {"doc:1": True}
        assert call_count["n"] >= 1