"""Unit tests for UDP RAG MCP integration.

Covers:
- retrieval_executor: _find_udp_rag_tool, _call_udp_rag_mcp, pre-fetch path
- model_node: _has_udp_rag_tool, hybrid tool drop, guidelines injection
- loader: LOCAL_MCP_URL_OVERRIDES env override
- client: X-User-Id header injection for okta_bearer
"""
import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("SERVICE_NAME", "test-agent")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("AWS_REGION", "us-west-2")


# ── retrieval_executor helpers ────────────────────────────────────────────────

_UDP_RAG_TOOL = {
    "tool_name": "search_knowledge_base",
    "tool_server_name": "UDP RAG MCP (OBT)",
    "tool_server_url": "http://rag/mcp",
}


class TestFindUdpRagTool:
    def test_matches_when_both_conditions_met(self):
        """Requires search_knowledge_base in tool_name AND udp in server_name."""
        from agent_core.graph.nodes.retrieval_executor import _find_udp_rag_tool
        assert _find_udp_rag_tool([_UDP_RAG_TOOL]) == _UDP_RAG_TOOL

    def test_no_match_tool_name_only(self):
        """search_knowledge_base alone (no udp in server_name) should NOT match."""
        from agent_core.graph.nodes.retrieval_executor import _find_udp_rag_tool
        tools = [{"tool_name": "search_knowledge_base", "tool_server_name": "some-other-mcp"}]
        assert _find_udp_rag_tool(tools) is None

    def test_no_match_server_name_only(self):
        """udp in server_name alone (no search_knowledge_base in tool_name) should NOT match."""
        from agent_core.graph.nodes.retrieval_executor import _find_udp_rag_tool
        tools = [{"tool_name": "query", "tool_server_name": "UDP RAG MCP (OBT)"}]
        assert _find_udp_rag_tool(tools) is None

    def test_skips_kendra(self):
        from agent_core.graph.nodes.retrieval_executor import _find_udp_rag_tool
        tools = [{"tool_name": "KendraAdvancedRAGQuery", "tool_server_name": "kendra-mcp"}]
        assert _find_udp_rag_tool(tools) is None

    def test_returns_none_when_empty(self):
        from agent_core.graph.nodes.retrieval_executor import _find_udp_rag_tool
        assert _find_udp_rag_tool([]) is None

    def test_prefers_first_match(self):
        from agent_core.graph.nodes.retrieval_executor import _find_udp_rag_tool
        tools = [
            {**_UDP_RAG_TOOL, "tool_server_url": "http://rag1/mcp"},
            {**_UDP_RAG_TOOL, "tool_server_url": "http://rag2/mcp"},
        ]
        assert _find_udp_rag_tool(tools)["tool_server_url"] == "http://rag1/mcp"


