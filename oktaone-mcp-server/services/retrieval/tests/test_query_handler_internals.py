"""Mocked integration tests for _fetch_siblings, _os_search, _batch_check_fga, and boost algorithms."""

import json
from unittest.mock import MagicMock, patch
import pytest
from src.query.query_handler import QueryHandler, QueryResult, _FGA_CACHE

def _handler(local=True):
    h = QueryHandler.__new__(QueryHandler)
    h.local = local
    h.os = None
    h._os_base = "https://localhost:9200"
    h.kg_manager = MagicMock()
    return h

class TestFetchSiblings:
    def _os_response(self, hits):
        return {"hits": {"hits": hits}}

    def _sibling_hit(self, doc_id, s3_key, chunk_text):
        return {
            "_id": doc_id,
            "_source": {
                "doc_id": doc_id, "s3_key": s3_key, "chunk_text": chunk_text,
                "source_type": "image", "content_url": "", "title": "",
            },
        }

    def test_dedup_prefers_richer_text_over_placeholder(self):
        """When multiple image chunks share an s3_key, prefer rich vision descriptions over alt-text placeholders."""
        h = _handler(local=False)
        h.os = MagicMock()
        h.os.search.return_value = self._os_response([
            self._sibling_hit("img-0", "s3/img.png", "[Image: photo.png]"),
            self._sibling_hit("img-1", "s3/img.png", "Detailed description of the architectural diagram."),
        ])
        out = h._fetch_siblings("parent-1", exclude_ids=set())
        assert len(out) == 1
        assert out[0]["chunk_text"] == "Detailed description of the architectural diagram."

class TestBatchCheckFga:
    def setup_method(self):
        _FGA_CACHE.clear()

    def test_cache_hit_skips_async_check_entirely(self):
        h = _handler()
        from src.query.query_handler import _fga_cache_set
        _fga_cache_set("user1", {"doc:1": True})
        
        with patch.object(h, "_async_batch_check") as mock_check:
            result = h._batch_check_fga("user1", ["doc:1"])
        
        mock_check.assert_not_called()
        assert result == {"doc:1": True}