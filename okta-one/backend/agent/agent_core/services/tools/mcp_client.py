"""
MCP Client - Connect to MCP servers and convert tools to LangChain format.

Responsibilities:
  - Connect to MCP servers via streamable HTTP transport
  - Auth per tool_server: none, m2m_auth0, okta_bearer, or api_key
    (driven by agent_tools.auth_method column in DB)
  - Fetch tool schemas from each MCP server
  - Convert MCP tools → LangChain BaseTool objects (via langchain-mcp-adapters)
  - Parameter injection: hide infra params from LLM, auto-inject at call time
    e.g. user_id, tenant_id, internal API keys - LLM never sees these

Key: this is called LAZILY from load_skill node, not at app startup.
Auth methods:
  none        → no Authorization header
  m2m_auth0   → Auth0TokenManager → client_credentials JWT (aws_secret_name from DB)
  okta_bearer → user's Okta access token forwarded from Runtime[UserContext]
  api_key     → custom headers fetched from AWS Secrets Manager
"""
import time
from typing import Any, Optional

from observability import get_logger

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.sessions import create_session
from langchain_mcp_adapters.tools import convert_mcp_tool_to_langchain_tool

from agent_core.services.auth0_token_manager import Auth0TokenManager
from agent_core.services.okta_workload_token_manager import OktaWorkloadTokenManager
from agent_core.services.tools.tool_auth import MCPNotConnectedError, ToolAuthResolver
from agent_core.utils.ssrf_guard import UnsafeUrlError, assert_safe_url

logger = get_logger(__name__)

# Per-URL cache of raw MCP tool SCHEMAS (the tools/list result). Schemas are a
# property of the server, not the caller, so they are safe to share across users
# and turns — no auth headers ever enter this cache (those live in `connection`,
# rebuilt per request). This removes the tools/list round-trip from every ReAct
# iteration after the first. TTL bounds staleness if a server redeploys with a
# changed tool catalog. Value: (expiry_monotonic, list[MCPTool]).
_SCHEMA_CACHE_TTL_SECONDS = 600
_schema_cache: dict[str, tuple[float, list]] = {}


class MCPClient:
    """Lazy MCP client — connections opened per-skill, not at startup."""

    def __init__(
        self,
        token_manager: Optional[Auth0TokenManager] = None,
        workload_manager: Optional[OktaWorkloadTokenManager] = None,
    ):
        self._token_manager = token_manager or Auth0TokenManager()
        self._workload_manager = workload_manager or OktaWorkloadTokenManager()
        logger.info("MCPClient initialized (no connections yet)")

    async def get_tools(
        self,
        tool_server_url: str,
        injected_params: dict,
        auth_method: str = "m2m_auth0",
        aws_secret_name: Optional[str] = None,
        access_token: Optional[str] = None,
        user_context: Optional[dict] = None,
        tool_server_name: str = "",
        ref_id_name: str = "",
    ) -> list[BaseTool]:
        """
        Connect to one MCP server and return its tools as LangChain BaseTool objects.

        Auth is driven by auth_method (from agent_tools.auth_method in DB):
          none        → no auth headers
          m2m_auth0   → Auth0 M2M JWT via aws_secret_name
          okta_bearer → user's Okta access token + IDGW exchange for X-App-Token
          api_key     → custom headers from AWS Secrets Manager

        injected_params: params to auto-inject at call time (hidden from LLM schema)
        user_context: dict with access_token and ref_id for okta_bearer auth
        tool_server_name: MCP server identifier (used only for logging)
        ref_id_name: connector_id passed to IDGW resolve-token (DB column
            agent_tools.ref_id_name). Required for okta_bearer; if empty,
            IDGW exchange is skipped and the tool call goes through with
            only the user JWT.
        """
        try:
            await assert_safe_url(tool_server_url)
        except UnsafeUrlError as error:
            logger.warning(
                "MCP tool server URL failed SSRF validation - refusing to fetch credentials or connect",
                event_type="mcp_ssrf_rejected",
                tool_server_url=tool_server_url,
                tool_server_name=tool_server_name,
                error=str(error),
            )
            raise

        headers = await self._get_auth_headers(
            tool_server_url=tool_server_url,
            auth_method=auth_method,
            aws_secret_name=aws_secret_name,
            access_token=access_token,
            user_context=user_context,
            tool_server_name=tool_server_name,
            ref_id_name=ref_id_name,
        )

        # Per-server connection config for THIS request — carries the auth headers
        # resolved above. This is never cached; only the tool schemas are.
        server_name = tool_server_url.rstrip("/").rsplit("/", 1)[-1] or "mcp-server"
        connection = {
            "url": tool_server_url,
            "transport": "streamable_http",
            "headers": headers,
        }

        # Tool schemas come from the per-URL TTL cache (or one tools/list call on
        # a miss). Schemas are server-global, so sharing them across users is safe.
        mcp_tools, from_cache = await self._get_tool_schemas(tool_server_url, connection)

        # Build LangChain tools from schemas + this request's connection. Passing
        # session=None + connection mirrors MultiServerMCPClient: each tool opens
        # an ephemeral session (with THESE headers) per ainvoke. The cached schema
        # objects are never mutated — fresh tool objects are built every call.
        tools: list[BaseTool] = [
            convert_mcp_tool_to_langchain_tool(
                None, t, connection=connection, server_name=server_name
            )
            for t in mcp_tools
        ]

        # Wrap tools with injected params if any
        if injected_params:
            tools = [_wrap_tool_with_injected_params(t, injected_params) for t in tools]

        logger.info("Tool server connected",
            event_type="tool_server_connect",
            tool_server_url=tool_server_url,
            schema_cache_hit=from_cache,
            tools_loaded=len(tools),
            tool_names=[t.name for t in tools])
        return tools

    async def _get_tool_schemas(
        self, tool_server_url: str, connection: dict
    ) -> tuple[list, bool]:
        """Return raw MCP tool schemas for a server, via a per-URL TTL cache.

        Schemas (name/description/inputSchema) are a property of the server, not
        the caller — safe to cache and share across users. On a miss, opens ONE
        session to run tools/list (handling cursor pagination) and stores the
        result. The per-request auth headers in `connection` are never cached.

        Returns (schemas, from_cache).
        """
        now = time.monotonic()
        cached = _schema_cache.get(tool_server_url)
        if cached and now < cached[0]:
            return cached[1], True

        await assert_safe_url(tool_server_url)

        mcp_start = time.time()
        schemas: list = []
        async with create_session(connection) as session:
            await session.initialize()
            cursor = None
            while True:
                page = await session.list_tools(cursor=cursor)
                if page.tools:
                    schemas.extend(page.tools)
                cursor = page.nextCursor
                if not cursor:
                    break
        latency_ms = round((time.time() - mcp_start) * 1000)

        _schema_cache[tool_server_url] = (now + _SCHEMA_CACHE_TTL_SECONDS, schemas)
        logger.info(
            "MCP tools/list (schema cache miss)",
            event_type="mcp_schema_list",
            tool_server_url=tool_server_url,
            latency_ms=latency_ms,
            schemas_loaded=len(schemas),
        )
        return schemas, False

    async def close(self):
        """No-op — MultiServerMCPClient does not hold persistent sessions.

        Kept for API compatibility with callers (e.g. ServiceContainer.close).
        """
        logger.debug("MCPClient.close() — no persistent sessions to release")

    async def _get_auth_headers(
        self,
        **kwargs,
    ) -> dict[str, str]:
        """Delegate shared header resolution while keeping the IDGW hook stable."""
        resolver = ToolAuthResolver(
            token_manager=self._token_manager,
            workload_manager=self._workload_manager,
        )
        return await resolver.get_headers_mcp(
            **kwargs,
            idgw_exchange=self._exchange_idgw_token,
        )

    async def _exchange_idgw_token(
        self,
        access_token: str,
        ref_id: str,
        connector_id: str,
    ) -> str:
        resolver = ToolAuthResolver(
            token_manager=self._token_manager,
            workload_manager=self._workload_manager,
        )
        return await resolver._exchange_idgw_token(access_token, ref_id, connector_id)


