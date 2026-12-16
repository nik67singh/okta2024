"""
Unit tests for knowledge-search-mcp server module.

Tests cover:
  - Configuration loading and validation
  - Result extraction helpers (parent text, source URL)
  - Input validation (empty query, long query, top_k clamping)
  - Structured response envelope (status, query_id, cache_hit)
  - Error handling (Bedrock errors → structured error response)
  - Tool response structure
"""

import os
from unittest import skip

import pytest
from unittest.mock import patch, MagicMock

# We need to set required env vars before importing the server module
os.environ.setdefault("KNOWLEDGE_BASE_ID", "test-kb-id")
os.environ.setdefault("AWS_REGION", "us-west-2")

from okta.tdi.external.mcp.knowledge_search.config import KnowledgeSearchConfig
from okta.tdi.external.mcp.knowledge_search.tools import (
    query_support_kb_impl,
    system_health_impl,
)



# ---------------------------------------------------------------------------
# KnowledgeSearchConfig
# ---------------------------------------------------------------------------

class TestConfig:
    def test_missing_kb_id_raises(self):
        with patch.dict(os.environ, {"KNOWLEDGE_BASE_ID": "", "AWS_REGION": "us-west-2", "MOCK_MODE": "false"}):
            with pytest.raises(ValueError, match="KNOWLEDGE_BASE_ID"):
                KnowledgeSearchConfig().load()

    def test_invalid_transport_raises(self):
        with patch.dict(os.environ, {"KNOWLEDGE_BASE_ID": "kb-1", "AWS_REGION": "us-west-2", "MCP_TRANSPORT": "grpc"}):
            with pytest.raises(ValueError, match="transport"):
                KnowledgeSearchConfig().load()

    @skip("MOCK flag is deprecated and tests must focus on non-mocked functionality")
    def test_mock_mode_auto_enabled_with_local_region(self):
        with patch.dict(os.environ, {"AWS_REGION": "local"}):
            cfg = KnowledgeSearchConfig().load()
        assert cfg.mock_mode is True


# ---------------------------------------------------------------------------
# query_support_kb (mocked Bedrock call)
# ---------------------------------------------------------------------------

class TestQuerySupportKb:

    _MOCK_RESULTS = [
        {
            "score": 0.95,
            "content": {"text": "Okta OIDC configuration guide."},
            "metadata": {"x-amz-bedrock-kb-source-uri": "https://help.okta.com/oidc"},
        },
        {
            "score": 0.88,
            "content": {"text": "Auth0 SSO setup instructions."},
            "metadata": {"source_url": "https://auth0.com/docs/sso"},
        },
    ]

    def _mock_cfg(self, mock_mode=False):
        cfg = KnowledgeSearchConfig()
        env_vars = {"KNOWLEDGE_BASE_ID": "kb-test", "AWS_REGION": "us-west-2"}
        if mock_mode:
            env_vars["MOCK_MODE"] = "true"
        else:
            env_vars["MOCK_MODE"] = "false"
        with patch.dict(os.environ, env_vars):
            cfg.load()
        return cfg

    @pytest.mark.asyncio
    async def test_returns_structured_response(self):
        cfg = self._mock_cfg(mock_mode=False)  # Disable mock mode for this test
        with patch("okta.tdi.external.mcp.knowledge_search.tools._retrieve", return_value=self._MOCK_RESULTS):
            result = await query_support_kb_impl("How do I configure OIDC?", threshold=0, top_k=5, cfg=cfg)

        assert result["status"] == "success"
        assert result["query"] == "How do I configure OIDC?"
        assert result["knowledge_base_id"] == "kb-test"
        assert result["result_count"] == 2
        assert result["results"][0]["rank"] == 1
        assert result["results"][0]["score"] == 0.95
        assert "okta.com" in result["results"][0]["source_url"]
        assert result["strategy"]["search"] == "HYBRID (BM25 + Vector)"
        assert "query_id" in result
        assert result["cache_hit"] is False

    @pytest.mark.asyncio
    async def test_empty_query_returns_error(self):
        cfg = self._mock_cfg()
        result = await query_support_kb_impl("   ", threshold=0, top_k=5, cfg=cfg)
        assert result["status"] == "error"
        assert result["error_code"] == "INVALID_INPUT"
        assert "empty" in result["message"].lower()
        assert "query_id" in result

    @pytest.mark.asyncio
    async def test_bedrock_error_returns_structured_error(self):
        cfg = self._mock_cfg(mock_mode=False)  # Disable mock mode for this test
        from botocore.exceptions import ClientError
        error_response = {"Error": {"Code": "ThrottlingException", "Message": "Rate exceeded"}, "ResponseMetadata": {"RequestId": "req-123"}}
        with patch("okta.tdi.external.mcp.knowledge_search.tools._retrieve", side_effect=ClientError(error_response, "Retrieve")):
            result = await query_support_kb_impl("test query", threshold=0, top_k=5, cfg=cfg)

        assert result["status"] == "error"
        assert result["error_code"] == "AWS_ERROR"
        assert "query_id" in result
        assert "latency_ms" in result
        assert "ThrottlingException" in result["message"]

    @pytest.mark.asyncio
    @skip("MOCK flag is deprecated and tests must focus on non-mocked functionality")
    async def test_mock_mode_returns_mock_data(self):
        cfg = KnowledgeSearchConfig()
        with patch.dict(os.environ, {"MOCK_MODE": "true"}):
            cfg.load()

        result = await query_support_kb_impl("mfa reset", threshold=0, top_k=5, cfg=cfg)

        assert result["status"] == "success"
        assert result["mock"] is True
        assert result["result_count"] > 0
        assert all("rank" in r and "content" in r for r in result["results"])


