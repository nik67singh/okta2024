"""Tests for /api/tools/discover, driven through the real `discover_mcp_tools` route function.

The SSRF destination guard is covered in tests/test_ssrf_guard.py. These tests cover what the
route sends to the MCP server and how it turns the reply into tools, with only DNS and httpx faked.
"""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi import HTTPException

from schemas import DiscoverToolsRequest
from tools import discover_mcp_tools

PUBLIC_IP = [(2, 1, 6, "", ("93.184.216.34", 443))]
MCP_URL = "https://mcp.example.com/mcp"


def _response(status=200, body=None, *, text=None):
    resp = MagicMock()
    resp.status_code = status
    resp.text = text if text is not None else json.dumps(body)
    if text is not None:
        try:
            resp.json.return_value = json.loads(text)
        except ValueError:
            resp.json.side_effect = ValueError("not json")
    else:
        resp.json.return_value = body
    return resp


def _client(*responses, post_error=None):
    client = AsyncMock()
    client.post = AsyncMock(side_effect=post_error) if post_error else AsyncMock(side_effect=list(responses))
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    return client


async def _discover(*clients, authorization=None, **request_fields):
    request_fields.setdefault("mcpUrl", MCP_URL)
    request_fields.setdefault("authMethod", "none")
    with patch("socket.getaddrinfo", return_value=PUBLIC_IP), patch(
        "httpx.AsyncClient", side_effect=list(clients)
    ):
        return await discover_mcp_tools(
            DiscoverToolsRequest(**request_fields), request=MagicMock(), authorization=authorization
        )


def _tools_list(*tools):
    return {"jsonrpc": "2.0", "id": 1, "result": {"tools": list(tools)}}


class TestRequestSentToTheServer:
    async def test_posts_a_jsonrpc_tools_list_accepting_json_and_sse(self):
        client = _client(_response(body=_tools_list()))
        await _discover(client)

        (url,), kwargs = client.post.await_args
        assert url == MCP_URL
        assert kwargs["json"] == {"jsonrpc": "2.0", "method": "tools/list", "id": 1}
        assert "text/event-stream" in kwargs["headers"]["Accept"]
        assert "application/json" in kwargs["headers"]["Accept"]

    async def test_trailing_slash_is_stripped_from_the_url(self):
        client = _client(_response(body=_tools_list()))
        await _discover(client, mcpUrl=MCP_URL + "/")
        assert client.post.await_args.args[0] == MCP_URL


class TestResponseParsing:
    async def test_plain_json_tools_are_returned_with_the_server_name(self):
        client = _client(_response(body=_tools_list({"name": "search", "description": "Find things"})))
        result = await _discover(client)

        assert [(t.name, t.description) for t in result.tools] == [("search", "Find things")]
        assert result.serverName == "mcp"

    async def test_sse_reply_is_parsed(self):
        payload = _tools_list({"name": "search"})
        client = _client(_response(text=f"event: message\ndata: {json.dumps(payload)}\n\n"))
        result = await _discover(client)
        assert [t.name for t in result.tools] == ["search"]

    async def test_sse_skips_a_malformed_data_line_and_uses_the_next(self):
        payload = _tools_list({"name": "search"})
        client = _client(_response(text=f"data: not-json\ndata: {json.dumps(payload)}\n"))
        result = await _discover(client)
        assert [t.name for t in result.tools] == ["search"]

    async def test_unparseable_reply_yields_no_tools(self):
        client = _client(_response(text="nothing useful here"))
        result = await _discover(client)
        assert result.tools == []

    async def test_top_level_tools_list_is_accepted(self):
        client = _client(_response(body={"tools": [{"name": "legacy"}]}))
        result = await _discover(client)
        assert [t.name for t in result.tools] == ["legacy"]

    async def test_required_scope_comes_from_the_annotation(self):
        client = _client(_response(body=_tools_list(
            {"name": "scoped", "annotations": {"x-required-scope": "rag:search"}},
            {"name": "plain", "annotations": {}},
            {"name": "bare"},
        )))
        result = await _discover(client)
        assert {t.name: t.requiredScope for t in result.tools} == {
            "scoped": "rag:search", "plain": None, "bare": None,
        }


