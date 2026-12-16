"""
Prompt Service Module.

This module provides dynamic prompt building capabilities for agents,
including tool-specific prompt builders and configuration management.
"""

# Core configuration models
from .tool_config import ToolConfig, SubAgentConfig

# Builder factory
from .builder_factory import ToolBuilderFactory

# Individual tool builders - import these AFTER factory
from .tool_builders.kendra_builder import KendraToolBuilder
from .tool_builders.web_search_builder import WebSearchToolBuilder
from .tool_builders.generic_builder import GenericToolBuilder


def _register_builders():
    """Register all tool builders with the factory."""
    ToolBuilderFactory.register('kendra', KendraToolBuilder)
    ToolBuilderFactory.register('websearch', WebSearchToolBuilder)
    ToolBuilderFactory.register('generic', GenericToolBuilder)


# Register builders on module import
_register_builders()


__all__ = [
    # Configuration models
    'ToolConfig',
    'SubAgentConfig',
    
    # Factory
    'ToolBuilderFactory',
    
    # Tool builders
    'KendraToolBuilder',
    'WebSearchToolBuilder',
    'GenericToolBuilder',
]