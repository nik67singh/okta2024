"""Filter tools based on type and capabilities."""
import logging
from typing import List, Any

logger = logging.getLogger(__name__)


class ToolFilterService:
    """Filters tools based on specific criteria."""
    
    RETRIEVAL_KEYWORDS = ['kendra', 'web', 'search']
    
    @staticmethod
    def filter_retrieval_tools(tools: List[Any]) -> List[Any]:
        """
        Filter out Kendra and Web Search tools from the tool list.
        These tools are called upfront in InitializeNode.
        
        Args:
            tools: List of all MCP tools
            
        Returns:
            List of tools without retrieval tools
        """
        filtered = []
        removed = []
        
        for tool in tools:
            tool_name = str(getattr(tool, 'name', '')).lower()
            
            # Check if it's a retrieval tool
            is_retrieval = any(
                keyword in tool_name 
                for keyword in ToolFilterService.RETRIEVAL_KEYWORDS
            )
            
            if is_retrieval:
                removed.append(tool_name)
            else:
                filtered.append(tool)
        
        if removed:
            logger.info(f"Filtered out {len(removed)} retrieval tools: {removed}")
        
        logger.info(f"Tool filtering: {len(tools)} → {len(filtered)} tools")
        return filtered
    
    @staticmethod
    def filter_by_capability(
        tools: List[Any],
        required_capabilities: List[str]
    ) -> List[Any]:
        """
        Filter tools that have specific capabilities.
        
        Args:
            tools: List of tools
            required_capabilities: List of capability names
            
        Returns:
            List of tools with required capabilities
        """
        filtered = []
        
        for tool in tools:
            tool_caps = getattr(tool, 'capabilities', [])
            if any(cap in tool_caps for cap in required_capabilities):
                filtered.append(tool)
        
        logger.info(
            f"Capability filtering ({required_capabilities}): "
            f"{len(tools)} → {len(filtered)} tools"
        )
        return filtered