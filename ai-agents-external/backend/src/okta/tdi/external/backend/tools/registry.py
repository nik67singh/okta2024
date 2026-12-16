from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Awaitable, Callable

from async_lru import alru_cache
from langchain_core.tools import BaseTool, Tool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.sessions import Connection as MCPConnection

from okta.tdi.external.common.env import Env


@dataclass(frozen=True)
class ToolProfile:
    """
    The profiles hierarchy matches state of persisted skill_tool DB rows
    """
    name: str
    require_hitl: bool


@dataclass(frozen=True)
class MCPToolProfile(ToolProfile):
    mcp_connection: MCPConnection


@dataclass(frozen=True)
class CoroutineToolProfile(ToolProfile):
    coroutine: Callable[..., Awaitable[Any]]


class ToolsRegistry:

    async def get_tools(self, profiles: list[ToolProfile]) -> list[BaseTool]:
        mcp_profiles = [it for it in profiles if isinstance(it, MCPToolProfile)]
        coroutine_profiles = [it for it in profiles if isinstance(it, CoroutineToolProfile)]

        mcp_tools = []
        if len(mcp_profiles) > 0:
            mcp_tools_client = MultiServerMCPClient(
                {it.name: it.mcp_connection for it in mcp_profiles},
                tool_name_prefix=True
            )
            mcp_tools = await mcp_tools_client.get_tools()

        coroutine_tools = [
            Tool.from_function(name=it.name, coroutine=it.coroutine, func=None, description="")
            for it in coroutine_profiles
        ]

        return [*mcp_tools, *coroutine_tools]


@lru_cache(maxsize=1)
def tools_registry() -> ToolsRegistry:
    """
    Cached factory to encapsulate future tool registries
    """
    return ToolsRegistry()


@alru_cache(maxsize=1)
async def agent_tools() -> dict[str, BaseTool]:
    profiles = [
        MCPToolProfile(name="mcp", require_hitl=False, mcp_connection={
            "transport": "streamable_http",
            "url": Env.current().mcp_url,
        }),
    ]

    tools = await tools_registry().get_tools(profiles)
    return {tool.name: tool for tool in tools}


@alru_cache(maxsize=1)
async def kb_retriever():
    tools = await agent_tools()
    return tools.get("mcp_retrieve_multi")


@alru_cache(maxsize=1)
async def sf_user_profile():
    tools = await agent_tools()
    return tools.get("mcp_user_profile")