def _wrap_tool_with_injected_params(tool: BaseTool, injected_params: dict) -> BaseTool:
    """
    Wrap a BaseTool so that injected_params provide defaults but LLM values take precedence.
    Injected params are hidden from LLM-facing schema and only used for missing keys.
    """
    if not injected_params:
        return tool

    original_invoke = tool.invoke

    def patched_invoke(input_data, *args, **kwargs):
        if isinstance(input_data, dict) and input_data.get("type") == "tool_call":
            merged = {
                **input_data,
                "args": {**injected_params, **input_data.get("args", {})},
            }
        elif isinstance(input_data, dict):
            merged = {**injected_params, **input_data}
        else:
            merged = input_data
        return original_invoke(merged, *args, **kwargs)

    # Pydantic v2 BaseTool rejects direct attribute assignment for undeclared
    # fields. object.__setattr__ bypasses model validation — required since
    # langchain-core 1.x.
    object.__setattr__(tool, "invoke", patched_invoke)

    if hasattr(tool, "ainvoke"):
        original_ainvoke = tool.ainvoke

        async def patched_ainvoke(input_data, *args, **kwargs):
            if isinstance(input_data, dict) and input_data.get("type") == "tool_call":
                merged = {
                    **input_data,
                    "args": {**injected_params, **input_data.get("args", {})},
                }
            elif isinstance(input_data, dict):
                merged = {**injected_params, **input_data}
            else:
                merged = input_data
            return await original_ainvoke(merged, *args, **kwargs)

        object.__setattr__(tool, "ainvoke", patched_ainvoke)

    # Hide injected params from LLM-facing schema
    if hasattr(tool, "args_schema") and tool.args_schema:
        try:
            from pydantic import create_model

            # Get original schema fields
            original_fields = tool.args_schema.model_fields

            # Filter out injected param fields
            visible_fields = {
                name: (field.annotation, field)
                for name, field in original_fields.items()
                if name not in injected_params
            }

            # Create new schema without injected fields
            if visible_fields and len(visible_fields) < len(original_fields):
                new_schema = create_model(
                    f"{tool.args_schema.__name__}_Filtered",
                    **visible_fields
                )
                tool.args_schema = new_schema
                logger.debug(
                    f"Hidden {len(injected_params)} injected params from {tool.name} schema",
                    hidden_params=list(injected_params.keys())
                )
        except Exception as e:
            logger.warning(f"Could not filter schema for {tool.name}: {e}")

    return tool
