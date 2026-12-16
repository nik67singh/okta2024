"""Unit tests for MCPClient token exchange, auth, and injected tool parameters."""
import asyncio
import os

import aiohttp
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

os.environ.setdefault("SERVICE_NAME", "test-agent")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("AWS_REGION", "us-west-2")

class TestInjectedParams:
    """Tests for hidden parameters added to MCP tool calls."""

    @pytest.mark.asyncio
    async def test_tool_call_envelope_merges_params_into_args(self):
        from agent_core.services.tools.mcp_client import _wrap_tool_with_injected_params

        tool = MagicMock()
        tool.args_schema = None
        original_ainvoke = AsyncMock(return_value="ok")
        tool.ainvoke = original_ainvoke

        wrapped = _wrap_tool_with_injected_params(
            tool,
            {"tenant_id": "injected", "source": "hidden"},
        )
        await wrapped.ainvoke(
            {
                "type": "tool_call",
                "id": "tc-1",
                "name": "search",
                "args": {"query": "benefits", "tenant_id": "model"},
            }
        )

        original_ainvoke.assert_awaited_once_with(
            {
                "type": "tool_call",
                "id": "tc-1",
                "name": "search",
                "args": {
                    "query": "benefits",
                    "tenant_id": "model",
                    "source": "hidden",
                },
            }
        )


# ── Okta config constants ─────────────────────────────────────────────────────
# RAG Platform AS  — Security → API → "RAG Platform" (ausx1mhu6rIFNZvVf1d7)
RAG_AS_TOKEN_URL = "https://ooo-ai.oktapreview.com/oauth2/ausx1mhu6rIFNZvVf1d7/v1/token"
# Studio service app — Applications → "Studio API Service" (0oazncrt30pKPQdmk1d7)
STUDIO_SERVICE_CLIENT_ID = "0oazncrt30pKPQdmk1d7"
# RAG MCP resource server audience registered on the RAG AS
RAG_MCP_AUDIENCE = "https://mcp.rag.demo"
RAG_SEARCH_SCOPE = "rag:search"