class TestAuthMethods:
    async def test_none_sends_no_credentials(self):
        client = _client(_response(body=_tools_list()))
        await _discover(client, authorization="Bearer caller-token")
        headers = client.post.await_args.kwargs["headers"]
        assert "Authorization" not in headers and "x-api-key" not in headers

    async def test_api_key_is_sent_as_x_api_key(self):
        client = _client(_response(body=_tools_list()))
        await _discover(client, authMethod="api_key", apiKey="k-123")
        assert client.post.await_args.kwargs["headers"]["x-api-key"] == "k-123"

    async def test_api_key_method_requires_a_key(self):
        with pytest.raises(HTTPException) as exc:
            await _discover(_client(), authMethod="api_key")
        assert exc.value.status_code == 400

    @pytest.mark.parametrize("header", ["Bearer caller-token", "caller-token"])
    async def test_okta_bearer_forwards_the_callers_token(self, header):
        client = _client(_response(body=_tools_list()))
        await _discover(client, authMethod="okta_bearer", authorization=header)
        assert client.post.await_args.kwargs["headers"]["Authorization"] == "Bearer caller-token"

    @pytest.mark.parametrize("method", ["okta_workload", "not-a-method"])
    async def test_unsupported_auth_method_is_rejected_not_sent_unauthenticated(self, method):
        client = _client(_response(body=_tools_list()))
        with pytest.raises(HTTPException) as exc:
            await _discover(client, authMethod=method)
        assert exc.value.status_code == 400
        client.post.assert_not_awaited()

    async def test_okta_agent_delegated_cannot_be_discovered_and_sends_nothing(self):
        client = _client(_response(body=_tools_list()))
        with pytest.raises(HTTPException) as exc:
            await _discover(client, authMethod="okta_agent_delegated", authorization="Bearer caller-token")
        assert exc.value.status_code == 400
        assert "okta_agent_delegated" in exc.value.detail
        client.post.assert_not_awaited()

    async def test_okta_bearer_requires_the_authorization_header(self):
        with pytest.raises(HTTPException) as exc:
            await _discover(_client(), authMethod="okta_bearer")
        assert exc.value.status_code == 401

    async def test_m2m_fetches_a_token_then_uses_it_against_the_server(self):
        token_client = _client(_response(body={"access_token": "m2m-token"}))
        mcp_client = _client(_response(body=_tools_list()))
        await _discover(
            token_client, mcp_client,
            authMethod="m2m_auth0", auth0ClientId="cid", auth0ClientSecret="sec",
            auth0TokenUrl="https://tenant.example.com/oauth/token", auth0Audience="aud",
        )

        token_call = token_client.post.await_args
        assert token_call.args[0] == "https://tenant.example.com/oauth/token"
        assert token_call.kwargs["json"] == {
            "grant_type": "client_credentials", "client_id": "cid",
            "client_secret": "sec", "audience": "aud",
        }
        assert mcp_client.post.await_args.kwargs["headers"]["Authorization"] == "Bearer m2m-token"

    async def test_m2m_requires_all_credentials(self):
        with pytest.raises(HTTPException) as exc:
            await _discover(_client(), authMethod="m2m_auth0", auth0ClientId="cid")
        assert exc.value.status_code == 400

    async def test_m2m_token_url_must_be_https(self):
        with pytest.raises(HTTPException) as exc:
            await _discover(
                _client(), authMethod="m2m_auth0", auth0ClientId="cid", auth0ClientSecret="sec",
                auth0TokenUrl="http://tenant.example.com/oauth/token",
            )
        assert exc.value.status_code == 400

    async def test_m2m_token_failure_is_502_and_never_calls_the_server(self):
        token_client = _client(_response(status=401, text="denied"))
        mcp_client = _client()
        with pytest.raises(HTTPException) as exc:
            await _discover(
                token_client, mcp_client, authMethod="m2m_auth0", auth0ClientId="cid",
                auth0ClientSecret="sec", auth0TokenUrl="https://tenant.example.com/oauth/token",
            )
        assert exc.value.status_code == 502
        mcp_client.post.assert_not_awaited()


class TestInputSchemaExtraction:
    """Discovery preserves the MCP inputSchema used by Studio's tool table."""

    async def test_input_schema_is_preserved_from_discovery_response(self):
        schema = {
            "type": "object",
            "properties": {
                "incident_id": {
                    "type": "string",
                    "description": "Incident to retrieve",
                }
            },
            "required": ["incident_id"],
        }
        client = _client(
            _response(
                body=_tools_list(
                    {
                        "name": "get_incident",
                        "description": "Retrieve an incident",
                        "inputSchema": schema,
                    }
                )
            )
        )

        result = await _discover(client)

        assert result.tools[0].inputSchema == schema


class TestErrorMapping:
    async def test_non_200_from_the_server_is_502(self):
        with pytest.raises(HTTPException) as exc:
            await _discover(_client(_response(status=500, text="boom")))
        assert exc.value.status_code == 502

    async def test_jsonrpc_error_is_502(self):
        with pytest.raises(HTTPException) as exc:
            await _discover(_client(_response(body={"error": {"code": -32601, "message": "nope"}})))
        assert exc.value.status_code == 502

    async def test_connect_error_is_502(self):
        with pytest.raises(HTTPException) as exc:
            await _discover(_client(post_error=httpx.ConnectError("refused")))
        assert exc.value.status_code == 502

    async def test_timeout_is_504(self):
        with pytest.raises(HTTPException) as exc:
            await _discover(_client(post_error=httpx.ReadTimeout("slow")))
        assert exc.value.status_code == 504

    async def test_unexpected_failure_is_500(self):
        with pytest.raises(HTTPException) as exc:
            await _discover(_client(post_error=RuntimeError("bug")))
        assert exc.value.status_code == 500
