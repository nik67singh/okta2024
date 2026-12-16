"""
MCP Service for managing MCP tools configuration.

This module handles:
- Querying agent_config_view for MCP server URLs
- Creating MultiServerMCPClient with discovered tools
- Caching tools to avoid repeated network calls
- Adding Auth0 authentication headers to MCP requests
"""
import os
import logging
import time
from typing import Dict, List, Optional, Tuple
from langchain_mcp_adapters.client import MultiServerMCPClient
from .auth0_token_manager import Auth0TokenManager
from ..core.database import DatabaseManager

logger = logging.getLogger(__name__)


class MCPService:
    """Service for managing MCP tools configuration with caching and authentication."""

    def __init__(self, 
                db_manager :DatabaseManager,
                token_manager: Auth0TokenManager,
                cache_ttl: int = 300):
        """
        Initialize MCP service.

        Args:
            db_manager: DatabaseManager instance
            cache_ttl: Cache time-to-live in seconds (default: 300 = 5 minutes)
        """
        self.db_manager = db_manager
        self._cache_ttl = cache_ttl

        # Cache for tools: {agent_id: (tools, timestamp)}
        self._tools_cache: Dict[str, Tuple[List, float]] = {}

        self.token_manager = token_manager

        logger.info(f"MCP Service initialized with cache TTL: {cache_ttl}s")

    async def get_tools(self, agent_id: str, use_cache: bool = True):
        """
        Get MCP tools for an agent with caching.

        Uses DatabaseManager.get_mcp_tools() to query agent_config_view,
        then creates MultiServerMCPClient to discover tools.
        Results are cached to avoid repeated network calls.

        Args:
            agent_id: Agent UUID
            use_cache: Whether to use cached tools (default: True)

        Returns:
            List of LangChain tools from all configured MCP servers
        """
        logger.info(f"Getting MCP tools for agent: {agent_id}")

        # Check cache first
        if use_cache and agent_id in self._tools_cache:
            tools, timestamp = self._tools_cache[agent_id]
            cache_age = time.time() - timestamp
            if cache_age < self._cache_ttl:
                logger.info(f"Using cached MCP tools for agent: {agent_id} ({len(tools)} tools, age: {cache_age:.1f}s)")
                return tools
            else:
                logger.info(f"MCP tools cache expired for agent: {agent_id} (age: {cache_age:.1f}s)")
                # Clear expired cache entry
                self._tools_cache.pop(agent_id, None)

        # Get MCP configuration from database using existing method
        mcp_servers = await self._get_mcp_servers_config(agent_id)

        if not mcp_servers:
            logger.warning(f"No MCP servers found for agent {agent_id}")
            return []

        logger.info(f"MCP servers configured: {list(mcp_servers.keys())}")

        # Create multi-server client
        client = MultiServerMCPClient(mcp_servers)

        # Get tools from all servers
        logger.info("Discovering tools from MCP servers...")
        tools = await client.get_tools()
        logger.info(f"Discovered {len(tools)} tools from MCP")

        # Cache the tools
        if use_cache:
            self._tools_cache[agent_id] = (tools, time.time())
            logger.debug(f"Cached {len(tools)} MCP tools for agent: {agent_id}")

        return tools

    async def get_mcp_servers_config(self, agent_id: str) -> Dict[str, Dict[str, str]]:
        """
        Public method to get MCP server configuration with auth headers.
        Used by MCPRetrievalOrchestrator and other services.

        Args:
            agent_id: Agent UUID

        Returns:
            Dict mapping server names to {url, transport, headers}
        """
        return await self._get_mcp_servers_config(agent_id)

    def clear_cache(self, agent_id: Optional[str] = None):
        """
        Clear the tools cache.

        Args:
            agent_id: Specific agent ID to clear, or None to clear all
        """
        if agent_id:
            self._tools_cache.pop(agent_id, None)
            logger.info(f"Cleared MCP tools cache for agent: {agent_id}")
        else:
            self._tools_cache.clear()
            logger.info("Cleared all MCP tools cache")

    async def _get_mcp_servers_config(self, agent_id: str) -> Dict[str, Dict[str, str]]:
        """
        Get MCP servers configuration from database with Auth0 headers (async).

        Uses DatabaseManager.get_mcp_tools() which queries agent_config_view.

        Args:
            agent_id: Agent UUID

        Returns:
            Dict mapping server names to {url, transport, headers}
        """
        try:
            # Get Auth0 token (async)
            access_token = await self.token_manager.get_token()

            # Use existing DatabaseManager method
            mcp_tools = self.db_manager.get_mcp_tools(agent_id)
            logger.info(f"Retrieved {len(mcp_tools)} MCP tool entries from database for agent: {agent_id}")

            if not mcp_tools:
                return {}

            # Convert to MultiServerMCPClient format with auth headers
            mcp_servers = {}
            for tool in mcp_tools:
                server_name = tool.get('mcp_server_name', '').strip()
                mcp_url = tool.get('mcp_url', '').strip()

                if server_name and mcp_url:
                    # Avoid duplicate servers (same server can have multiple tools)
                    if server_name not in mcp_servers:
                        mcp_servers[server_name] = {
                            "url": mcp_url,
                            "transport": "streamable_http",
                            "headers": {
                                "Authorization": f"Bearer {access_token}",
                                "Content-Type": "application/json"
                            }
                        }

            logger.info(f"Loaded {len(mcp_servers)} MCP servers from database with auth headers")
            return mcp_servers

        except Exception as e:
            logger.error(f"Error getting MCP servers from database: {e}", exc_info=True)
            return {}