class TestExchangeIdgwToken:
    """Tests for MCPClient._exchange_idgw_token."""

    @pytest.mark.asyncio
    async def test_successful_exchange(self):
        """IDGW returns the app token for the given connector_id."""
        from agent_core.services.tools.mcp_client import MCPClient

        client = MCPClient(token_manager=MagicMock())

        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value={
            "tokens": {"servicenow": "resolved-sn-token-abc"}
        })

        mock_session_ctx = AsyncMock()
        mock_session_ctx.__aenter__ = AsyncMock(return_value=mock_response)
        mock_session_ctx.__aexit__ = AsyncMock(return_value=False)

        mock_session = MagicMock()
        mock_session.post = MagicMock(return_value=mock_session_ctx)

        mock_aiohttp_ctx = AsyncMock()
        mock_aiohttp_ctx.__aenter__ = AsyncMock(return_value=mock_session)
        mock_aiohttp_ctx.__aexit__ = AsyncMock(return_value=False)

        with patch("aiohttp.ClientSession", return_value=mock_aiohttp_ctx):
            token = await client._exchange_idgw_token(
                access_token="user-okta-jwt",
                ref_id="ref-123",
                connector_id="servicenow",
            )

        assert token == "resolved-sn-token-abc"

        # Verify the POST was called with correct args
        mock_session.post.assert_called_once()
        call_args = mock_session.post.call_args
        # URL should end with /api/v1/auth/resolve-token
        assert "/api/v1/auth/resolve-token" in call_args[0][0]
        # Headers should include Bearer token
        assert call_args[1]["headers"]["Authorization"] == "Bearer user-okta-jwt"
        assert call_args[1]["headers"]["Content-Type"] == "application/json"
        # Body should include ref_id and connector_id
        assert call_args[1]["json"]["ref_id"] == "ref-123"
        assert call_args[1]["json"]["connector_id"] == "servicenow"

    @pytest.mark.asyncio
    async def test_exchange_non_200_raises(self):
        """IDGW returning non-200 raises MCPNotConnectedError with connector_id."""
        from agent_core.services.tools.mcp_client import MCPClient, MCPNotConnectedError

        client = MCPClient(token_manager=MagicMock())

        mock_response = MagicMock()
        mock_response.status = 403
        mock_response.text = AsyncMock(return_value="Forbidden")

        mock_session_ctx = AsyncMock()
        mock_session_ctx.__aenter__ = AsyncMock(return_value=mock_response)
        mock_session_ctx.__aexit__ = AsyncMock(return_value=False)

        mock_session = MagicMock()
        mock_session.post = MagicMock(return_value=mock_session_ctx)

        mock_aiohttp_ctx = AsyncMock()
        mock_aiohttp_ctx.__aenter__ = AsyncMock(return_value=mock_session)
        mock_aiohttp_ctx.__aexit__ = AsyncMock(return_value=False)

        with patch("aiohttp.ClientSession", return_value=mock_aiohttp_ctx):
            with pytest.raises(MCPNotConnectedError) as exc_info:
                await client._exchange_idgw_token(
                    access_token="user-okta-jwt",
                    ref_id="ref-123",
                    connector_id="servicenow",
                )
        assert exc_info.value.connector_id == "servicenow"
        assert "status=403" in exc_info.value.reason
        assert exc_info.value.status == 403

    @pytest.mark.asyncio
    async def test_exchange_missing_connector_in_response(self):
        """IDGW response missing the connector_id key raises MCPNotConnectedError."""
        from agent_core.services.tools.mcp_client import MCPClient, MCPNotConnectedError

        client = MCPClient(token_manager=MagicMock())

        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value={
            "tokens": {"workday": "some-other-token"}
        })

        mock_session_ctx = AsyncMock()
        mock_session_ctx.__aenter__ = AsyncMock(return_value=mock_response)
        mock_session_ctx.__aexit__ = AsyncMock(return_value=False)

        mock_session = MagicMock()
        mock_session.post = MagicMock(return_value=mock_session_ctx)

        mock_aiohttp_ctx = AsyncMock()
        mock_aiohttp_ctx.__aenter__ = AsyncMock(return_value=mock_session)
        mock_aiohttp_ctx.__aexit__ = AsyncMock(return_value=False)

        with patch("aiohttp.ClientSession", return_value=mock_aiohttp_ctx):
            with pytest.raises(MCPNotConnectedError) as exc_info:
                await client._exchange_idgw_token(
                    access_token="user-okta-jwt",
                    ref_id="ref-123",
                    connector_id="servicenow",
                )
        assert exc_info.value.connector_id == "servicenow"
        assert "missing token" in exc_info.value.reason.lower()

    @staticmethod
    def _patched_session(response=None, post_side_effect=None):
        mock_session_ctx = AsyncMock()
        mock_session_ctx.__aenter__ = AsyncMock(return_value=response)
        mock_session_ctx.__aexit__ = AsyncMock(return_value=False)

        mock_session = MagicMock()
        mock_session.post = MagicMock(return_value=mock_session_ctx, side_effect=post_side_effect)

        mock_aiohttp_ctx = AsyncMock()
        mock_aiohttp_ctx.__aenter__ = AsyncMock(return_value=mock_session)
        mock_aiohttp_ctx.__aexit__ = AsyncMock(return_value=False)
        return patch("aiohttp.ClientSession", return_value=mock_aiohttp_ctx)

    @staticmethod
    def _failure_reasons(emit_metric_mock):
        return [
            call.kwargs["dimensions"]["reason"]
            for call in emit_metric_mock.call_args_list
            if call.args[0] == "IDGWTokenFailure"
        ]

    @pytest.mark.asyncio
    async def test_exchange_404_is_not_connected_without_failure_metric(self):
        """A 404 is expected per-user state: still MCPNotConnectedError, but no alerting metric."""
        from agent_core.services.tools.mcp_client import MCPClient, MCPNotConnectedError

        client = MCPClient(token_manager=MagicMock())
        response = MagicMock(status=404)
        response.text = AsyncMock(return_value="No token found")

        with self._patched_session(response), patch(
            "agent_core.services.tools.tool_auth.emit_metric"
        ) as emit_metric, patch("agent_core.services.tools.tool_auth.logger") as log:
            with pytest.raises(MCPNotConnectedError) as exc_info:
                await client._exchange_idgw_token("jwt", "ref-123", "servicenow")

        assert exc_info.value.status == 404
        emit_metric.assert_not_called()
        log.error.assert_not_called()
        log.warning.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "status,reason",
        [(401, "http_401"), (403, "http_403"), (500, "http_5xx"), (503, "http_5xx")],
    )
    async def test_exchange_non_404_failure_emits_failure_metric(self, status, reason):
        from agent_core.services.tools.mcp_client import MCPClient, MCPNotConnectedError

        client = MCPClient(token_manager=MagicMock())
        response = MagicMock(status=status)
        response.text = AsyncMock(return_value="boom")

        with self._patched_session(response), patch(
            "agent_core.services.tools.tool_auth.emit_metric"
        ) as emit_metric:
            with pytest.raises(MCPNotConnectedError) as exc_info:
                await client._exchange_idgw_token("jwt", "ref-123", "servicenow")

        assert exc_info.value.status == status
        assert self._failure_reasons(emit_metric) == [reason]

    @pytest.mark.asyncio
    async def test_exchange_missing_token_emits_failure_metric(self):
        from agent_core.services.tools.mcp_client import MCPClient, MCPNotConnectedError
        from agent_core.services.tools.tool_auth import is_user_not_connected

        client = MCPClient(token_manager=MagicMock())
        response = MagicMock(status=200)
        response.json = AsyncMock(return_value={"tokens": {"workday": "x"}})

        with self._patched_session(response), patch(
            "agent_core.services.tools.tool_auth.emit_metric"
        ) as emit_metric:
            with pytest.raises(MCPNotConnectedError) as exc_info:
                await client._exchange_idgw_token("jwt", "ref-123", "servicenow")

        assert self._failure_reasons(emit_metric) == ["missing_token"]
        # A non-None status keeps this out of the user-reconnectable (None/404) bucket.
        assert exc_info.value.status == 200
        assert not is_user_not_connected(exc_info.value.status)

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "error,reason",
        [
            (asyncio.TimeoutError(), "timeout"),
            (aiohttp.ClientConnectionError("refused"), "network"),
        ],
    )
    async def test_exchange_transport_error_emits_failure_metric_and_propagates(self, error, reason):
        from agent_core.services.tools.mcp_client import MCPClient

        client = MCPClient(token_manager=MagicMock())

        with self._patched_session(post_side_effect=error), patch(
            "agent_core.services.tools.tool_auth.emit_metric"
        ) as emit_metric:
            with pytest.raises(type(error)):
                await client._exchange_idgw_token("jwt", "ref-123", "servicenow")

        assert self._failure_reasons(emit_metric) == [reason]

    @pytest.mark.asyncio
    async def test_exchange_network_error_propagates(self):
        """Network errors from aiohttp propagate as-is."""
        import aiohttp
        from agent_core.services.tools.mcp_client import MCPClient

        client = MCPClient(token_manager=MagicMock())

        mock_session = MagicMock()
        mock_session.post = MagicMock(side_effect=aiohttp.ClientError("Connection refused"))

        mock_aiohttp_ctx = AsyncMock()
        mock_aiohttp_ctx.__aenter__ = AsyncMock(return_value=mock_session)
        mock_aiohttp_ctx.__aexit__ = AsyncMock(return_value=False)

        with patch("aiohttp.ClientSession", return_value=mock_aiohttp_ctx):
            with pytest.raises(aiohttp.ClientError):
                await client._exchange_idgw_token(
                    access_token="user-okta-jwt",
                    ref_id="ref-123",
                    connector_id="servicenow",
                )