class TestCallUdpRagMcp:
    """Tests for RetrievalExecutorNode._call_udp_rag_mcp."""

    def _make_node(self):
        from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
        node = RetrievalExecutorNode.__new__(RetrievalExecutorNode)
        node._token_manager = MagicMock()
        node._loader = None
        node._session_pool = MagicMock()
        return node

    @pytest.mark.asyncio
    async def test_sets_authorization_header(self):
        """User identity comes from the JWT Bearer token — no X-User-Id header needed."""
        node = self._make_node()
        mock_tool = MagicMock()
        mock_tool.ainvoke = AsyncMock(return_value={"results": []})
        node._session_pool.get_tools = AsyncMock(return_value=[mock_tool])
        mock_tool.name = "search_knowledge_base"

        with patch("agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool", return_value=mock_tool):
            await node._call_udp_rag_mcp(
                tool_server_url="http://rag/mcp",
                query="test query",
                access_token="Bearer my-okta-token",
            )

        call_headers = node._session_pool.get_tools.call_args[0][1]
        assert call_headers["Authorization"] == "Bearer my-okta-token"
        assert "X-User-Id" not in call_headers

    @pytest.mark.asyncio
    async def test_sets_verified_agent_id_header_from_skill_id(self):
        """skill_id must be forwarded as x-verified-agent-id so the MCP server
        can resolve the collection this skill is pinned to."""
        node = self._make_node()
        mock_tool = MagicMock()
        mock_tool.ainvoke = AsyncMock(return_value={"results": []})
        mock_tool.name = "search_knowledge_base"
        node._session_pool.get_tools = AsyncMock(return_value=[mock_tool])

        with patch("agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool", return_value=mock_tool):
            await node._call_udp_rag_mcp(
                tool_server_url="http://rag/mcp",
                query="test query",
                access_token="Bearer my-okta-token",
                skill_id="skill-123",
            )

        call_headers = node._session_pool.get_tools.call_args[0][1]
        assert call_headers["x-verified-agent-id"] == "skill-123"

    @pytest.mark.asyncio
    async def test_verified_agent_id_header_is_str_when_skill_id_is_uuid(self):
        """active_skill["skill_id"] comes straight from a Postgres uuid column,
        so psycopg hands back a uuid.UUID object, not a str. httpx headers
        require str/bytes, so the header value must be stringified regardless
        of what type skill_id arrives as (regression for TypeError: Header
        value must be str or bytes, not <class 'uuid.UUID'>)."""
        import uuid

        node = self._make_node()
        mock_tool = MagicMock()
        mock_tool.ainvoke = AsyncMock(return_value={"results": []})
        mock_tool.name = "search_knowledge_base"
        node._session_pool.get_tools = AsyncMock(return_value=[mock_tool])

        skill_uuid = uuid.uuid4()
        with patch("agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool", return_value=mock_tool):
            await node._call_udp_rag_mcp(
                tool_server_url="http://rag/mcp",
                query="test query",
                access_token="Bearer my-okta-token",
                skill_id=skill_uuid,
            )

        call_headers = node._session_pool.get_tools.call_args[0][1]
        assert call_headers["x-verified-agent-id"] == str(skill_uuid)
        assert isinstance(call_headers["x-verified-agent-id"], str)

    @pytest.mark.asyncio
    async def test_warns_when_no_skill_id(self):
        node = self._make_node()
        mock_tool = MagicMock()
        mock_tool.ainvoke = AsyncMock(return_value={})
        mock_tool.name = "search_knowledge_base"
        node._session_pool.get_tools = AsyncMock(return_value=[mock_tool])

        with patch("agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool", return_value=mock_tool), \
             patch("agent_core.graph.nodes.retrieval_executor.logger") as mock_log:
            await node._call_udp_rag_mcp(
                tool_server_url="http://rag/mcp", query="q", access_token="Bearer t",
            )

        call_headers = node._session_pool.get_tools.call_args[0][1]
        assert "x-verified-agent-id" not in call_headers
        mock_log.warning.assert_any_call(
            "UDP RAG: no skill_id — collection scoping will not apply",
            tool_server_url="http://rag/mcp",
        )

    @pytest.mark.asyncio
    async def test_strips_bearer_prefix_from_token(self):
        node = self._make_node()
        mock_tool = MagicMock()
        mock_tool.ainvoke = AsyncMock(return_value={})
        mock_tool.name = "search_knowledge_base"
        node._session_pool.get_tools = AsyncMock(return_value=[mock_tool])

        with patch("agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool", return_value=mock_tool):
            await node._call_udp_rag_mcp(
                tool_server_url="http://rag/mcp",
                query="q",
                access_token="BEARER raw-jwt-here",
            )

        headers = node._session_pool.get_tools.call_args[0][1]
        assert headers["Authorization"] == "Bearer raw-jwt-here"

    @pytest.mark.asyncio
    async def test_warns_when_no_token(self):
        node = self._make_node()
        mock_tool = MagicMock()
        mock_tool.ainvoke = AsyncMock(return_value={})
        mock_tool.name = "search_knowledge_base"
        node._session_pool.get_tools = AsyncMock(return_value=[mock_tool])

        with patch("agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool", return_value=mock_tool), \
             patch("agent_core.graph.nodes.retrieval_executor.logger") as mock_log:
            await node._call_udp_rag_mcp(
                tool_server_url="http://rag/mcp", query="q", skill_id="skill-123",
            )

        mock_log.warning.assert_called_once()
        assert "unauthenticated" in mock_log.warning.call_args[0][0]

    @pytest.mark.asyncio
    async def test_passes_collection_ids_when_set(self):
        node = self._make_node()
        mock_tool = MagicMock()
        mock_tool.ainvoke = AsyncMock(return_value={})
        mock_tool.name = "search_knowledge_base"
        node._session_pool.get_tools = AsyncMock(return_value=[mock_tool])

        with patch("agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool", return_value=mock_tool):
            await node._call_udp_rag_mcp(
                tool_server_url="http://rag/mcp",
                query="q",
                collection_ids=["col-1", "col-2"],
            )

        tool_args = mock_tool.ainvoke.call_args[0][0]
        assert tool_args["collection_ids"] == ["col-1", "col-2"]

    @pytest.mark.asyncio
    async def test_no_collection_ids_when_not_set(self):
        node = self._make_node()
        mock_tool = MagicMock()
        mock_tool.ainvoke = AsyncMock(return_value={})
        mock_tool.name = "search_knowledge_base"
        node._session_pool.get_tools = AsyncMock(return_value=[mock_tool])

        with patch("agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool", return_value=mock_tool):
            await node._call_udp_rag_mcp(tool_server_url="http://rag/mcp", query="q")

        tool_args = mock_tool.ainvoke.call_args[0][0]
        assert "collection_ids" not in tool_args

    @pytest.mark.asyncio
    async def test_returns_none_when_tool_not_found(self):
        node = self._make_node()
        node._session_pool.get_tools = AsyncMock(return_value=[])

        with patch("agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool", return_value=None):
            result = await node._call_udp_rag_mcp(tool_server_url="http://rag/mcp", query="q")

        assert result is None

    @pytest.mark.asyncio
    async def test_retries_on_session_error(self):
        node = self._make_node()
        mock_tool = MagicMock()
        mock_tool.ainvoke = AsyncMock(return_value={"results": ["doc"]})
        mock_tool.name = "search_knowledge_base"

        call_count = 0

        async def get_tools_side_effect(url, headers):
            nonlocal call_count
            call_count += 1
            return [mock_tool]

        node._session_pool.get_tools = AsyncMock(side_effect=get_tools_side_effect)
        node._session_pool.invalidate = MagicMock()

        # First ainvoke raises a session error; second succeeds
        mock_tool.ainvoke = AsyncMock(side_effect=[
            ConnectionError("EOF received"),
            {"results": ["doc"]},
        ])

        with patch("agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool", return_value=mock_tool), \
             patch("agent_core.graph.nodes.retrieval_executor._is_session_error", return_value=True):
            result = await node._call_udp_rag_mcp(tool_server_url="http://rag/mcp", query="q")

        node._session_pool.invalidate.assert_called_once()
        assert result == {"results": ["doc"]}


    @pytest.mark.asyncio
    async def test_tool_server_call_event_carries_source_name(self):
        """The Splunk tool-performance panel groups tool_server_call events by
        source_name; UDP events must carry it like the Kendra ones do."""
        node = self._make_node()
        mock_tool = MagicMock()
        mock_tool.ainvoke = AsyncMock(return_value={})
        node._session_pool.get_tools = AsyncMock(return_value=[mock_tool])

        with patch("agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool", return_value=mock_tool), \
             patch("agent_core.graph.nodes.retrieval_executor.logger") as mock_log:
            await node._call_udp_rag_mcp(
                tool_server_url="http://rag/mcp", query="q", access_token="Bearer t",
                skill_id="skill-123", source_name="Kota",
            )

        mock_log.info.assert_called_once()
        assert mock_log.info.call_args.kwargs["event_type"] == "tool_server_call"
        assert mock_log.info.call_args.kwargs["source_name"] == "Kota"

    @pytest.mark.asyncio
    async def test_tool_server_call_retry_event_carries_source_name(self):
        node = self._make_node()
        mock_tool = MagicMock()
        mock_tool.ainvoke = AsyncMock(side_effect=[ConnectionError("EOF received"), {}])
        node._session_pool.get_tools = AsyncMock(return_value=[mock_tool])
        node._session_pool.invalidate = MagicMock()

        with patch("agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool", return_value=mock_tool), \
             patch("agent_core.graph.nodes.retrieval_executor._is_session_error", return_value=True), \
             patch("agent_core.graph.nodes.retrieval_executor.logger") as mock_log:
            await node._call_udp_rag_mcp(
                tool_server_url="http://rag/mcp", query="q", access_token="Bearer t",
                source_name="Kota",
            )

        assert mock_log.info.call_args.kwargs["event_type"] == "tool_server_call"
        assert mock_log.info.call_args.kwargs["source_name"] == "Kota"

    @pytest.mark.asyncio
    async def test_tool_server_call_failure_event_carries_source_name(self):
        node = self._make_node()
        mock_tool = MagicMock()
        mock_tool.ainvoke = AsyncMock(side_effect=RuntimeError("boom"))
        node._session_pool.get_tools = AsyncMock(return_value=[mock_tool])

        with patch("agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool", return_value=mock_tool), \
             patch("agent_core.graph.nodes.retrieval_executor._is_session_error", return_value=False), \
             patch("agent_core.graph.nodes.retrieval_executor.logger") as mock_log:
            with pytest.raises(RuntimeError):
                await node._call_udp_rag_mcp(
                    tool_server_url="http://rag/mcp", query="q", access_token="Bearer t",
                    source_name="Kota",
                )

        assert mock_log.exception.call_args.kwargs["event_type"] == "tool_server_call"
        assert mock_log.exception.call_args.kwargs["source_name"] == "Kota"


