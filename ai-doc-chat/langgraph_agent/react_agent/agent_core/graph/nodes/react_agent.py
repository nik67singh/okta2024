"""
ReAct Agent Node for Graph.

This node orchestrates:
1. Fetching tools, LLM, and prompt configuration
2. Building subagents dynamically
3. Creating and caching compiled agent
4. Invoking agent with prepared inputs and retry logic
"""
import asyncio
import logging
from typing import Dict, Any
from langgraph.prebuilt import create_react_agent

from ...graph.AgentStateCustom import AgentStateCustom
from ...services.mcp_service import MCPService
from ...services.llm_service import LLMService
from ...services.prompt_builder import PromptBuilderService
from ...services.tool_filter_service import ToolFilterService
from ...services.agent_cache_service import AgentCacheService
from ...services.mcp_service import MCPService
from ...services.llm_service import LLMService
from ...services.prompt_builder import PromptBuilderService
from ...services.tool_filter_service import ToolFilterService
from ...services.agent_cache_service import AgentCacheService
from ...services.input_preparation_service import InputPreparationService
from ...utils.retry_handler import RetryHandler
from ...core import DatabaseManager

logger = logging.getLogger(__name__)


class ReactAgentNode:
    """ReAct Agent Node with clean separation of concerns."""
    
    def __init__(
        self,
        mcp_service: MCPService,
        llm_service: LLMService,
        db_manager: DatabaseManager
    ):
        self.mcp_service = mcp_service
        self.llm_service = llm_service
        self.db_manager = db_manager
        
        # Initialize services
        self.cache_service = AgentCacheService()
        self.tool_filter_service = ToolFilterService()
        self.input_preparation_service = InputPreparationService()
        self.retry_handler = RetryHandler()
    
    async def __call__(
        self,
        state: AgentStateCustom,
        runtime: dict
    ) -> AgentStateCustom:
        """
        Execute ReAct agent with the current state.
        
        Args:
            state: Current agent state with messages and configuration
            runtime: Runtime configuration
            
        Returns:
            Updated agent state with results
        """
        agent_id = state.get("agent_id")
        if not agent_id:
            raise ValueError("agent_id must be set by InitializeNode")
        
        # Fetch configuration in parallel
        all_tools, llm, prompt_service = await self._fetch_configuration(agent_id)
        
        # Filter out retrieval tools (called upfront in InitializeNode)
        tools = self.tool_filter_service.filter_retrieval_tools(all_tools)
        
        
        # Get or create compiled agent
        agent = await self._get_or_create_agent(
            llm=llm,
            prompt_service=prompt_service,
            tools=tools,
            state=state
        )
        
        # Prepare inputs with S3 documents
        inputs = self.input_preparation_service.prepare_inputs(state)
        
        # Invoke agent with retry logic
        logger.info(
            f"Invoking ReAct agent with {len(inputs.get('messages', []))} messages"
        )
        result = await self.retry_handler.invoke_with_retry(
            agent=agent,
            inputs=inputs,
            max_retries=3
        )
        
        return result
    
    async def _fetch_configuration(self, agent_id: str) -> tuple:
        """
        Fetch tools, LLM, and prompt service in parallel.
        
        Args:
            agent_id: Agent identifier
            
        Returns:
            Tuple of (tools, llm, prompt_service)
        """
        all_tools, llm, prompt_service = await asyncio.gather(
            self.mcp_service.get_tools(agent_id),
            self.llm_service.get_llm(agent_id),
            asyncio.to_thread(PromptBuilderService, self.db_manager, agent_id)
        )
        
        logger.info(f"Fetched {len(all_tools)} tools and LLM for agent {agent_id}")
        return all_tools, llm, prompt_service
    
    async def _get_or_create_agent(
        self,
        llm: Any,
        prompt_service: PromptBuilderService,
        tools: list,
        state: AgentStateCustom
    ) -> Any:
        """
        Get cached agent or create new one.
        
        Args:
            llm: Language model
            prompt_service: Prompt builder service
            tools: Filtered tools list
            subagent_builder: Subagent builder
            state: Current agent state
            
        Returns:
            Compiled agent (cached or new)
        """
        system_prompt = prompt_service.get_system_prompt(state)
        # subagent_fp = subagent_builder.fingerprint(tools)
        
        # Generate cache key
        cache_key = self.cache_service.generate_key(
            llm=llm,
            system_prompt=system_prompt,
            tools_count=len(tools)
        )
        
        # Check cache
        agent = self.cache_service.get(cache_key)
        
        if agent is None:
            # Create new agent
            logger.info(f"Compiling new agent (prompt: {len(system_prompt)} chars)")
            agent = create_react_agent(
                model=llm,
                tools=tools,
                prompt=system_prompt
            ).with_config({"recursion_limit": 30})
            
            # Cache it
            self.cache_service.set(cache_key, agent)
        
        return agent