class TestGetToolsOktaBearer:
    """Tests for MCPClient.get_tools with auth_method='okta_bearer'."""

    @pytest.mark.asyncio
    async def test_okta_bearer_with_ref_id_calls_idgw_and_sets_x_app_token(self):
        """When ref_id is present, IDGW exchange happens and X-App-Token is set."""
        from agent_core.services.tools.mcp_client import MCPClient

        client = MCPClient(token_manager=MagicMock())

        # Mock IDGW exchange
        client._exchange_idgw_token = AsyncMock(return_value="resolved-app-token")

        # Stub schema fetch — we only assert on the connection headers it receives.
        client._get_tool_schemas = AsyncMock(return_value=([], False))

        await client.get_tools(
            tool_server_url="http://mcp-server:5000/mcp",
            injected_params={},
            auth_method="okta_bearer",
            user_context={"access_token": "user-jwt", "ref_id": "ref-456"},
            tool_server_name="servicenow",
            ref_id_name="servicenow",
        )

        # Verify IDGW was called with correct args
        client._exchange_idgw_token.assert_called_once_with(
            access_token="user-jwt",
            ref_id="ref-456",
            connector_id="servicenow",
        )

        # Verify headers flow into the (cached) schema fetch via the connection
        connection = client._get_tool_schemas.call_args[0][1]
        headers = connection["headers"]
        assert headers["Authorization"] == "Bearer user-jwt"
        assert headers["X-App-Token"] == "resolved-app-token"
        assert "X-Ref-Id" not in headers

    @pytest.mark.asyncio
    async def test_okta_bearer_without_ref_id_with_tool_server_name_raises(self):
        """When tool_server_name is set but ref_id is missing, raise MCPNotConnectedError.

        This is the user-not-connected case: a connector_id is configured (so the
        connector requires IDGW), but the user has no resolvable session for it.
        Surface as a typed error so execute_mcp_tool can return an
        anti-hallucination message naming the connector.
        """
        from agent_core.services.tools.mcp_client import MCPClient, MCPNotConnectedError

        client = MCPClient(token_manager=MagicMock())
        client._exchange_idgw_token = AsyncMock()

        with pytest.raises(MCPNotConnectedError) as exc_info:
            await client.get_tools(
                tool_server_url="http://mcp-server:5000/mcp",
                injected_params={},
                auth_method="okta_bearer",
                user_context={"access_token": "user-jwt"},
                tool_server_name="servicenow",
                ref_id_name="servicenow",
            )

        # IDGW should NOT have been called — we short-circuit before exchange
        client._exchange_idgw_token.assert_not_called()
        assert exc_info.value.connector_id == "servicenow"
        assert "ref_id" in exc_info.value.reason

    @pytest.mark.asyncio
    async def test_okta_bearer_without_any_token_raises_not_connected(self):
        """When neither user_context nor a bare access_token resolves a JWT,
        raise MCPNotConnectedError rather than a bare ValueError.

        Regression for a prod incident: a bare ValueError here fell into the
        generic except-Exception path in loader.py (never tagged
        not_connected), so execute_mcp_tool.py couldn't short-circuit and
        instead raised a confusing MCPToolNotFoundError when it later failed
        to find the tool in bound_tools.
        """
        from agent_core.services.tools.mcp_client import MCPClient, MCPNotConnectedError

        client = MCPClient(token_manager=MagicMock())
        client._exchange_idgw_token = AsyncMock()

        with pytest.raises(MCPNotConnectedError) as exc_info:
            await client.get_tools(
                tool_server_url="http://mcp-server:5000/mcp",
                injected_params={},
                auth_method="okta_bearer",
                user_context=None,
                access_token=None,
                tool_server_name="servicenow",
                ref_id_name="servicenow",
            )

        client._exchange_idgw_token.assert_not_called()
        assert exc_info.value.connector_id == "servicenow"

    @pytest.mark.asyncio
    async def test_okta_bearer_without_tool_server_name_skips_idgw(self):
        """When tool_server_name is empty, IDGW exchange is skipped."""
        from agent_core.services.tools.mcp_client import MCPClient

        client = MCPClient(token_manager=MagicMock())
        client._exchange_idgw_token = AsyncMock()
        client._get_tool_schemas = AsyncMock(return_value=([], False))

        await client.get_tools(
            tool_server_url="http://mcp-server:5000/mcp",
            injected_params={},
            auth_method="okta_bearer",
            user_context={"access_token": "user-jwt", "ref_id": "ref-456"},
            tool_server_name="",
        )

        # IDGW should NOT have been called
        client._exchange_idgw_token.assert_not_called()

    @pytest.mark.asyncio
    async def test_okta_bearer_idgw_failure_propagates(self):
        """When IDGW exchange fails, MCPNotConnectedError propagates to the caller."""
        from agent_core.services.tools.mcp_client import MCPClient, MCPNotConnectedError

        client = MCPClient(token_manager=MagicMock())
        client._exchange_idgw_token = AsyncMock(
            side_effect=MCPNotConnectedError(
                connector_id="servicenow",
                reason="IDGW token exchange failed (status=500)",
            )
        )

        with pytest.raises(MCPNotConnectedError) as exc_info:
            await client.get_tools(
                tool_server_url="http://mcp-server:5000/mcp",
                injected_params={},
                auth_method="okta_bearer",
                user_context={"access_token": "user-jwt", "ref_id": "ref-456"},
                tool_server_name="servicenow",
                ref_id_name="servicenow",
            )
        assert exc_info.value.connector_id == "servicenow"


