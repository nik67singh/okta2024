"""Tool builder factory and base builder interface."""
import logging
from .tool_config import ToolConfig
from .tool_builders.generic_builder import GenericToolBuilder
from .base_builder import ToolPromptBuilder
# ... other imports

logger = logging.getLogger(__name__)


class ToolBuilderFactory:
    """Factory for creating tool-specific builders."""
    
    _builders = {}
    
    @classmethod
    def register(cls, tool_type: str, builder_class):
        """Register a builder for a tool type."""
        cls._builders[tool_type] = builder_class
        logger.info(f"Registered builder for tool type: {tool_type}")
    
    @classmethod
    def create(cls, tool_config: 'ToolConfig') -> ToolPromptBuilder:
        """Create appropriate builder based on tool type."""
        builder_class = cls._builders.get(tool_config.tool_type)
        
        if not builder_class:
            logger.warning(f"No builder found for {tool_config.tool_type}, using GenericBuilder")
            return GenericToolBuilder(tool_config)
        
        return builder_class(tool_config)