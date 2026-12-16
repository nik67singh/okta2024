"""
Initialize Node for Agent Graph.

This node is responsible for:
1. Extracting agent_id from config
2. Loading configuration from database (Kendra, datasources, region)
3. Applying input guardrails to user messages
4. Generating search queries and fetching retrieval context
5. Setting default values for tracking fields

This runs once at the start and populates state with configuration.
"""
import logging
from typing import Dict, Any, Optional, List
from langchain_core.messages import AnyMessage, HumanMessage
from ...graph.AgentStateCustom import AgentStateCustom
from ...core import DatabaseManager, Config
from ...services.guardrail_service import GuardrailService
from ...services.retrieval_service import RetrievalService
from ...services.llm_service import LLMService
from ...services.auth0_token_manager import Auth0TokenManager
from langgraph.types import RunnableConfig
from langgraph.runtime import Runtime       # LangGraph 0.6+
import requests
import os

logger = logging.getLogger(__name__)


class InitializeNode:
    """Initialize node that sets up agent state with database configuration."""

    def __init__(
        self, 
        db_manager: DatabaseManager = None, 
        guardrail_service: GuardrailService = None,
        llm_service: LLMService = None,
        token_manager: Auth0TokenManager = None
    ):
        """
        Initialize the node.

        Args:
            db_manager: DatabaseManager instance (creates new if not provided)
            guardrail_service: GuardrailService instance for input validation (optional)
            llm_service: LLMService instance for query generation (optional)
        """
        self.db_manager = db_manager
        self.guardrail_service = guardrail_service
        self.llm_service = llm_service
        self.token_manager = token_manager
        self.retrieval_service = None  # Initialized lazily
        self.max_turns = 10  # Max conversation turns to keep in history
        self.base_url = os.getenv("LANGCHAIN_ENDPOINT")

    async def __call__(self,
        state: Dict[str, Any],
        config: Optional[RunnableConfig] = None,
        runtime: Optional[Runtime] = None) -> AgentStateCustom:
        """
        Initialize node execution.

        Args:
            state: Current agent state
            runtime: Runtime config with agent_id in configurable

        Returns:
            Updated state with database configuration loaded
        """
        logger.info("=== Initialize Node ===")


        # Extract configurable from runtime
        configurable = (config or {}).get("configurable", {}) if config else {}
        if runtime is not None:
            runtime_configurable = getattr(runtime, "configurable", None)
            if runtime_configurable:
                configurable = runtime_configurable
            else:
                runtime_context = getattr(runtime, "context", None)
                if runtime_context:
                    configurable = runtime_context
        
        # Ensure configurable is never None
        if configurable is None:
            configurable = {}

        logger.info(f"Runtime configurable: {configurable}")

        # Get agent_id from configurable
        agent_id = configurable.get("agent_id")

        if not agent_id:
            logger.error("No agent_id in config")
            raise ValueError(
                "agent_id is required in config: {'configurable': {'agent_id': 'xxx'}}"
            )

        logger.info(f"Initializing agent for agent_id: {agent_id}")

        # Get the Thread id if provided
        thread_id = configurable.get("thread_id")
        if not thread_id:
            logger.info("⚠️ No thread_id provided - cannot fetch history")
        
        
        # History is already in state["messages"] due to persistence(Studio preloads it)
        history: List[AnyMessage] = list(state.get("messages", []))
        if self.max_turns and len(history) > 2 * self.max_turns:
            history = history[-(2 * self.max_turns):]
        
        # Apply input guardrails to the latest user message
        if self.guardrail_service and history:
            history = await self._apply_input_guardrails(history)
                        
        # Initialize database manager if not provided
        if self.db_manager is None:
            self.db_manager = DatabaseManager()

        # Initialize LLM service if not provided
        if self.llm_service is None:
            self.llm_service = LLMService(self.db_manager)
            
        agent_name = self.db_manager.get_agent_name(agent_id)

        # Initialize retrieval service if not already done
        self.retrieval_service = RetrievalService(self.db_manager, self.llm_service, self.token_manager)

        # Load Kendra configuration from database
        index_id, datasource_ids, region = self._load_kendra_config(agent_id)

        # === NEW: Generate queries and fetch retrieval context ===
        # Only generate queries if agent has Kendra or Web Search MCP tools
        retrieval_context = ""
        source_docs = []
        confidence_score = None
        kendra_results = []

        # Check if agent has retrieval tools configured
        mcp_tools = self.db_manager.get_mcp_tools(agent_id) or []
        has_kendra = any('kendra' in tool.get('mcp_server_name', '').lower() for tool in mcp_tools)
        has_web = any('web' in tool.get('mcp_server_name', '').lower() for tool in mcp_tools)
        
        if has_kendra or has_web:
            logger.info(f"Agent has retrieval tools (Kendra: {has_kendra}, Web: {has_web})")
            logger.info("Step: Generate search queries from user message")
            # Use shared prompt from LangSmith Hub (same for all agents)
            search_queries = await self.retrieval_service.generate_search_queries(agent_id, history)

            if search_queries:
                logger.info(f"Fetching retrieval context for {len(search_queries)} queries")
                retrieval_data = await self.retrieval_service.fetch_retrieval_context(
                    queries=search_queries,
                    agent_id=agent_id,
                    index_id=index_id,
                    datasource_ids=datasource_ids,
                    region=region
                )

                # Format context for prompt injection
                retrieval_context = self.retrieval_service.format_retrieval_context(
                    retrieval_data.get("kendra_results", []),
                    retrieval_data.get("web_results", [])
                )
                kendra_results = retrieval_data.get("kendra_results", [])
                
                # Store source docs and confidence for UI
                source_docs = retrieval_data.get("sources", [])
                confidence_score = retrieval_data.get("kendra_confidence")

                logger.info(
                    f"Retrieved context: {len(retrieval_context)} chars, "
                    f"{len(source_docs)} sources, "
                    f"confidence: {confidence_score}"
                )
            else:
                logger.info("No search queries generated, skipping retrieval")
        else:
            logger.info("Agent has no retrieval tools (Kendra/Web), skipping query generation and retrieval")

        # Build initialized state
        initialized_state = {
            # Preserve existing state
            **state,
            "messages": history,
            # Store agent_id in state for subsequent nodes
            "agent_id": agent_id,
            # Set AWS region from database (can be overridden by state)
            "region": state.get("region", region),
            # agent name
            "agent_name": agent_name,
            
            # NEW: Add retrieval context and metadata
            "retrieval_context": retrieval_context,
            "source_docs": source_docs,
            "confidence_score": confidence_score,
            "kendra_results": kendra_results,
            
            # Initialize tracking fields if not present
            "remaining_steps": state.get("remaining_steps", 10),
        }

        logger.info(
            f"Initialized state - "
            f"region: {initialized_state['region']}, "
            f"indexId: {index_id}, "
            f"datasource_ids count: {len(datasource_ids)}, "
            f"retrieval_context: {len(retrieval_context)} chars"
        )

        return initialized_state
    
    
    def _fetch_latest_state_messages(self, thread_id: str) -> List[Any]:
        """
        Fetch current thread state and return values.messages (Platform).
        Endpoint mirrors SDK threads.get_state(thread_id). 
        """
        if not self.base_url:
            logger.info("[InitializeNode] LANGCHAIN_ENDPOINT not set; skipping platform fetch")
            return []
        url = f"{self.base_url.rstrip('/')}/threads/{thread_id}"
        try:
            r = requests.get(url, headers=self._platform_headers(), timeout=20)
            r.raise_for_status()
            data = r.json()
            # Platform’s thread object exposes current values; messages typically under values.messages
            values = data.get("values") or {}
            return values.get("messages", []) or []
        except Exception as e:
            logger.warning(f"[InitializeNode] Failed to fetch latest thread state: {e}")
            return []

    def _load_kendra_config(self, agent_id: str):
        """
        Load Kendra configuration from database using existing methods.

        Args:
            agent_id: Agent UUID

        Returns:
            Tuple of (index_id, datasource_ids, region)
        """
        try:
            # Use existing DatabaseManager methods
            index_id = self.db_manager.get_kendra_index_id(agent_id)
            datasource_ids = self.db_manager.get_kendra_datasource_ids(agent_id)
            region = "us-west-2"  # TODO: Add region to database query if needed

            logger.info(
                f"Loaded Kendra config from database: "
                f"indexId={index_id}, "
                f"datasources={len(datasource_ids)}, "
                f"region={region}"
            )

            return index_id, datasource_ids, region

        except Exception as e:
            logger.error(f"Failed to load Kendra config from database: {e}")
            # Return safe defaults
            return None, [], "us-west-2"

    async def _apply_input_guardrails(self, messages: List[AnyMessage]) -> List[AnyMessage]:
        """
        Apply Bedrock guardrails to the latest user message.

        This method:
        1. Finds the last user (human) message in the conversation history
        2. Applies input guardrails to validate and filter user content
        3. Replaces the message with guarded content if modifications were made

        Args:
            messages: List of conversation messages

        Returns:
            Updated list of messages with guardrails applied to user input
        """
        if not messages:
            return messages

        # Find the last user message (iterate backwards)
        last_user_idx = None
        for i in range(len(messages) - 1, -1, -1):
            msg = messages[i]
            # Check if it's a HumanMessage or has type 'human'
            if isinstance(msg, HumanMessage) or (hasattr(msg, 'type') and msg.type == 'human'):
                last_user_idx = i
                break

        if last_user_idx is None:
            logger.debug("No user message found in history, skipping input guardrails")
            return messages

        # Extract content from the user message
        user_message = messages[last_user_idx]
        content = user_message.content if hasattr(user_message, 'content') else str(user_message)
        
        # Handle both string and list content formats
        if isinstance(content, str):
            original_content = content
        elif isinstance(content, list):
            # Extract text from list of content blocks
            text_parts = []
            for block in content:
                if isinstance(block, dict) and block.get('type') == 'text':
                    text_parts.append(block.get('text', ''))
            original_content = ' '.join(text_parts) if text_parts else str(content)
        else:
            original_content = str(content)

        logger.info(f"Applying input guardrails to user message (length: {len(original_content)} chars)")

        # Apply guardrails using the service
        guarded_content = await self.guardrail_service.apply_guardrail_policy(
            original_content,
            content_type="input"
        )


        # Check if content was modified
        if guarded_content != original_content:
            logger.warning(
                f"Input guardrails modified user message - "
                f"original: {len(original_content)} chars, "
                f"guarded: {len(guarded_content)} chars"
            )

            # Create new HumanMessage with guarded content
            guarded_message = HumanMessage(content=guarded_content)

            # Create new messages list with the guarded message
            updated_messages = list(messages)
            updated_messages[last_user_idx] = guarded_message

            return updated_messages
        else:
            logger.info("Input guardrails: no modifications needed")
            return messages