class TestGetToolsOktaWorkload:
    """Tests for MCPClient.get_tools with auth_method='okta_workload' (Okta Managed Connection).

    okta_workload uses the AI agent workload principal private key JWT (RFC 7523)
    as actor in an RFC 8693 OBO exchange. The delegated token carries sub=user
    and act.sub=agent_workload_id so the MCP knows both who the user is and
    which agent called it.
    """

    @pytest.mark.asyncio
    async def test_workload_obo_calls_get_delegated_token_and_sets_bearer(self):
        """OktaWorkloadTokenManager.get_delegated_token called, Bearer header set."""
        from agent_core.services.tools.mcp_client import MCPClient

        mock_workload_mgr = MagicMock()
        mock_workload_mgr.get_delegated_token = AsyncMock(return_value="delegated-token-xyz")
        client = MCPClient(token_manager=MagicMock(), workload_manager=mock_workload_mgr)

        client._get_tool_schemas = AsyncMock(return_value=([], False))

        await client.get_tools(
            tool_server_url="http://rag-mcp/mcp",
            injected_params={},
            auth_method="okta_workload",
            aws_secret_name="okta-one/dev/studio-agent-workload-key",
            user_context={"access_token": "user-okta-jwt", "ref_id": "ref-1"},
        )

        mock_workload_mgr.get_delegated_token.assert_called_once_with(
            aws_secret_name="okta-one/dev/studio-agent-workload-key",
            user_access_token="user-okta-jwt",
        )
        connection = client._get_tool_schemas.call_args[0][1]
        assert connection["headers"]["Authorization"] == "Bearer delegated-token-xyz"

    @pytest.mark.asyncio
    async def test_workload_raises_when_no_user_access_token(self):
        """Missing user access_token in user_context raises ValueError."""
        from agent_core.services.tools.mcp_client import MCPClient

        client = MCPClient(token_manager=MagicMock(), workload_manager=MagicMock())

        with pytest.raises(ValueError, match="access_token"):
            await client.get_tools(
                tool_server_url="http://rag-mcp/mcp",
                injected_params={},
                auth_method="okta_workload",
                aws_secret_name="okta-one/dev/studio-agent-workload-key",
                user_context={"ref_id": "ref-1"},  # no access_token
            )

    @pytest.mark.asyncio
    async def test_workload_raises_when_no_aws_secret_name(self):
        """Missing aws_secret_name raises ValueError."""
        from agent_core.services.tools.mcp_client import MCPClient

        client = MCPClient(token_manager=MagicMock(), workload_manager=MagicMock())

        with pytest.raises(ValueError, match="aws_secret_name"):
            await client.get_tools(
                tool_server_url="http://rag-mcp/mcp",
                injected_params={},
                auth_method="okta_workload",
                # no aws_secret_name
                user_context={"access_token": "user-jwt"},
            )

    @pytest.mark.asyncio
    async def test_m2m_auth0_unaffected_by_workload_addition(self):
        """m2m_auth0 path unaffected — no workload manager interaction."""
        from agent_core.services.tools.mcp_client import MCPClient

        mock_token_mgr = AsyncMock()
        mock_token_mgr.get_token = AsyncMock(return_value="m2m-jwt")
        mock_workload_mgr = MagicMock()
        client = MCPClient(token_manager=mock_token_mgr, workload_manager=mock_workload_mgr)

        client._get_tool_schemas = AsyncMock(return_value=([], False))

        await client.get_tools(
            tool_server_url="http://mcp/mcp",
            injected_params={},
            auth_method="m2m_auth0",
            aws_secret_name="my-secret",
        )

        mock_workload_mgr.get_delegated_token.assert_not_called()
        connection = client._get_tool_schemas.call_args[0][1]
        assert connection["headers"]["Authorization"] == "Bearer m2m-jwt"
        assert "X-Litellm-User-Email" not in connection["headers"]

    @pytest.mark.asyncio
    async def test_m2m_auth0_does_not_log_unknown_auth_method(self):
        """m2m_auth0 must not fall through to the unknown auth_method branch."""
        from agent_core.services.tools.mcp_client import MCPClient

        mock_token_mgr = AsyncMock()
        mock_token_mgr.get_token = AsyncMock(return_value="m2m-jwt")
        client = MCPClient(token_manager=mock_token_mgr)
        client._get_tool_schemas = AsyncMock(return_value=([], False))

        with patch("agent_core.services.tools.tool_auth.logger") as mock_logger:
            await client.get_tools(
                tool_server_url="http://mcp/mcp",
                injected_params={},
                auth_method="m2m_auth0",
                aws_secret_name="my-secret",
            )

        warnings = [str(call.args[0]) for call in mock_logger.warning.call_args_list if call.args]
        assert not any("Unknown auth_method" in w for w in warnings)
        connection = client._get_tool_schemas.call_args[0][1]
        assert connection["headers"]["Authorization"] == "Bearer m2m-jwt"


