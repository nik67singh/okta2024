"""Kendra-specific tool prompt builder."""
from ..base_builder import ToolPromptBuilder 
from typing import Dict, Any

class KendraToolBuilder(ToolPromptBuilder):
    """Builder for Kendra tool prompts."""
    
    def build_tool_prompt(self) -> str:
        """Build Kendra tool prompt with merged config."""
        template = self.tool_config.prompt_template
        if not template:
            raise ValueError("Kendra tool prompt template not found")
        
        # Extract Kendra-specific config
        config_params = self.tool_config.config_params
        index_id = config_params.get('index_id', '')
        datasource_ids = config_params.get('datasource_ids', [])
        region = config_params.get('region', 'us-west-2')
        
        # Format datasource_ids as JSON array
        datasource_ids_str = str(datasource_ids).replace("'", '"')
        
        # Build datasource instruction
        if datasource_ids:
            datasource_instruction = (
                f"datasource_ids[List[str]]: {datasource_ids_str} "
                "(REQUIRED: You MUST always include this exact list in every KendraAdvancedRAGQuery call. "
                "This must be an actual list/array, not a string)."
            )
        else:
            datasource_instruction = "datasource_ids: [] (REQUIRED: Do not call KendraAdvancedRAGQuery at all)."
        
        # Merge context
        context = {
            'index_id': index_id,
            'datasource_ids': datasource_ids_str,
            'datasource_instruction': datasource_instruction,
            'region': region
        }
        
        return self.merge_template_fields(template, context)