class TestCallUdpRagUnsafeUrl:
    """RetrievalExecutorNode.__call__ must hard-stop with a fixed message when
    _call_udp_rag_mcp raises UnsafeUrlError (SSRF guard rejection) — not fall
    through to the normal "no results" handling, which would let the LLM
    answer freely with no indication the tool server was rejected."""

    @pytest.mark.asyncio
    async def test_unsafe_url_short_circuits_call_with_fixed_message(self):
        from agent_core.core.prompt_config import PromptConfig
        from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
        from agent_core.utils.ssrf_guard import UnsafeUrlError

        node = RetrievalExecutorNode.__new__(RetrievalExecutorNode)
        node._token_manager = MagicMock()
        node._loader = None
        node._session_pool = MagicMock()
        node._fast_path_query_composer = MagicMock()
        node._fast_path_query_composer.compose = AsyncMock(return_value="q")
        node._call_udp_rag_mcp = AsyncMock(
            side_effect=UnsafeUrlError("Could not resolve hostname: rag-test")
        )

        state = {
            "current_skill_type": "hybrid",
            "active_skill": {"skill_name": "UDP RAG Skill", "category_name": "People"},
            "question": "q",
            "skill_tool_configs": [_UDP_RAG_TOOL],
        }

        result = await RetrievalExecutorNode.__call__(node, state, config=None, runtime=None)

        assert result["skill_blocked"] is True
        assert result["final_answer"] == PromptConfig.UNSAFE_TOOL_URL_MESSAGE