class TestGetToolsOtherAuthMethods:
    """Verify non-okta_bearer methods are unaffected by IDGW changes."""

    @pytest.mark.asyncio
    async def test_m2m_auth0_does_not_call_idgw(self):
        """m2m_auth0 auth should never call IDGW."""
        from agent_core.services.tools.mcp_client import MCPClient

        mock_token_mgr = AsyncMock()
        mock_token_mgr.get_token = AsyncMock(return_value="m2m-jwt-token")
        client = MCPClient(token_manager=mock_token_mgr)
        client._exchange_idgw_token = AsyncMock()
        client._get_tool_schemas = AsyncMock(return_value=([], False))

        await client.get_tools(
            tool_server_url="http://mcp-server:5000/mcp",
            injected_params={},
            auth_method="m2m_auth0",
            aws_secret_name="my-secret",
            tool_server_name="workday-mcp",
        )

        client._exchange_idgw_token.assert_not_called()

    @pytest.mark.asyncio
    async def test_none_auth_does_not_call_idgw(self):
        """auth_method='none' should never call IDGW."""
        from agent_core.services.tools.mcp_client import MCPClient

        client = MCPClient(token_manager=MagicMock())
        client._exchange_idgw_token = AsyncMock()
        client._get_tool_schemas = AsyncMock(return_value=([], False))

        await client.get_tools(
            tool_server_url="http://mcp-server:5000/mcp",
            injected_params={},
            auth_method="none",
            tool_server_name="some-server",
        )

        client._exchange_idgw_token.assert_not_called()


