"""
Database connectivity and agent configuration management using PostgreSQL RDS.
"""
import psycopg2
from psycopg2.extras import RealDictCursor, Json
import logging
import time
import json
from typing import Dict, List, Optional, Any, Union
from contextlib import contextmanager
from threading import Lock
from collections import OrderedDict
from .secrets import SecretsManager

logger = logging.getLogger(__name__)


class LRUCache:
    """Thread-safe LRU cache with TTL support."""

    def __init__(self, max_size: int = 1000, ttl: int = 300):
        self.max_size = max_size
        self.ttl = ttl
        self.cache = OrderedDict()
        self.timestamps = {}
        self.lock = Lock()

    def get(self, key: str, default: Any = None) -> Optional[Any]:
        with self.lock:
            if key not in self.cache:
                return default

            # Check if expired
            cache_age = time.time() - self.timestamps.get(key, 0)
            if cache_age >= self.ttl:
                self.cache.pop(key, None)
                self.timestamps.pop(key, None)
                return default

            # Move to end (most recently used)
            self.cache.move_to_end(key)
            return self.cache[key]

    def set(self, key: str, value: Any):
        with self.lock:
            # Remove oldest if at capacity
            if key not in self.cache and len(self.cache) >= self.max_size:
                oldest_key = next(iter(self.cache))
                self.cache.pop(oldest_key, None)
                self.timestamps.pop(oldest_key, None)

            self.cache[key] = value
            self.cache.move_to_end(key)
            self.timestamps[key] = time.time()

    def clear(self, key: Optional[str] = None):
        with self.lock:
            if key:
                self.cache.pop(key, None)
                self.timestamps.pop(key, None)
            else:
                self.cache.clear()
                self.timestamps.clear()

    def size(self) -> int:
        with self.lock:
            return len(self.cache)