# ── model_node helpers ────────────────────────────────────────────────────────

class TestHasUdpRagTool:
    """_has_udp_rag_tool checks tool_server_url for /udp/rag — takes raw DB config dicts."""

    def test_detects_udp_rag_url(self):
        from agent_core.graph.nodes.model_node import _has_udp_rag_tool
        configs = [{"tool_server_url": "http://internal-alb.aws.com/udp/rag/mcp"}]
        assert _has_udp_rag_tool(configs) is True

    def test_detects_local_udp_rag_url(self):
        from agent_core.graph.nodes.model_node import _has_udp_rag_tool
        configs = [{"tool_server_url": "http://localhost:8080/udp/rag/mcp"}]
        assert _has_udp_rag_tool(configs) is True

    def test_ignores_kendra_url(self):
        from agent_core.graph.nodes.model_node import _has_udp_rag_tool
        configs = [{"tool_server_url": "http://internal-alb.aws.com/kendra/mcp"}]
        assert _has_udp_rag_tool(configs) is False

    def test_ignores_servicenow_url(self):
        from agent_core.graph.nodes.model_node import _has_udp_rag_tool
        configs = [{"tool_server_url": "http://internal-alb.aws.com/servicenow/mcp"}]
        assert _has_udp_rag_tool(configs) is False

    def test_false_when_empty(self):
        from agent_core.graph.nodes.model_node import _has_udp_rag_tool
        assert _has_udp_rag_tool([]) is False

    def test_false_when_url_missing(self):
        from agent_core.graph.nodes.model_node import _has_udp_rag_tool
        assert _has_udp_rag_tool([{"tool_server_url": None}]) is False

    def test_case_insensitive(self):
        from agent_core.graph.nodes.model_node import _has_udp_rag_tool
        configs = [{"tool_server_url": "http://alb.aws.com/UDP/RAG/mcp"}]
        assert _has_udp_rag_tool(configs) is True


