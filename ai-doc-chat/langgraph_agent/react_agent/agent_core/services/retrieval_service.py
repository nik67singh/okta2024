"""Simplified Retrieval Service."""
import asyncio
import logging
import time
from typing import Dict, List, Any, Optional
from langchain_core.messages import AnyMessage, HumanMessage
from langsmith import Client, traceable
from ..utils.query_parser import QueryParser
from .mcp_retrieval_orchestrator import MCPRetrievalOrchestrator
from .retrieval_result_processor import RetrievalResultProcessor
from ..utils.context_formatter import ContextFormatter
from ..core.database import DatabaseManager
from .auth0_token_manager import Auth0TokenManager
logger = logging.getLogger(__name__)


class RetrievalService:
    """Simplified service for retrieval orchestration."""
    
    def __init__(self, 
                db_manager : DatabaseManager =None, 
                llm_service=None, 
                token_manager: Auth0TokenManager = None):
        """
        Initialize retrieval service.
        
        Args:
            db_manager: Database manager for agent configuration
            llm_service: Optional LLM service (not needed with pull_prompt)
        """
        self.db_manager = db_manager
        self.llm_service = llm_service  # Keep for backward compatibility
        self.mcp_orchestrator = MCPRetrievalOrchestrator(db_manager, token_manager)
        self.result_processor = RetrievalResultProcessor()
        self.context_formatter = ContextFormatter()
        self.user_query = None
    
    @traceable(name="generate_search_queries", run_type="llm")
    async def generate_search_queries(
        self, 
        agent_id: str,
        messages: List[AnyMessage]
    ) -> List[str]:
        """
        Generate search queries using LangSmith Hub prompt+model.
        
        Args:
            agent_id: Agent identifier
            messages: Conversation messages
            
        Returns:
            List of generated search queries
        """
        prompt_name = self.db_manager.get_question_prompt(agent_id)
        
        # Extract messages
        self.user_query = self._extract_last_user_message(messages)
        if not self.user_query:
            logger.warning("No user query found")
            return []
        
        history = self._extract_conversation_history(messages)
        
        try:
            # Pull configured chain from LangSmith (includes model)
            client = Client()
            chain = await asyncio.to_thread(
                client.pull_prompt, prompt_name, include_model=True
            )
            
            current_timestamp = time.time()
            logger.info(f"Using LangSmith prompt: {prompt_name}")
            
            # Invoke chain directly - model is already configured
            response = await chain.ainvoke({
                "question": self.user_query,
                "history": history + f"\n[Timestamp: {current_timestamp}]"
                
            })
            
            # Parse queries from response
            response_text = response.content if hasattr(response, 'content') else str(response)
            queries = QueryParser.parse_queries(response_text)
            
            logger.info(f"Generated {len(queries)} search queries")
            return queries
            
        except Exception as e:
            logger.error(f"Query generation failed: {e}", exc_info=True)
            # Fallback to original query
            return [self.user_query]
    
    @traceable(name="fetch_retrieval_context", run_type="chain")
    async def fetch_retrieval_context(
        self,
        queries: List[str],
        agent_id: str,
        index_id: str,
        datasource_ids: List[str],
        region: str = None
    ) -> Dict[str, Any]:
        """
        Fetch and process retrieval context from all sources.
        
        Args:
            queries: Search queries
            agent_id: Agent identifier
            index_id: Kendra index ID
            datasource_ids: List of datasource IDs
            region: AWS region (optional, for backward compatibility)
            
        Returns:
            Processed retrieval results with sources
        """
        if not queries:
            logger.warning("No queries provided for retrieval")
            return self._empty_results()
        
        # Fetch raw results via MCP orchestrator
        raw_results = await self.mcp_orchestrator.fetch_context(
            queries, agent_id, self.user_query, index_id, datasource_ids
        )
        
        # Process results and extract sources
        processed_results = await self.result_processor.process_results(
            raw_results["kendra_results"],
            raw_results["web_results"]
        )
        
        logger.info(
            f"Retrieved {len(processed_results['kendra_results'])} Kendra "
            f"and {len(processed_results['web_results'])} web results"
        )
        
        return processed_results
    
    def format_retrieval_context(
        self, 
        kendra_results: List[Dict],
        web_results: List[Dict]
    ) -> str:
        """
        Format retrieval context for LLM prompt injection.
        
        Args:
            kendra_results: Kendra search results
            web_results: Web search results
            
        Returns:
            Formatted context string
        """
        return self.context_formatter.format_context(kendra_results, web_results)
    
    # Helper methods for message processing
    
    def _extract_last_user_message(self, messages: List[AnyMessage]) -> str:
        """Extract the last user message from conversation."""
        for message in reversed(messages):
            if isinstance(message, HumanMessage) or (hasattr(message, 'type') and message.type == 'human'):
                content = message.content
                
                # Handle string content
                if isinstance(content, str):
                    return content
                
                # Handle list content (multimodal)
                elif isinstance(content, list):
                    for block in content:
                        if isinstance(block, dict) and block.get('type') == 'text':
                            return block.get('text', '')
                    # Fallback: join all text blocks
                    return ' '.join(
                        block.get('text', '') for block in content 
                        if isinstance(block, dict) and 'text' in block
                    )
        
        logger.warning("No user message found in conversation")
        return ""
    
    def _extract_conversation_history(
        self,
        messages: List[AnyMessage],
        max_exchanges: int = 5
    ) -> str:
        """Extract and format recent conversation history."""
        if not messages or len(messages) <= 1:
            return ""
        
        history_messages = messages[:-1]
        
        if len(history_messages) > max_exchanges * 2:
            history_messages = history_messages[-(max_exchanges * 2):]
        
        formatted_history = []
        for msg in history_messages:
            role = self._get_message_role(msg)
            content = self._get_message_content(msg)
            
            if content:
                formatted_history.append(f"{role}: {content}")
        
        return "\n".join(formatted_history) if formatted_history else ""
    
    def _get_message_role(self, message: AnyMessage) -> str:
        """Extract role from message."""
        if hasattr(message, 'type'):
            role_map = {'human': 'User', 'ai': 'Assistant', 'system': 'System'}
            return role_map.get(message.type, 'Unknown')
        elif hasattr(message, 'role'):
            return message.role.capitalize()
        return 'Unknown'
    
    def _get_message_content(self, message: AnyMessage) -> str:
        """Extract content from message."""
        if hasattr(message, 'content'):
            content = message.content
            if isinstance(content, list):
                text_parts = [
                    item.get('text', '') if isinstance(item, dict) else str(item)
                    for item in content
                ]
                return ' '.join(text_parts)
            return str(content)
        return ''
    
    def _empty_results(self) -> Dict[str, Any]:
        """Return empty results structure."""
        return {
            "kendra_results": [],
            "web_results": [],
            "sources": [],
            "kendra_confidence": None
        }