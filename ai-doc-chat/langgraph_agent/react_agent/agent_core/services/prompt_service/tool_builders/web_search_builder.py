"""Web search tool prompt builder."""
from ..base_builder import ToolPromptBuilder


class WebSearchToolBuilder(ToolPromptBuilder):
    """Builder for web search tool prompts."""
    
    def build_tool_prompt(self) -> str:
        """Build web search tool prompt."""
        template = self.tool_config.prompt_template
        if not template:
            raise ValueError("Web search tool prompt template not found")
        
        # Web search may have minimal config, just merge template
        context = self.tool_config.config_params
        return self.merge_template_fields(template, context)