class DatabaseManager:
    """
    Manages PostgreSQL RDS connections and agent configuration retrieval.

    Uses connection pooling pattern with context managers for safe
    resource management. Implements caching to avoid redundant queries.
    """

    def __init__(self, secrets_manager: Optional[SecretsManager] = None, cache_ttl: int = 300,
                 cache_max_size: int = 1000):
        """
        Initialize database manager.

        Args:
            secrets_manager: SecretsManager instance (creates new if not provided)
            cache_ttl: Cache time-to-live in seconds (default: 300 = 5 minutes)
            cache_max_size: Maximum number of entries in LRU cache (default: 1000)
        """
        self.secrets_manager = secrets_manager or SecretsManager()
        self.db_config = self.secrets_manager.get_database_credentials()
        self._connection = None

        # Thread-safe LRU cache with TTL
        self._config_cache = LRUCache(max_size=cache_max_size, ttl=cache_ttl)

        logger.info(f"Database manager initialized with cache TTL: {cache_ttl}s, max size: {cache_max_size}")

    @contextmanager
    def get_connection(self):
        """
        Context manager for database connections.

        Yields:
            psycopg2 connection object

        Usage:
            with db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT ...")
        """
        conn = None
        try:
            conn = psycopg2.connect(**self.db_config)
            conn.autocommit = False
            yield conn
            conn.commit()
        except Exception as e:
            if conn:
                conn.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def get_agent_config(self, agent_id: str, use_cache: bool = True) -> Optional[Dict[str, Any]]:
        """
        Retrieve agent configuration from database with caching.

        Uses the agent_config_view which aggregates:
        - Agent metadata (name, flags)
        - Kendra indices and datasources
        - MCP tools
        - LLM configurations

        Args:
            agent_id: UUID of the agent
            use_cache: Whether to use cached config (default: True)

        Returns:
            Dict with agent configuration or None if not found
        """
        # Check cache first
        if use_cache:
            cached_config = self._config_cache.get(agent_id)
            if cached_config is not None:
                logger.debug(f"Using cached config for agent: {agent_id}")
                return cached_config

        # Fetch from database
        query = """
            SELECT * FROM agent_config_view
            WHERE agent_id = %s
        """

        try:
            with self.get_connection() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                    cursor.execute(query, (agent_id,))
                    result = cursor.fetchone()

                    if result:
                        config = dict(result)
                        logger.info(f"Retrieved config for agent: {agent_id} from database")

                        # Cache the result
                        if use_cache:
                            self._config_cache.set(agent_id, config)
                            logger.debug(f"Cached config for agent: {agent_id} (total cached: {self._config_cache.size()})")

                        return config
                    else:
                        logger.warning(f"No configuration found for agent: {agent_id}")
                        return None
        except Exception as e:
            logger.error(f"Failed to retrieve agent config: {e}")
            raise

    def clear_cache(self, agent_id: Optional[str] = None):
        """
        Clear the configuration cache.

        Args:
            agent_id: Specific agent ID to clear, or None to clear all
        """
        self._config_cache.clear(agent_id)
        if agent_id:
            logger.info(f"Cleared cache for agent: {agent_id}")
        else:
            logger.info("Cleared all agent config cache")

    def get_kendra_index_id(self, agent_id: str) -> Optional[str]:
        """Get Kendra index ID for an agent."""
        config = self.get_agent_config(agent_id)
        return config.get('kendra_index_id') if config else None

    def get_kendra_datasource_ids(self, agent_id: str) -> List[str]:
        """Get list of Kendra datasource IDs for an agent."""
        config = self.get_agent_config(agent_id)
        if not config or not config.get('kendra_datasource_ids_list'):
            return []

        ids_str = config['kendra_datasource_ids_list']
        return [id.strip() for id in ids_str.split(',') if id.strip()]

    def get_mcp_tools(self, agent_id: str) -> List[Dict[str, Any]]:
        """
        Get MCP tools configuration for an agent.

        Parses the mcp_config JSON field from agent_config_view which contains:
        {
            "Kendra MCP": {
                "mcp_tool_names": [...],
                "mcp_server_url": "...",
                "aws_secret_name": "..."
            },
            ...
        }

        Returns:
            List of dicts with mcp_server_name, mcp_tool_names, mcp_url, aws_secret_name

        Example:
            >>> db = DatabaseManager()
            >>> tools = db.get_mcp_tools('agent-uuid')
            >>> for tool in tools:
            ...     print(f"Server: {tool['mcp_server_name']}, URL: {tool['mcp_url']}")
        """
        config = self.get_agent_config(agent_id)
        if not config:
            logger.debug(f"No config found for agent {agent_id}")
            return []

        mcp_config_data = config.get('mcp_config')
        if not mcp_config_data:
            logger.debug(f"No MCP config found for agent {agent_id}")
            return []

        # Parse the mcp_config (can be JSONB dict or TEXT string)
        try:
            # Handle both JSONB (dict) and TEXT (string) from database
            if isinstance(mcp_config_data, dict):
                # Already a dict from JSONB column
                mcp_config = mcp_config_data
            elif isinstance(mcp_config_data, str):
                # String from TEXT column - parse it
                # Wrap in braces to make it valid JSON if not already
                if not mcp_config_data.strip().startswith('{'):
                    mcp_config_data = '{' + mcp_config_data + '}'
                mcp_config = json.loads(mcp_config_data)
            else:
                logger.warning(
                    f"Unexpected type for mcp_config: {type(mcp_config_data).__name__} "
                    f"for agent {agent_id}"
                )
                return []

            if not isinstance(mcp_config, dict):
                logger.warning(
                    f"Expected dict for mcp_config, got {type(mcp_config).__name__} "
                    f"for agent {agent_id}"
                )
                return []

            # Convert to list format
            tools = []
            for server_name, server_config in mcp_config.items():
                if isinstance(server_config, dict):
                    tools.append({
                        'mcp_server_name': server_name,
                        'mcp_tool_names': server_config.get('mcp_tool_names', []),
                        'mcp_url': server_config.get('mcp_server_url', ''),
                        'aws_secret_name': server_config.get('aws_secret_name', '')
                    })
                else:
                    logger.warning(
                        f"Expected dict for server config '{server_name}', "
                        f"got {type(server_config).__name__} for agent {agent_id}"
                    )

            logger.info(
                f"Parsed {len(tools)} MCP tool(s) for agent {agent_id}: "
                f"{[t['mcp_server_name'] for t in tools]}"
            )
            return tools

        except json.JSONDecodeError as e:
            logger.error(
                f"Invalid JSON in mcp_config for agent {agent_id}: {e}",
                exc_info=True
            )
            return []
        except (TypeError, ValueError, AttributeError) as e:
            logger.error(
                f"Failed to parse mcp_config for agent {agent_id}: {e}",
                exc_info=True
            )
            return []
        
    def get_agent_name(self, agent_id: str) -> Optional[str]:
        """Get agent name from DB."""
        config = self.get_agent_config(agent_id)
        return config.get('agent_name') if config else None
        
    def get_question_prompt(self, agent_id: str) -> bool:
        """Get Question prompt from DB."""
        config = self.get_agent_config(agent_id)
        logger.info(f"Question prompt config for agent {agent_id}: {config.get('question_prompt', 'None') if config else 'None'}")
        return config.get('question_prompt', 'query-generator') if config else 'query-generator'

    def is_kendra_enabled(self, agent_id: str) -> bool:
        """Check if Kendra is enabled for an agent."""
        config = self.get_agent_config(agent_id)
        return config.get('is_kendra', False) if config else False

    def is_tools_enabled(self, agent_id: str) -> bool:
        """Check if tools are enabled for an agent."""
        config = self.get_agent_config(agent_id)
        return config.get('is_tool', False) if config else False

    def get_llm_config(self, agent_id: str, config_type: str = 'answer') -> Optional[Dict[str, Any]]:
        config = self.get_agent_config(agent_id)
        if not config:
            return None
        raw = config.get('llm_configs_json')
        if not raw:
            return None
        import json
        candidates = []
        # Already a dict (e.g. json/jsonb column parsed by psycopg2)
        if isinstance(raw, dict):
            candidates.append(raw)
        elif isinstance(raw, str):
            stripped = raw.strip()
            # Full JSON object string?
            if stripped.startswith('{') and stripped.endswith('}'):
                candidates.append(stripped)
            else:
                # Assume it's a fragment without outer braces
                candidates.append('{' + stripped.strip(', \n') + '}')
        for c in candidates:
            try:
                data = c if isinstance(c, dict) else json.loads(c)
                if isinstance(data, dict):
                    return data.get(config_type)
            except Exception:
                continue
        logger.error("Failed to parse llm_configs_json for agent %s: %r", agent_id, raw)
        return None

    def get_prompt(self, agent_id: str) -> Optional[str]:
        """
        Get answer prompt directly from database.
        Convenience method that extracts just the prompt string from 'answer' config.

        Args:
            agent_id: Agent UUID

        Returns:
            Prompt string or None if not found
        """
        llm_config = self.get_llm_config(agent_id, config_type='answer')
        return llm_config.get('prompt') if llm_config else None

    def _parse_json_field(self, json_data: Union[str, dict, None], field_name: str, agent_id: str) -> Optional[Dict[str, str]]:
        """
        Helper method to parse JSON field from database with robust error handling.

        Args:
            json_data: JSON data as string or dict
            field_name: Name of the field being parsed (for logging)
            agent_id: Agent UUID (for logging)

        Returns:
            Parsed dictionary or None if parsing fails
        """
        if not json_data:
            return None

        try:
            # psycopg2 with RealDictCursor may return JSONB as dict directly
            if isinstance(json_data, dict):
                return json_data

            # Handle string JSON
            if isinstance(json_data, str):
                parsed = json.loads(json_data)
                if not isinstance(parsed, dict):
                    logger.warning(
                        f"Expected dict for {field_name}, got {type(parsed).__name__} "
                        f"for agent {agent_id}"
                    )
                    return None
                return parsed

            logger.warning(
                f"Unexpected type {type(json_data).__name__} for {field_name} "
                f"for agent {agent_id}"
            )
            return None

        except json.JSONDecodeError as e:
            logger.error(
                f"Invalid JSON in {field_name} for agent {agent_id}: {e}",
                exc_info=True
            )
            return None
        except (TypeError, ValueError) as e:
            logger.error(
                f"Failed to parse {field_name} for agent {agent_id}: {e}",
                exc_info=True
            )
            return None

    def get_tool_prompt(self, agent_id: str, tool_name: str) -> Optional[str]:
        """
        Get tool-specific prompt from database.

        Retrieves the prompt for a specific tool (e.g., 'Kendra MCP', 'Web Search')
        from the tool_prompt JSONB field in agent_config_view.

        Args:
            agent_id: Agent UUID
            tool_name: Name of the tool/MCP server (e.g., 'Kendra MCP', 'Web Search')

        Returns:
            Tool-specific prompt string or None if not found

        Example:
            >>> db = DatabaseManager()
            >>> prompt = db.get_tool_prompt('agent-uuid', 'Kendra MCP')
            >>> if prompt:
            ...     print(f"Using custom prompt: {prompt[:50]}...")
        """
        if not tool_name:
            logger.warning(f"get_tool_prompt called with empty tool_name for agent {agent_id}")
            return None

        config = self.get_agent_config(agent_id)
        if not config:
            logger.debug(f"No config found for agent {agent_id}")
            return None

        tool_prompts = config.get('tool_prompt')
        if not isinstance(tool_prompts, dict):
            tool_prompts = self._parse_json_field(tool_prompts, 'tool_prompt', agent_id)

        if not tool_prompts:
            logger.debug(f"No tool prompts configured for agent {agent_id}")
            return None

        prompt = tool_prompts.get(tool_name)
        if prompt:
            logger.info(f"Retrieved tool prompt for '{tool_name}' (length: {len(prompt)} chars)")
        else:
            logger.debug(
                f"No prompt found for tool '{tool_name}'. "
                f"Available tools: {list(tool_prompts.keys())}"
            )

        return prompt

    def get_subagent_prompt(self, agent_id: str, mcp_server_name: str) -> Optional[str]:
        """
        Get sub-agent prompt from database.

        Retrieves the prompt for a specific MCP server's sub-agent
        from the subagent_prompt JSONB field in agent_config_view.

        Args:
            agent_id: Agent UUID
            mcp_server_name: Name of the MCP server (e.g., 'Kendra MCP', 'Web Search')

        Returns:
            Sub-agent specific prompt string or None if not found

        Example:
            >>> db = DatabaseManager()
            >>> prompt = db.get_subagent_prompt('agent-uuid', 'Web Search')
            >>> if prompt:
            ...     print(f"Using custom subagent prompt: {prompt[:50]}...")
        """
        if not mcp_server_name:
            logger.warning(f"get_subagent_prompt called with empty mcp_server_name for agent {agent_id}")
            return None

        config = self.get_agent_config(agent_id)
        if not config:
            logger.debug(f"No config found for agent {agent_id}")
            return None

        subagent_prompt_json = config.get('subagent_prompt')
        subagent_prompts = self._parse_json_field(subagent_prompt_json, 'subagent_prompt', agent_id)

        if not subagent_prompts:
            logger.debug(f"No subagent prompts configured for agent {agent_id}")
            return None

        prompt = subagent_prompts.get(mcp_server_name)
        if prompt:
            logger.info(f"Retrieved subagent prompt for '{mcp_server_name}' (length: {len(prompt)} chars)")
        else:
            logger.debug(
                f"No subagent prompt found for '{mcp_server_name}'. "
                f"Available servers: {list(subagent_prompts.keys())}"
            )

        return prompt

    def get_all_tool_prompts(self, agent_id: str) -> Dict[str, str]:
        """
        Get all tool prompts for an agent.

        Returns:
            Dictionary mapping tool names to their prompts
        """
        config = self.get_agent_config(agent_id)
        if not config:
            return {}

        tool_prompt_json = config.get('tool_prompt')
        return self._parse_json_field(tool_prompt_json, 'tool_prompt', agent_id) or {}

    def get_all_subagent_prompts(self, agent_id: str) -> Dict[str, str]:
        """
        Get all sub-agent prompts for an agent.

        Returns:
            Dictionary mapping MCP server names to their sub-agent prompts
        """
        config = self.get_agent_config(agent_id)
        if not config:
            return {}

        subagent_prompt_json = config.get('subagent_prompt')
        return self._parse_json_field(subagent_prompt_json, 'subagent_prompt', agent_id) or {}
