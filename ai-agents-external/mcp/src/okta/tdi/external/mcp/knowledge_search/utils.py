"""
Utility functions for Knowledge Search MCP server.

Text extraction and normalization helpers for Bedrock results.
"""

# Re-export commonly used utilities from common.aws.bedrock
from okta.tdi.external.mcp.common.aws.bedrock import (
    extract_parent_text,
    extract_source_url,
    format_boto_error,
    normalize_text,
)

__all__ = [
    "extract_parent_text",
    "extract_source_url",
    "format_boto_error",
    "normalize_text",
]