class TestBuildRetrievalPromptInjection:
    """UDP RAG must NOT get the Kendra source_name catalog block — search_knowledge_base
    has no source_name concept (FGA-based collection filtering instead). Regression
    test for a Copilot review finding on PR #415.
    """

    def test_udp_rag_only_gets_guidelines_not_catalog(self):
        from agent_core.graph.nodes.model_node import _build_retrieval_prompt_injection

        injection = _build_retrieval_prompt_injection(
            has_kendra=False,
            has_udp_rag=True,
            available_skills=[{"skill_name": "A"}, {"skill_name": "B"}],
            active_skill={"skill_name": "A"},
        )
        assert "KendraAdvancedRAGQuery" not in injection
        assert "source_name" not in injection
        assert injection != ""

    def test_kendra_gets_guidelines_and_catalog(self):
        from agent_core.graph.nodes.model_node import _build_retrieval_prompt_injection

        injection = _build_retrieval_prompt_injection(
            has_kendra=True,
            has_udp_rag=False,
            available_skills=[{"skill_name": "A"}, {"skill_name": "B"}],
            active_skill={"skill_name": "A"},
        )
        assert "source_name" in injection

    def test_both_bound_still_excludes_catalog_impact_on_udp(self):
        """If somehow both are bound, Kendra's catalog is still present (Kendra needs
        it) but this documents current behavior — UDP RAG tolerates the extra block
        being present since it simply won't use source_name."""
        from agent_core.graph.nodes.model_node import _build_retrieval_prompt_injection

        injection = _build_retrieval_prompt_injection(
            has_kendra=True,
            has_udp_rag=True,
            available_skills=[{"skill_name": "A"}, {"skill_name": "B"}],
            active_skill={"skill_name": "A"},
        )
        assert "source_name" in injection

    def test_neither_bound_returns_empty(self):
        from agent_core.graph.nodes.model_node import _build_retrieval_prompt_injection

        injection = _build_retrieval_prompt_injection(
            has_kendra=False,
            has_udp_rag=False,
            available_skills=[],
            active_skill={},
        )
        assert injection == ""


# ── loader URL overrides ──────────────────────────────────────────────────────

class TestLocalMcpUrlOverrides:
    """Exercises the real load_tools_with_server_map() call chain — mocks only
    mcp_client.get_tools (the network boundary) and asserts the actual
    tool_server_url it receives, so a broken override would fail this test.
    """

    def _make_loader(self):
        from agent_core.services.skills.loader import SkillLoader
        loader = SkillLoader.__new__(SkillLoader)
        loader.mcp_client = MagicMock()
        loader.prompt_service = MagicMock()
        loader.mcp_client.get_tools = AsyncMock(return_value=[])
        return loader

    @pytest.mark.asyncio
    async def test_override_redirects_url_passed_to_mcp_client(self):
        from agent_core.services.skills.loader import SkillLoader

        loader = self._make_loader()
        tool_configs = [{
            "tool_server_url": "http://internal-alb.aws.com/udp/rag/mcp",
            "tool_name": "search_knowledge_base",
            "tool_server_name": "UDP RAG",
            "auth_method": "okta_bearer",
        }]

        with patch.dict(os.environ, {
            "LOCAL_MCP_URL_OVERRIDES":
                "http://internal-alb.aws.com/udp/rag/mcp=http://localhost:8080/udp/rag/mcp"
        }):
            await SkillLoader.load_tools_with_server_map(loader, tool_configs)

        loader.mcp_client.get_tools.assert_called_once()
        called_url = loader.mcp_client.get_tools.call_args.kwargs["tool_server_url"]
        assert called_url == "http://localhost:8080/udp/rag/mcp"

    @pytest.mark.asyncio
    async def test_no_override_env_var_uses_original_url(self):
        from agent_core.services.skills.loader import SkillLoader

        loader = self._make_loader()
        tool_configs = [{
            "tool_server_url": "http://internal-alb.aws.com/udp/rag/mcp",
            "tool_name": "search_knowledge_base",
            "tool_server_name": "UDP RAG",
            "auth_method": "okta_bearer",
        }]

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LOCAL_MCP_URL_OVERRIDES", None)
            await SkillLoader.load_tools_with_server_map(loader, tool_configs)

        called_url = loader.mcp_client.get_tools.call_args.kwargs["tool_server_url"]
        assert called_url == "http://internal-alb.aws.com/udp/rag/mcp"

    @pytest.mark.asyncio
    async def test_override_for_different_url_does_not_affect_this_one(self):
        from agent_core.services.skills.loader import SkillLoader

        loader = self._make_loader()
        tool_configs = [{
            "tool_server_url": "http://internal-alb.aws.com/udp/rag/mcp",
            "tool_name": "search_knowledge_base",
            "tool_server_name": "UDP RAG",
            "auth_method": "okta_bearer",
        }]

        with patch.dict(os.environ, {
            "LOCAL_MCP_URL_OVERRIDES": "http://some-other-server.com/mcp=http://localhost:9999/mcp"
        }):
            await SkillLoader.load_tools_with_server_map(loader, tool_configs)

        called_url = loader.mcp_client.get_tools.call_args.kwargs["tool_server_url"]
        assert called_url == "http://internal-alb.aws.com/udp/rag/mcp"

    @pytest.mark.asyncio
    async def test_multiple_overrides_each_redirect_correctly(self):
        """Two tools on two different servers, both overridden — each must land
        on its own local URL, not get cross-wired."""
        from agent_core.services.skills.loader import SkillLoader

        loader = self._make_loader()
        tool_configs = [
            {
                "tool_server_url": "http://host1.aws.com/mcp",
                "tool_name": "tool_a",
                "tool_server_name": "Server A",
                "auth_method": "okta_bearer",
            },
            {
                "tool_server_url": "http://host2.aws.com/mcp",
                "tool_name": "tool_b",
                "tool_server_name": "Server B",
                "auth_method": "okta_bearer",
            },
        ]

        with patch.dict(os.environ, {
            "LOCAL_MCP_URL_OVERRIDES":
                "http://host1.aws.com/mcp=http://localhost:8080/mcp,"
                "http://host2.aws.com/mcp=http://localhost:8081/mcp"
        }):
            await SkillLoader.load_tools_with_server_map(loader, tool_configs)

        called_urls = {
            call.kwargs["tool_server_url"]
            for call in loader.mcp_client.get_tools.call_args_list
        }
        assert called_urls == {"http://localhost:8080/mcp", "http://localhost:8081/mcp"}


