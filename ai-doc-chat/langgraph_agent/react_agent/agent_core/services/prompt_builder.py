"""
Dynamic Prompt Builder Service.

This module creates dynamic system prompts that inject agent-specific
configuration (Kendra index, datasources) into the agent's system message.
"""
import logging
import os
import sys

current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

from ..graph.AgentStateCustom import AgentStateCustom
from .prompt_service.tool_config import ToolConfig, SubAgentConfig
from .prompt_service.builder_factory import ToolBuilderFactory


logger = logging.getLogger(__name__)


class PromptBuilderService:
    """Service for creating dynamic agent prompts."""

    def __init__(self, db_manager, agent_id: str):
        """
        Initialize prompt builder service.

        Note: This reads from cache populated by async get_agent_config calls.

        Args:
            db_manager: DatabaseManager instance
            agent_id: Agent UUID
        """
        self.db_manager = db_manager
        self.agent_id = agent_id

        # Get Kendra config from cache (already populated by async calls)
        self.default_index_id = self.db_manager.get_kendra_index_id(agent_id)

        # Parse datasource IDs
        self.default_datasource_ids = self.db_manager.get_kendra_datasource_ids(agent_id)
        
        self.default_region = "us-west-2"
        
        # Load enabled tools dynamically from DB
        self.enabled_tools = self._load_enabled_tools()
        
        # Build tool registry (tool_name -> ToolConfig)
        self.tool_registry = {tool.tool_name: tool for tool in self.enabled_tools}

    def _load_enabled_tools(self) -> list[ToolConfig]:
        """
        Load enabled tools from database dynamically.
        
        NOTE: Filters out Kendra and Web Search tools since they are called
        upfront in InitializeNode and not passed to the agent.
        """
        tools = []
        mcp_tools = self.db_manager.get_mcp_tools(self.agent_id)
        
        for tool in mcp_tools:
            server_name = tool.get('mcp_server_name', '').strip()
            
            # === Filter out retrieval tools ===
            # Kendra and Web Search are called upfront in Initialize node
            # and should not be included in agent prompt
            server_name_lower = server_name.lower()
            if "kendra" in server_name_lower or "web search" in server_name_lower:
                logger.info(f"Filtered out retrieval tool from prompt: {server_name}")
                continue
            
            # Build config params based on tool type
            config_params = {}
            
            prompt_template = self.db_manager.get_tool_prompt(self.agent_id, server_name)
            
            tool_config = ToolConfig(
                tool_name=server_name,
                tool_type='generic',  # Non-retrieval tools use generic builder
                is_enabled=tool.get('is_enabled', True),
                config_params=config_params,
                prompt_template=prompt_template
            )
            tools.append(tool_config)
        
        logger.info(f"Loaded {len(tools)} enabled tools for agent {self.agent_id} (Kendra/Web filtered out)")
        return tools

    def get_system_prompt(self, state: AgentStateCustom, config=None) -> str:
        """
        Get dynamic system prompt for an agent.

        Args:
            AgentStateCustom: Agent state
            config: Optional configuration dict
        """
        logger.info(
            f"Prompt builder created with defaults - "
            f"indexId: {self.default_index_id}, "
            f"datasources: {len(self.default_datasource_ids)}, "
            f"region: {self.default_region}"
        )

        # Get custom answer generation prompt from database
        system_prompt = self.db_manager.get_prompt(self.agent_id) or ''
        
        # === NEW: Inject pre-fetched retrieval context ===
        retrieval_context = state.get("retrieval_context", "")
        if retrieval_context:
            context_injection = f"""=== PRE-FETCHED CONTEXT ===
            The following information was retrieved from our knowledge base and web search based on the user's question:
            {retrieval_context}
            ========================
            Use this context to answer the user's question accurately. If the context doesn't contain relevant information, you may use your general knowledge or indicate that you don't have specific information about that topic.
            """
            system_prompt += context_injection
            logger.info(f"Injected retrieval context into prompt ({len(retrieval_context)} chars)")
            
        additional_prompt = ""

        # Build tool prompts dynamically using factory
        for i, tool_config in enumerate(self.enabled_tools, 1):
            additional_prompt += f"\n{i}) {tool_config.tool_name}"
            
            try:
                builder = ToolBuilderFactory.create(tool_config)
                tool_prompt = builder.build_tool_prompt()
                additional_prompt += "\n" + tool_prompt
            except Exception as e:
                logger.error(f"Error building prompt for {tool_config.tool_name}: {e}")
                continue

        # Add final orchestration instruction (dynamically generated based on available tools)
        final_instruction = self._build_orchestration_instruction()

        additional_prompt += "\n" + final_instruction
        system_prompt += "\n" + additional_prompt

        if system_prompt:
            logger.info(f"Agent prompt (length: {len(system_prompt)} chars)")

        return system_prompt
    
    def _build_orchestration_instruction(self) -> str:
        """
        Build orchestration instructions for the agent.
        
        NOTE: Kendra and Web Search are called upfront in InitializeNode,
        so retrieval context is pre-fetched and injected into the prompt.
        The agent uses this context along with available tools to answer questions.
        """
        return """
        ORCHESTRATION WORKFLOW:
        
        When answering questions:
        1. First, check if pre-fetched context is provided (from knowledge base and web search)
        2. Use the context to form your answer when relevant
        3. Use available tools for actions (creating tickets, sending emails, getting user info, etc.)
        4. Combine information from context and tools when needed
        5. Always cite sources when using information from the provided context
        
        Best practices:
        - Provide accurate, complete answers based on the available information
        - Use tools to take actions or retrieve additional data as needed
        - Be clear about the sources of your information
        - If information is unavailable, acknowledge it honestly
        """

    def get_subagent_prompt(self, subagent_name: str) -> str:
        """
        Get subagent prompt dynamically based on tool registry.
        
        Args:
            subagent_name: Name of the subagent (e.g., 'Kendra MCP', 'Web Search')
        
        Returns:
            Built prompt for the subagent
        
        Raises:
            ValueError: If subagent tool not found in registry
        """
        # Check if tool exists in registry
        if subagent_name not in self.tool_registry:
            raise ValueError(f"Subagent '{subagent_name}' not found in tool registry. Available tools: {list(self.tool_registry.keys())}")
        
        tool_config = self.tool_registry[subagent_name]
        
        # Get subagent-specific prompt from DB
        subagent_prompt_from_db = self.db_manager.get_subagent_prompt(self.agent_id, subagent_name)
        
        if not subagent_prompt_from_db:
            logger.warning(f"No subagent prompt found in DB for '{subagent_name}', using tool prompt template")
            subagent_prompt_from_db = tool_config.prompt_template
        
        if not subagent_prompt_from_db:
            raise ValueError(f"No prompt template available for subagent '{subagent_name}'")
        
        logger.info(f"Using subagent prompt for '{subagent_name}' (length: {len(subagent_prompt_from_db)} chars)")
        
        # Update tool config with subagent prompt
        subagent_tool_config = ToolConfig(
            tool_name=tool_config.tool_name,
            tool_type=tool_config.tool_type,
            is_enabled=tool_config.is_enabled,
            config_params=tool_config.config_params,
            prompt_template=subagent_prompt_from_db
        )
        
        # Build prompt using factory
        builder = ToolBuilderFactory.create(subagent_tool_config)
        return builder.build_tool_prompt()

    # Legacy methods for backward compatibility
    def get_kendra_prompt(self):
        """Get Kendra subagent prompt (backward compatible)."""
        try:
            return self.get_subagent_prompt('Kendra MCP')
        except ValueError:
            raise NotImplementedError("Kendra subagent not available in tool registry.")

    def get_websearch_prompt(self):
        """Get WebSearch subagent prompt (backward compatible)."""
        try:
            return self.get_subagent_prompt('Web Search')
        except ValueError:
            raise NotImplementedError("Web Search subagent not available in tool registry.")