class TestGetToolsSsrfValidation:
    """get_tools must reject an unsafe tool_server_url before fetching or
    attaching ANY live credential — not merely before opening the connection.
    This is the credential-exfiltration-prevention property the ticket cares
    about (Instance B follow-up to BTGAI-2754)."""

    UNSAFE_URL = "http://169.254.169.254/mcp"

    @pytest.mark.asyncio
    async def test_unsafe_url_rejected_before_m2m_token_fetch(self):
        from agent_core.services.tools.mcp_client import MCPClient
        from agent_core.utils.ssrf_guard import UnsafeUrlError

        mock_token_mgr = AsyncMock()
        mock_token_mgr.get_token = AsyncMock(return_value="m2m-jwt")
        client = MCPClient(token_manager=mock_token_mgr)
        client._get_tool_schemas = AsyncMock(return_value=([], False))

        with pytest.raises(UnsafeUrlError):
            await client.get_tools(
                tool_server_url=self.UNSAFE_URL,
                injected_params={},
                auth_method="m2m_auth0",
                aws_secret_name="my-secret",
            )

        mock_token_mgr.get_token.assert_not_called()
        client._get_tool_schemas.assert_not_called()

    @pytest.mark.asyncio
    async def test_unsafe_url_rejected_before_okta_workload_delegated_token_fetch(self):
        from agent_core.services.tools.mcp_client import MCPClient
        from agent_core.utils.ssrf_guard import UnsafeUrlError

        mock_workload_mgr = MagicMock()
        mock_workload_mgr.get_delegated_token = AsyncMock(return_value="delegated-token")
        client = MCPClient(token_manager=MagicMock(), workload_manager=mock_workload_mgr)
        client._get_tool_schemas = AsyncMock(return_value=([], False))

        with pytest.raises(UnsafeUrlError):
            await client.get_tools(
                tool_server_url=self.UNSAFE_URL,
                injected_params={},
                auth_method="okta_workload",
                aws_secret_name="okta-one/dev/studio-agent-workload-key",
                user_context={"access_token": "user-okta-jwt", "ref_id": "ref-1"},
            )

        mock_workload_mgr.get_delegated_token.assert_not_called()
        client._get_tool_schemas.assert_not_called()

    @pytest.mark.asyncio
    async def test_unsafe_url_rejected_before_okta_bearer_idgw_exchange(self):
        from agent_core.services.tools.mcp_client import MCPClient
        from agent_core.utils.ssrf_guard import UnsafeUrlError

        client = MCPClient(token_manager=MagicMock())
        client._exchange_idgw_token = AsyncMock(return_value="resolved-app-token")
        client._get_tool_schemas = AsyncMock(return_value=([], False))

        with pytest.raises(UnsafeUrlError):
            await client.get_tools(
                tool_server_url=self.UNSAFE_URL,
                injected_params={},
                auth_method="okta_bearer",
                user_context={"access_token": "user-jwt", "ref_id": "ref-456"},
                tool_server_name="servicenow",
                ref_id_name="servicenow",
            )

        # The end user's own token must never be exchanged/forwarded.
        client._exchange_idgw_token.assert_not_called()
        client._get_tool_schemas.assert_not_called()

    @pytest.mark.asyncio
    async def test_unsafe_url_rejected_before_api_key_secret_fetch(self):
        from agent_core.services.tools.mcp_client import MCPClient
        from agent_core.utils.ssrf_guard import UnsafeUrlError

        client = MCPClient(token_manager=MagicMock())
        client._get_tool_schemas = AsyncMock(return_value=([], False))

        with patch("agent_core.core.secrets.SecretsManager") as mock_sm_cls:
            mock_sm = MagicMock()
            mock_sm.get_secret = MagicMock(return_value={})
            mock_sm_cls.return_value = mock_sm

            with pytest.raises(UnsafeUrlError):
                await client.get_tools(
                    tool_server_url=self.UNSAFE_URL,
                    injected_params={},
                    auth_method="api_key",
                    aws_secret_name="my-api-key-secret",
                )

            mock_sm_cls.assert_not_called()
        client._get_tool_schemas.assert_not_called()

    @pytest.mark.asyncio
    async def test_unsafe_url_rejected_regardless_of_auth_method_none(self):
        """Rejection isn't gated behind any auth branch — it's the first
        statement in get_tools, so even auth_method='none' is rejected."""
        from agent_core.services.tools.mcp_client import MCPClient
        from agent_core.utils.ssrf_guard import UnsafeUrlError

        client = MCPClient(token_manager=MagicMock())
        client._get_tool_schemas = AsyncMock(return_value=([], False))

        with pytest.raises(UnsafeUrlError):
            await client.get_tools(
                tool_server_url=self.UNSAFE_URL,
                injected_params={},
                auth_method="none",
            )

        client._get_tool_schemas.assert_not_called()

    @pytest.mark.asyncio
    async def test_safe_url_still_reaches_get_tool_schemas(self):
        """Regression guard against over-blocking legitimate servers."""
        from agent_core.services.tools.mcp_client import MCPClient

        client = MCPClient(token_manager=MagicMock())
        client._get_tool_schemas = AsyncMock(return_value=([], False))

        await client.get_tools(
            tool_server_url="https://mcp.example.com/mcp",
            injected_params={},
            auth_method="none",
        )

        client._get_tool_schemas.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_tool_schemas_revalidates_before_create_session(self):
        """The second checkpoint (immediately before create_session) is real,
        not just a duplicate of the first — defends against a future refactor
        that removes it while get_tools' own check stays in place."""
        from agent_core.services.tools import mcp_client as client_mod
        from agent_core.utils.ssrf_guard import UnsafeUrlError

        client_mod._schema_cache.clear()
        client = client_mod.MCPClient(token_manager=MagicMock())

        try:
            with patch(
                "agent_core.services.tools.mcp_client.assert_safe_url",
                side_effect=UnsafeUrlError("rejected at recheck"),
            ), patch(
                "agent_core.services.tools.mcp_client.create_session"
            ) as mock_create_session:
                with pytest.raises(UnsafeUrlError):
                    await client._get_tool_schemas(
                        "https://mcp.example.com/mcp",
                        {"url": "https://mcp.example.com/mcp", "headers": {}},
                    )
            mock_create_session.assert_not_called()
        finally:
            client_mod._schema_cache.clear()