# ── client okta_bearer — no X-User-Id (identity comes from JWT) ──────────────

class TestOktaBearerNoXUserId:
    """Verify MCPClient.get_tools() does NOT add X-User-Id for okta_bearer auth.
    User identity is carried in the JWT Bearer token; the MCP server reads
    it from the sub claim — consistent with how rag_proxy.py works.

    Exercises the real get_tools() header-building path (network boundary —
    _get_tool_schemas, which opens the MCP session — is mocked out).
    """

    @pytest.mark.asyncio
    async def test_bearer_token_forwarded_no_x_user_id_header(self):
        from agent_core.services.tools.mcp_client import MCPClient

        client = MCPClient.__new__(MCPClient)
        client._token_manager = MagicMock()
        client._workload_manager = MagicMock()

        captured_connection = {}

        async def fake_get_tool_schemas(tool_server_url, connection):
            captured_connection.update(connection)
            return [], False

        with patch.object(client, "_get_tool_schemas", side_effect=fake_get_tool_schemas):
            await client.get_tools(
                tool_server_url="http://rag/mcp",
                injected_params={},
                auth_method="okta_bearer",
                user_context={"access_token": "Bearer my-jwt", "ref_id": "r1", "user_id": "00uXYZ789"},
            )

        headers = captured_connection["headers"]
        assert headers["Authorization"] == "Bearer my-jwt"
        assert "X-User-Id" not in headers

    @pytest.mark.asyncio
    async def test_bearer_token_via_access_token_param_no_x_user_id(self):
        """Same check via the access_token kwarg path (no user_context)."""
        from agent_core.services.tools.mcp_client import MCPClient

        client = MCPClient.__new__(MCPClient)
        client._token_manager = MagicMock()
        client._workload_manager = MagicMock()

        captured_connection = {}

        async def fake_get_tool_schemas(tool_server_url, connection):
            captured_connection.update(connection)
            return [], False

        with patch.object(client, "_get_tool_schemas", side_effect=fake_get_tool_schemas):
            await client.get_tools(
                tool_server_url="http://rag/mcp",
                injected_params={},
                auth_method="okta_bearer",
                access_token="raw-jwt-no-prefix",
            )

        headers = captured_connection["headers"]
        assert headers["Authorization"] == "Bearer raw-jwt-no-prefix"
        assert "X-User-Id" not in headers
