"""Generic tool prompt builder for unknown tool types."""
"""Generic tool prompt builder for unknown tool types."""
from ..base_builder import ToolPromptBuilder

class GenericToolBuilder(ToolPromptBuilder):
    """Fallback builder for generic/unknown tools."""
    
    def build_tool_prompt(self) -> str:
        """Build generic tool prompt."""
        template = self.tool_config.prompt_template
        if not template:
            return f"# Tool: {self.tool_config.tool_name}\n# (No prompt template configured)"
        
        context = self.tool_config.config_params
        return self.merge_template_fields(template, context)