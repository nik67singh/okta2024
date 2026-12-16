"""Base class for tool prompt builders."""
from abc import ABC, abstractmethod
from typing import Dict, Any


class ToolPromptBuilder(ABC):
    """Base class for building tool-specific prompts."""
    
    def __init__(self, tool_config):
        self.tool_config = tool_config
    
    @abstractmethod
    def build_tool_prompt(self) -> str:
        """Build the tool-specific prompt."""
        pass
    
    def merge_template_fields(self, template: str, context: Dict[str, Any]) -> str:
        """Merge template fields with context."""
        try:
            return template.format(**context)
        except KeyError as e:
            raise ValueError(f"Missing template field: {e}")