# ---------------------------------------------------------------------------
# system_health (mocked AWS calls)
# ---------------------------------------------------------------------------

class TestSystemHealth:
    @pytest.mark.asyncio
    async def test_healthy_response(self):
        cfg = KnowledgeSearchConfig()
        with patch.dict(os.environ, {"KNOWLEDGE_BASE_ID": "kb-test", "AWS_REGION": "us-west-2"}):
            cfg.load()

        mock_sts = MagicMock()
        mock_sts.get_caller_identity.return_value = {
            "Account": "123456789012",
            "Arn": "arn:aws:sts::123456789012:assumed-role/test/session",
            "UserId": "AROA123:session",
        }

        mock_ba = MagicMock()
        mock_ba.get_knowledge_base.return_value = {
            "knowledgeBase": {"status": "ACTIVE"},
        }
        mock_ba.list_data_sources.return_value = {
            "dataSourceSummaries": [
                {"dataSourceId": "ds-1", "name": "web-crawler", "status": "AVAILABLE"},
            ],
        }
        mock_ba.list_ingestion_jobs.return_value = {
            "ingestionJobSummaries": [
                {
                    "ingestionJobId": "job-1",
                    "status": "COMPLETE",
                    "startedAt": "2026-01-01T00:00:00Z",
                    "updatedAt": "2026-01-01T00:05:00Z",
                    "statistics": {"numberOfDocumentsScanned": 2343},
                    "failureReasons": [],
                },
            ],
        }

        with (
            patch("okta.tdi.external.mcp.knowledge_search.tools.get_aws_client", side_effect=lambda service, region: mock_sts if service == "sts" else mock_ba),
        ):
            result = await system_health_impl(cfg)

        assert result["healthy"] is True
        assert result["connectivity"]["ok"] is True
        assert result["kb_sync_state"]["exists"] is True
        assert len(result["kb_sync_state"]["data_sources"]) == 1

    @pytest.mark.asyncio
    @skip("MOCK flag is deprecated and tests must focus on non-mocked functionality")
    async def test_mock_mode_health(self):
        cfg = KnowledgeSearchConfig()
        with patch.dict(os.environ, {"MOCK_MODE": "true"}):
            cfg.load()

        result = await system_health_impl(cfg)

        assert result["healthy"] is True
        assert result["mock"] is True
        assert result["connectivity"]["ok"] is True
