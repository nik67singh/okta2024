"""Data classes for tool and subagent configuration."""
from dataclasses import dataclass
from typing import List, Optional, Dict, Any


@dataclass
class ToolConfig:
    """Configuration for a tool."""
    tool_name: str
    tool_type: str  # 'kendra', 'websearch', 'generic'
    is_enabled: bool
    config_params: Dict[str, Any]  # index_id, datasource_ids, region, etc.
    prompt_template: Optional[str] = None


@dataclass
class SubAgentConfig:
    """Configuration for a subagent."""
    subagent_name: str
    subagent_type: str  # 'kendra', 'websearch', 'generic'
    is_enabled: bool
    prompt_template: Optional[str] = None