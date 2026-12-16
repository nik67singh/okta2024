"""
Skill Loader - Lazy-loads everything needed to execute a skill.

Called ONLY after the router has selected a skill.
Responsibilities:
  1. Load system prompt from LangSmith by prompt_name
  2. Load chain with model from LangSmith (prompt + model) — PRIMARY LLM source
  3. Connect to MCP servers and fetch tool schemas
  4. Inject hidden parameters into tools (auth tokens, env-specific URLs)

This is the most expensive node - MCP connections happen here, not at startup.
"""
from observability import get_logger
from typing import Any, Optional

from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.services.tools.mcp_client import MCPClient, MCPNotConnectedError
from agent_core.services.prompts import PromptService
from agent_core.utils.ssrf_guard import UnsafeUrlError

logger = get_logger(__name__)


class SkillLoader:
    def __init__(
        self,
        mcp_client: Optional[MCPClient] = None,
        prompt_service: Optional[PromptService] = None,
    ):
        self.mcp_client = mcp_client or MCPClient()
        self.prompt_service = prompt_service or PromptService()
        logger.info("SkillLoader initialized")

    async def load_prompt(self, prompt_name: str) -> str:
        """
        Fetch system prompt from LangSmith hub by name.
        Falls back to a default prompt if LangSmith fetch fails.
        """
        prompt = await self.prompt_service.get_prompt(prompt_name)
        logger.info(f"Loaded prompt '{prompt_name}' ({len(prompt)} chars)")
        return prompt

    async def load_prompt_with_model(self, prompt_name: str) -> tuple[str, Optional[Any]]:
        """
        Fetch the prompt text for a skill from LangSmith Hub.

        The second tuple element is always None — a model serialized into a
        LangSmith commit is ignored so every node resolves its LLM through
        ``_get_or_create_llm()`` and keeps LiteLLM provider selection.

        Args:
            prompt_name: Name of the prompt in LangSmith Hub.

        Returns:
            Tuple of ``(prompt_text, None)``. Falls back to the text-only pull
            if the chain pull fails.
        """
        chain = await self.prompt_service.pull_chain_with_model(prompt_name)

        if chain is not None:
            prompt_text = PromptService.extract_prompt_from_chain(chain)

            if prompt_text:
                logger.info(f"Loaded prompt '{prompt_name}': {len(prompt_text)} chars")
                return prompt_text, None

        # Fallback: text-only prompt, no model
        logger.info(f"Falling back to text-only prompt for '{prompt_name}'")
        prompt_text = await self.load_prompt(prompt_name)
        return prompt_text, None

    async def load_tools_with_server_map(
        self,
        tool_configs: list[dict],
        access_token: Optional[str] = None,
        user_context: Optional[dict] = None,
    ) -> tuple[list[Any], dict[str, str], list[dict]]:
        """Like load_tools() but also returns {tool.name: tool_server_name} mapping
        and a list of servers whose connection failed.

        The mapping enables callers (e.g. execute_mcp_tool) to log which MCP server
        owns each tool without re-querying the server configs.

        failed_servers is a list of dicts with keys: server_name, server_url,
        requested_tools, error. It lets callers surface the failure to the LLM
        so it does not silently lose tools and then hallucinate the action.
        """
        all_tools: list[Any] = []
        tool_to_server: dict[str, str] = {}
        failed_servers: list[dict] = []

        # Group tool_configs by server URL to avoid duplicate connections
        from collections import defaultdict
        import os
        server_groups: dict[str, list[dict]] = defaultdict(list)

        # LOCAL_MCP_URL_OVERRIDES: comma-separated list of "original_url=replacement_url"
        # pairs. Set in backend/agent/.env to redirect prod MCP URLs to local servers
        # without changing the DB. Example:
        #   LOCAL_MCP_URL_OVERRIDES=http://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/udp/rag/mcp=http://localhost:8080/udp/rag/mcp
        _url_overrides: dict[str, str] = {}
        _raw = os.getenv("LOCAL_MCP_URL_OVERRIDES", "")
        for pair in _raw.split(","):
            pair = pair.strip()
            if "=" in pair:
                orig, local = pair.split("=", 1)
                _url_overrides[orig.strip()] = local.strip()

        for tc in tool_configs:
            tool_server_url = tc.get("tool_server_url", "")
            if not tool_server_url:
                logger.warning(f"Skipping tool config with no tool_server_url: {tc.get('tool_name', '?')}")
                continue
            if tool_server_url in _url_overrides:
                overridden = _url_overrides[tool_server_url]
                logger.info(f"LOCAL_MCP_URL_OVERRIDES: {tool_server_url} → {overridden}")
                tc = {**tc, "tool_server_url": overridden}
                tool_server_url = overridden
            server_groups[tool_server_url].append(tc)

        # Connect to each unique server once
        for tool_server_url, configs in server_groups.items():
            # Validate all tools from same server use consistent auth_method
            auth_methods = {tc.get("auth_method", "m2m_auth0") for tc in configs}
            if len(auth_methods) > 1:
                tool_names = [tc.get("tool_name", "?") for tc in configs]
                raise ValueError(
                    f"Conflicting auth_methods for {tool_server_url}: {auth_methods}. "
                    f"All tools from same MCP server must use same auth. Tools: {tool_names}"
                )

            first_config = configs[0]
            server_name = first_config.get("tool_server_name", "")
            ref_id_name = first_config.get("ref_id_name", "")
            requested_tool_names_list = [tc.get("tool_name") for tc in configs if tc.get("tool_name")]

            try:
                # Get ALL tools from this MCP server
                tools = await self.mcp_client.get_tools(
                    tool_server_url=tool_server_url,
                    injected_params=first_config.get("injected_params", {}),
                    auth_method=first_config.get("auth_method", "m2m_auth0"),
                    aws_secret_name=first_config.get("aws_secret_name"),
                    access_token=access_token,
                    user_context=user_context,
                    tool_server_name=server_name,
                    ref_id_name=ref_id_name,
                )

                # Filter to only requested tools if tool_name is specified
                requested_tool_names = set(requested_tool_names_list)

                if requested_tool_names:
                    # Filter: only include tools that match requested names
                    filtered_tools = [t for t in tools if t.name in requested_tool_names]

                    if len(filtered_tools) < len(requested_tool_names):
                        found_names = {t.name for t in filtered_tools}
                        missing = requested_tool_names - found_names
                        logger.warning(
                            f"Some requested tools not found on server {tool_server_url}: {missing}"
                        )

                    all_tools.extend(filtered_tools)
                    for t in filtered_tools:
                        tool_to_server[t.name] = server_name
                    logger.info(
                        f"Loaded {len(filtered_tools)}/{len(tools)} tools from {tool_server_url} "
                        f"(filtered to: {[t.name for t in filtered_tools]})"
                    )
                else:
                    # No filtering - load all tools
                    all_tools.extend(tools)
                    for t in tools:
                        tool_to_server[t.name] = server_name
                    logger.info(f"Loaded {len(tools)} tools from {tool_server_url}")

            except MCPNotConnectedError as e:
                # Connector not connected for this user/session. Tag the entry so
                # downstream nodes (execute_mcp_tool) can surface a precise
                # anti-hallucination message naming the connector instead of the
                # generic "tool unavailable" fallback.
                failed_servers.append({
                    "server_name": server_name,
                    "server_url": tool_server_url,
                    "requested_tools": requested_tool_names_list,
                    "error": str(e),
                    "error_code": e.error_code.value,
                    "not_connected": True,
                    "connector_id": e.connector_id,
                    "not_connected_reason": e.reason,
                    "status": e.status,
                })
            except Exception as e:
                if isinstance(e, UnsafeUrlError):
                    default_code = ErrorCode.MCP_UNSAFE_URL
                else:
                    default_code = ErrorCode.MCP_LOAD_FAILED
                fields = error_log_fields(e, default_code=default_code)
                logger.exception(
                    "Failed to load tools from MCP server",
                    event_type="mcp_load",
                    tool_server_url=tool_server_url,
                    server_name=server_name,
                    **fields,
                )
                failed_servers.append({
                    "server_name": server_name,
                    "server_url": tool_server_url,
                    "requested_tools": requested_tool_names_list,
                    "error": fields["error"],
                    "error_code": fields["error_code"],
                })

        logger.info(
            f"Total tools loaded: {len(all_tools)}; failed servers: {len(failed_servers)}"
        )
        return all_tools, tool_to_server, failed_servers

    async def load_tools(
        self,
        tool_configs: list[dict],
        access_token: Optional[str] = None,
        user_context: Optional[dict] = None,
    ) -> list[Any]:
        """Connect to MCP servers and return LangChain BaseTool objects.

        See load_tools_with_server_map() for full documentation.
        Returns only the tools list (no server mapping) for callers that don't need it.
        """
        tools, _, _ = await self.load_tools_with_server_map(
            tool_configs, access_token=access_token, user_context=user_context
        )
        return tools
