"""Simple/pure-function tests for src/api/page_chat.py — the "chat about the
page you're viewing" pipeline. Covers the pure merge/filter/prompt-building
helpers, the request model defaults, and the LiteLLM-key cache, without
exercising the full async run_page_chat pipeline (OpenSearch + LLM streaming).

Business scenarios covered:
  1. _rrf_merge combines BM25 and kNN hit lists via reciprocal-rank fusion,
     de-duplicating documents that appear in both lists and capping to `size`.
  2. _build_filters composes the Gate-2 space pre-filter and an optional
     last_modified date-range filter into the OpenSearch filter clause the
     documented time-range presets expect.
  3. TIME_FILTER_MAP resolves each supported time_range preset to the
     expected OpenSearch date-math expression (or None for "all").
  4. PageChatRequest defaults to "all" time range, k=5, and no source filter
     when the caller only supplies the required fields.
  5. _build_system_prompt cites the current page and numbers related chunks,
     and falls back to an explicit "no related documents" note when nothing
     was retrieved.
  6. _get_litellm_key prefers the env var, then a cached value, then Secrets
     Manager, and never raises even when Secrets Manager is unreachable.
"""
import json
from unittest.mock import MagicMock, patch

import pytest

from src.api import page_chat


@pytest.fixture(autouse=True)
def _reset_key_cache(monkeypatch):
    monkeypatch.setattr(page_chat, "_litellm_key_cache", {})


# ---------------------------------------------------------------------------
# 1. _rrf_merge
# ---------------------------------------------------------------------------

class TestRrfMerge:
    def test_merges_and_ranks_disjoint_hits(self):
        bm25 = [{"_id": "a"}, {"_id": "b"}]
        knn = [{"_id": "c"}]
        result = page_chat._rrf_merge(bm25, knn, size=5)
        ids = [h["_id"] for h in result]
        assert set(ids) == {"a", "b", "c"}
        # "a" ranked #1 in BM25 only, should score highest among BM25-only docs.
        assert ids[0] == "a"

    def test_document_in_both_lists_scores_higher_than_single_list_docs(self):
        bm25 = [{"_id": "a"}, {"_id": "shared"}]
        knn = [{"_id": "shared"}, {"_id": "b"}]
        result = page_chat._rrf_merge(bm25, knn, size=5)
        ids = [h["_id"] for h in result]
        assert ids[0] == "shared"

    def test_result_capped_at_size(self):
        bm25 = [{"_id": str(i)} for i in range(10)]
        result = page_chat._rrf_merge(bm25, [], size=3)
        assert len(result) == 3

    def test_each_hit_carries_computed_score(self):
        bm25 = [{"_id": "a"}]
        result = page_chat._rrf_merge(bm25, [], size=5)
        assert result[0]["_score"] > 0


# ---------------------------------------------------------------------------
# 2. _build_filters
# ---------------------------------------------------------------------------

class TestBuildFilters:
    def test_no_spaces_no_date_returns_none(self):
        assert page_chat._build_filters([], None) is None

    def test_spaces_only(self):
        result = page_chat._build_filters(["space:eng"], None)
        assert result == {"terms": {"space_id": ["space:eng"]}}

    def test_date_only(self):
        result = page_chat._build_filters([], "now-7d/d")
        assert result == {"range": {"last_modified": {"gte": "now-7d/d"}}}

    def test_spaces_and_date_combined_with_bool_must(self):
        result = page_chat._build_filters(["space:eng"], "now-7d/d")
        assert result == {"bool": {"must": [
            {"terms": {"space_id": ["space:eng"]}},
            {"range": {"last_modified": {"gte": "now-7d/d"}}},
        ]}}


# ---------------------------------------------------------------------------
# 3. TIME_FILTER_MAP
# ---------------------------------------------------------------------------

def test_time_filter_map_presets():
    assert page_chat.TIME_FILTER_MAP["7d"] == "now-7d/d"
    assert page_chat.TIME_FILTER_MAP["1m"] == "now-1M/d"
    assert page_chat.TIME_FILTER_MAP["6m"] == "now-6M/d"
    assert page_chat.TIME_FILTER_MAP["1yr"] == "now-1y/d"
    assert page_chat.TIME_FILTER_MAP["all"] is None


# ---------------------------------------------------------------------------
# 4. PageChatRequest defaults
# ---------------------------------------------------------------------------

def test_page_chat_request_defaults():
    req = page_chat.PageChatRequest(
        page_text="body", page_title="Title", page_url="https://x/y",
        question="What is this?", user_id="00u_alice",
    )
    assert req.time_range == "all"
    assert req.k == 5
    assert req.source_system is None


# ---------------------------------------------------------------------------
# 5. _build_system_prompt
# ---------------------------------------------------------------------------

class TestBuildSystemPrompt:
    def test_includes_page_title_and_url(self):
        prompt = page_chat._build_system_prompt("My Page", "https://x/y", "page body", [])
        assert "My Page" in prompt
        assert "https://x/y" in prompt

    def test_no_related_chunks_notes_none_found(self):
        prompt = page_chat._build_system_prompt("My Page", "https://x/y", "page body", [])
        assert "No related documents found." in prompt

    def test_related_chunks_numbered_and_cited(self):
        hits = [{"_source": {"title": "Doc A", "source_system": "confluence",
                              "space_key": "ENG", "content_url": "https://x/a",
                              "chunk_text": "chunk body"}}]
        prompt = page_chat._build_system_prompt("My Page", "https://x/y", "page body", hits)
        assert "[1]" in prompt
        assert "Doc A" in prompt
        assert "chunk body" in prompt


# ---------------------------------------------------------------------------
# 6. _get_litellm_key
# ---------------------------------------------------------------------------

class TestGetLitellmKey:
    def test_env_var_shortcut(self, monkeypatch):
        monkeypatch.setenv("LITELLM_API_KEY", "env-key")
        assert page_chat._get_litellm_key() == "env-key"

    def test_secrets_manager_fetch(self, monkeypatch):
        monkeypatch.delenv("LITELLM_API_KEY", raising=False)
        mock_sm = MagicMock()
        mock_sm.get_secret_value.return_value = {"SecretString": "sm-key"}
        with patch("src.api.page_chat.boto3.client", return_value=mock_sm):
            assert page_chat._get_litellm_key() == "sm-key"

    def test_cached_value_reused(self, monkeypatch):
        monkeypatch.delenv("LITELLM_API_KEY", raising=False)
        page_chat._litellm_key_cache["key"] = "cached-key"
        page_chat._litellm_key_cache["expires_at"] = page_chat.time.time() + 999
        with patch("src.api.page_chat.boto3.client") as mock_boto:
            assert page_chat._get_litellm_key() == "cached-key"
        mock_boto.assert_not_called()

    def test_exception_returns_empty_without_stale_cache(self, monkeypatch):
        monkeypatch.delenv("LITELLM_API_KEY", raising=False)
        with patch("src.api.page_chat.boto3.client", side_effect=Exception("no access")):
            assert page_chat._get_litellm_key() == ""
