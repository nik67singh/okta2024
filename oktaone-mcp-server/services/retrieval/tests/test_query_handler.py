"""End-to-end orchestration tests for QueryHandler.run() with mocked dependencies."""

from unittest.mock import MagicMock, patch
import pytest
from src.query.query_handler import QueryHandler, QueryResponse


def _mock_os_hit(doc_id="doc1", space_id="ENG", source_system="confluence"):
    return {
        "_id": doc_id,
        "_source": {
            "doc_id": doc_id,
            "chunk_text": "Sample text for testing",
            "space_id": space_id,
            "source_system": source_system,
            "title": "Test Doc",
            "content_url": "https://example.com/doc",
            "fga_object_id": f"doc:{doc_id}",
            "has_explicit_acl": True,  # Ensures Gate 3 (FGA) is not short-circuited
        },
        "_explanation": {
            "description": "combined",
            "details": [
                {
                    "description": "sub_score for result_set_id:0",
                    "value": 1.2,
                    "details": [],
                },
                {
                    "description": "sub_score for result_set_id:1",
                    "value": 0.8,
                    "details": [],
                },
            ],
        },
    }


class TestQueryHandlerRunCoverage:
    @pytest.fixture
    def handler(self):
        h = QueryHandler.__new__(QueryHandler)
        h.local = True
        h._os_base = "https://localhost:9200"
        h.recency_weight = 0.0
        h.recency_half_life = 365.0
        h._recency_overrides = {}
        h.kg_manager = MagicMock()

        # Search & scoring config defaults
        h.default_k = 10
        h.prefetch_k = 50
        h.min_knn_score = 0.0

        # Query result cache mock (prevents AttributeError and forces cache miss)
        h.query_result_cache = MagicMock()
        h.query_result_cache.get.return_value = None  # Ensures tests proceed to _os_search
        h.query_result_cache.set.return_value = None

        # Space cache & collection resolver mocks
        h.space_cache = MagicMock()
        h.space_cache.get_allowed_spaces.return_value = ["ENG"]

        h.agent_config_cache = MagicMock()
        h.agent_config_cache.get.return_value = None

        h.collection_resolver = MagicMock()
        h.collection_resolver.resolve.return_value = []

        # Disable side-effect auditing
        h._write_audit = MagicMock()
        return h

    def test_run_standard_user_path(self, handler):
        """Exercises: embedding generation -> _os_search -> FGA check -> score extraction -> QueryResponse."""
        fake_hits = [_mock_os_hit("doc1"), _mock_os_hit("doc2")]

        fga_map = {
            "doc:doc1": True,
            "doc1": True,
            "doc:doc2": False,
            "doc2": False,
        }

        with patch("src.query.query_handler._embed", return_value=[0.1] * 1536), \
             patch.object(handler, "_os_search", return_value=(fake_hits, "how to reset password")), \
             patch.object(handler, "_batch_check_fga", return_value=fga_map), \
             patch.object(handler, "_fetch_siblings", return_value=[]):

            response = handler.run(
                user_id="user_123",
                query_text="how to reset password",
                k=5,
                is_employee=True,
            )

            assert isinstance(response, QueryResponse)
            # doc2 has explicit ACL and was denied by FGA -> dropped from final results
            assert len(response.results) == 1
            assert response.results[0].doc_id == "doc1"

    def test_run_m2m_agent_path_skips_gate3(self, handler):
        """Exercises: M2M path logic, skipping FGA batch check."""
        fake_hits = [_mock_os_hit("m2m_doc1")]

        valid_agent_cfg = [
            {"data_source_id": "ds-123", "source": "confluence"}
        ]
        handler.agent_config_cache.get.return_value = valid_agent_cfg

        with patch("src.query.query_handler._embed", return_value=[0.1] * 1536), \
             patch.object(handler, "_os_search", return_value=(fake_hits, "api documentation")), \
             patch.object(handler, "_batch_check_fga") as mock_fga, \
             patch.object(handler, "_fetch_siblings", return_value=[]):

            response = handler.run(
                user_id="m2m_actor",
                query_text="api documentation",
                k=5,
                agent_id="agent_abc",
                is_delegated=True,
                is_employee=True,
            )

            # Gate 3 / FGA check must be skipped for authorized M2M agent
            mock_fga.assert_not_called()
            assert len(response.results) == 1

    def test_run_agent_fail_closed_path(self, handler):
        """Exercises lines 610-625: Malformed agent config after refresh forces fail-closed."""
        # Both initial and refreshed lookups return entries missing 'data_source_id'
        handler.agent_config_cache.get.side_effect = [
            [{"source": "confluence"}],
            [{"source": "confluence"}],
        ]

        with patch("src.query.query_handler._embed", return_value=[0.1] * 1536), \
            patch.object(handler, "_os_search", return_value=([], "query")), \
            patch.object(handler, "_batch_check_fga") as mock_fga:

            response = handler.run(
                user_id="user_123",
                query_text="security guidelines",
                agent_id="agent_malformed",
            )

            assert response.total_retrieved == 0
            mock_fga.assert_not_called()

    def test_run_fga_exception_fails_closed(self, handler):
        """Exercises lines 680-695: OpenFGA error/timeout drops restricted hits cleanly."""
        fake_hits = [_mock_os_hit("doc1")]  # has_explicit_acl = True

        with patch("src.query.query_handler._embed", return_value=[0.1] * 1536), \
            patch.object(handler, "_os_search", return_value=(fake_hits, "query")), \
            patch.object(handler, "_batch_check_fga", side_effect=RuntimeError("FGA connection timeout")), \
            patch.object(handler, "_fetch_siblings", return_value=[]):

            response = handler.run(
                user_id="user_123",
                query_text="query",
                is_employee=True,
            )

            # Candidate doc1 was dropped because FGA failed closed
            assert len(response.results) == 0
            assert response.fga_filtered_count == 1

    def test_run_min_knn_filtering(self, handler, monkeypatch):
        """Exercises lines 760-770: Pure BM25 hits with ann_score < MIN_KNN_SCORE are pruned."""
        monkeypatch.setenv("MIN_KNN_SCORE", "0.5")
        
        # Hit with low ANN score below threshold
        hit_low_ann = _mock_os_hit("doc_low")
        hit_low_ann["_explanation"]["details"][1]["value"] = 0.1  # ann_score = 0.1

        with patch("src.query.query_handler._embed", return_value=[0.1] * 1536), \
            patch.object(handler, "_os_search", return_value=([hit_low_ann], "query")), \
            patch.object(handler, "_batch_check_fga", return_value={"doc_low": True, "doc:doc_low": True}), \
            patch.object(handler, "_fetch_siblings", return_value=[]):

            response = handler.run(user_id="user_123", query_text="query")

            # Dropped due to low ANN score
            assert len(response.results) == 0

    def test_run_m2m_without_source_tags_demoted_and_runs_gate3(self, handler):
        """Exercises: M2M demotion path when an agent has no source tags after refresh.
        The caller is demoted from M2M bypass and forced through Gate 3 (FGA)."""
        fake_hits = [_mock_os_hit("doc1")]

        # 1. First get() returns config missing data_source_id
        # 2. Second get() (after invalidate()) returns None -> triggers unbound_after_refresh
        handler.agent_config_cache.get.side_effect = [
            [{"source": "confluence"}],  # missing data_source_id -> triggers refresh
            None,                        # refreshed_cfg is None -> unbound_after_refresh
        ]

        fga_map = {"doc:doc1": True, "doc1": True}

        with patch("src.query.query_handler._embed", return_value=[0.1] * 1536), \
             patch.object(handler, "_os_search", return_value=(fake_hits, "security policies")), \
             patch.object(handler, "_batch_check_fga", return_value=fga_map) as mock_fga, \
             patch.object(handler, "_fetch_siblings", return_value=[]):

            response = handler.run(
                user_id="m2m_actor",
                query_text="security policies",
                k=5,
                agent_id="agent_abc",
                is_delegated=True,
                is_employee=True,
            )

            # Verification:
            # 1. M2M exception was denied due to missing source tags
            # 2. Gate 3 (FGA) was called once
            mock_fga.assert_called_once()
            assert len(response.results) == 1

    def test_run_empty_search_results_handles_gracefully(self, handler):
        """Exercises: Zero hits path, empty list handling, no-op FGA."""
        with patch("src.query.query_handler._embed", return_value=[0.1] * 1536), \
             patch.object(handler, "_os_search", return_value=([], "nonexistent item")), \
             patch.object(handler, "_batch_check_fga", return_value={}), \
             patch.object(handler, "_fetch_siblings", return_value=[]):

            response = handler.run(
                user_id="user_123",
                query_text="nonexistent item",
                k=5,
            )

            assert len(response.results) == 0
            assert response.total_retrieved == 0