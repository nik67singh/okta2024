"""Orchestrates MCP calls to Kendra and Web Search."""
import asyncio
import json
import logging
from typing import Dict, List, Any, Optional
from langchain_mcp_adapters.client import MultiServerMCPClient
from langsmith import traceable

# Import internal modules
from ..core.database import DatabaseManager
from .document_merger_service import DocumentMergerService
from .kendra_result_builder import KendraResultBuilder
from .mcp_service import MCPService
from .auth0_token_manager import Auth0TokenManager

logger = logging.getLogger(__name__)


class MCPRetrievalOrchestrator:
    """Handles MCP server configuration and parallel retrieval calls."""
    
    def __init__(self, 
                db_manager: DatabaseManager,
                token_manager: Auth0TokenManager):
        self.db_manager = db_manager
        self.document_merger = DocumentMergerService()
        self.result_builder = KendraResultBuilder()
        # Use MCPService for server configuration
        self.mcp_service = MCPService(db_manager, token_manager)
    
    @traceable(name="batch_retrieval_mcp", run_type="chain")
    async def fetch_context(
        self,
        queries: List[str],
        agent_id: str,
        user_query: str,
        index_id: Optional[str],
        datasource_ids: List[str]
    ) -> Dict[str, Any]:
        """Fetch context from enabled retrieval sources."""
        if not queries:
            logger.info("No queries provided")
            return self._empty_results()
        
        # Get enabled tools
        mcp_tools = self.db_manager.get_mcp_tools(agent_id)
        kendra_enabled = self._is_kendra_enabled(mcp_tools)
        web_enabled = self._is_web_enabled(mcp_tools)
        
        if not (kendra_enabled or web_enabled):
            logger.info("No retrieval tools enabled")
            return self._empty_results()
        
        # Get MCP server config with auth headers from MCPService (async)
        mcp_servers = await self.mcp_service.get_mcp_servers_config(agent_id)
        if not mcp_servers:
            return self._empty_results()
        
        # Filter servers based on enabled tools
        mcp_servers = self._filter_servers(mcp_servers, kendra_enabled, web_enabled)
        if not mcp_servers:
            return self._empty_results()
        
        # Create client and get tools
        try:
            client = MultiServerMCPClient(mcp_servers)
            tools = await client.get_tools()
            
            if not tools:
                logger.warning("No MCP tools discovered")
                return self._empty_results()
        
        # Execute parallel retrieval
        
            return await self._execute_parallel_retrieval(
                tools, queries, user_query, kendra_enabled, web_enabled,
                index_id, datasource_ids
            )
        except Exception as e:
            logger.error(f"Error during parallel retrieval execution: {e}", exc_info=True)
            # Return empty results rather than failing completely
            return self._empty_results()
    
    async def _execute_parallel_retrieval(
        self, tools, queries, user_query, kendra_enabled, web_enabled,
        index_id, datasource_ids
    ) -> Dict[str, Any]:
        """Execute Kendra and Web Search in parallel."""
        tasks = []
        
        # Add Kendra task if enabled and has datasources
        if kendra_enabled and datasource_ids:
            tasks.append(self._call_kendra(
                tools, queries, user_query, index_id, datasource_ids
            ))
        elif kendra_enabled:
            logger.warning("Kendra enabled but datasource_ids is empty - skipping")
        
        # Add Web Search task if enabled
        if web_enabled:
            tasks.append(self._call_web(tools, queries, user_query))
        
        # Wait for results
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        kendra_results, web_results = [], []
        for result in results:
            if isinstance(result, Exception):
                logger.warning(f"MCP call failed: {result}")
                continue
            
            if result.get('tool_name') == 'kendra':
                # Merge documents with Excel attachments
                documents = result.get('results', [])
                excel_attachments = result.get('excel_attachments', [])
                
                merged = self.document_merger.merge_documents_with_attachments(
                    documents, excel_attachments
                )
                kendra_results = self.result_builder.build_results(merged)
                
                logger.info(
                    f"Processed {len(documents)} Kendra documents, "
                    f"{len(excel_attachments)} Excel attachments, "
                    f"merged into {len(kendra_results)} results"
                )
            elif result.get('tool_name') == 'web':
                web_results = result.get('results', [])
        
        return {
            "kendra_results": kendra_results[:10],
            "web_results": web_results[:10]
        }
    
    @traceable(name="kendra_mcp_batch_query", run_type="tool")
    async def _call_kendra(
        self, tools, queries, user_query, index_id, datasource_ids
    ) -> Dict[str, Any]:
        """Call Kendra MCP tool."""
        kendra_tool = self._find_tool(tools, 'kendra')
        if not kendra_tool:
            return {"tool_name": "kendra", "results": [], "excel_attachments": []}
        
        try:
            result = await kendra_tool.ainvoke({
                "original_query": user_query,
                "queries": queries,
                "indexId": index_id,
                "datasource_ids": datasource_ids
            })
            
            if isinstance(result, str):
                result = json.loads(result)
            
            return {
                "tool_name": "kendra",
                "results": result.get('results', []),
                "excel_attachments": result.get('excel_attachments', [])
            }
        except Exception as e:
            logger.error(f"Kendra call failed: {e}", exc_info=True)
            return {"tool_name": "kendra", "results": [], "excel_attachments": []}
    
    @traceable(name="web_search_mcp_batch_query", run_type="tool")
    async def _call_web(self, tools, queries, user_query) -> Dict[str, Any]:
        """Call Web Search MCP tool."""
        web_tool = self._find_tool(tools, ['web', 'search', 'domain'])
        if not web_tool:
            return {"tool_name": "web", "results": []}
        
        try:
            result = await web_tool.ainvoke({
                "original_query": user_query,
                "queries": queries
            })
            
            if isinstance(result, str):
                result = json.loads(result)
            
            return {
                "tool_name": "web",
                "results": result.get('results', [])
            }
        except Exception as e:
            logger.error(f"Web search failed: {e}", exc_info=True)
            return {"tool_name": "web", "results": []}
    
    def _is_kendra_enabled(self, mcp_tools: List[Dict]) -> bool:
        return any('kendra' in t.get('mcp_server_name', '').lower() for t in mcp_tools)
    
    def _is_web_enabled(self, mcp_tools: List[Dict]) -> bool:
        return any('web' in t.get('mcp_server_name', '').lower() for t in mcp_tools)
    
    def _filter_servers(self, mcp_servers: Dict, kendra_enabled: bool, web_enabled: bool) -> Dict:
        """Filter MCP servers based on enabled tools."""
        filtered = {}
        for server_name, config in mcp_servers.items():
            is_kendra = 'kendra' in server_name.lower()
            is_web = 'web' in server_name.lower()
            
            if (is_kendra and kendra_enabled) or (is_web and web_enabled):
                filtered[server_name] = config
        
        return filtered
    
    def _find_tool(self, tools, keywords):
        """Find tool by keyword(s)."""
        if isinstance(keywords, str):
            keywords = [keywords]
        
        for tool in tools:
            name = str(getattr(tool, 'name', '')).lower()
            if any(kw in name for kw in keywords):
                return tool
        return None
    
    def _empty_results(self) -> Dict[str, Any]:
        return {"kendra_results": [], "web_results": []}