class TestSchemaCache:
    """Per-URL schema cache short-circuits tools/list after the first call,
    while still rebuilding LangChain tools per request (no cached header bleed)."""

    @pytest.mark.asyncio
    async def test_second_call_within_ttl_skips_tools_list(self):
        from agent_core.services.tools import mcp_client as client_mod
        from agent_core.services.tools.mcp_client import MCPClient

        client_mod._schema_cache.clear()
        client = MCPClient(token_manager=MagicMock())

        # One page of one schema, no pagination.
        mock_session = MagicMock()
        mock_session.initialize = AsyncMock()
        page = MagicMock()
        page.tools = [MagicMock()]
        page.nextCursor = None
        mock_session.list_tools = AsyncMock(return_value=page)

        session_cm = AsyncMock()
        session_cm.__aenter__ = AsyncMock(return_value=mock_session)
        session_cm.__aexit__ = AsyncMock(return_value=False)

        url = "http://cache-test-mcp/mcp"
        try:
            with patch(
                "agent_core.services.tools.mcp_client.create_session",
                return_value=session_cm,
            ) as mock_cs, patch(
                "agent_core.services.tools.mcp_client.convert_mcp_tool_to_langchain_tool",
                side_effect=lambda *a, **k: MagicMock(),
            ) as mock_conv:
                tools1 = await client.get_tools(url, injected_params={}, auth_method="none")
                tools2 = await client.get_tools(url, injected_params={}, auth_method="none")

            # tools/list session opened only once — second call served from cache.
            assert mock_cs.call_count == 1
            # Fresh LangChain tools built on BOTH calls (schema cached, not tools).
            assert mock_conv.call_count == 2
            assert len(tools1) == 1 and len(tools2) == 1
        finally:
            client_mod._schema_cache.clear()
