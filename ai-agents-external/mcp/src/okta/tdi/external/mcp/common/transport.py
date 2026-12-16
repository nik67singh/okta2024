"""
Unified transport configuration and setup for all MCP servers.

Provides:
- parse_transport_args(): CLI argument parser
- apply_mcp_transport(): Configure and run FastMCP server with transport settings
"""

import argparse
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastmcp import FastMCP
    from .config import BaseTransportConfig


def parse_transport_args(description: str = "MCP server") -> argparse.Namespace:
    """
    Parse standard MCP transport CLI arguments.

    Args:
        description: Server description for help text

    Returns:
        Parsed arguments namespace
    """
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        help="MCP transport type (default: stdio or MCP_TRANSPORT env var)"
    )
    parser.add_argument(
        "--host",
        default=os.getenv("MCP_HTTP_HOST", "0.0.0.0"),
        help="HTTP host for streamable-http transport (default: 0.0.0.0)"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("MCP_HTTP_PORT", "8080")),
        help="HTTP port for streamable-http transport (default: 8080)"
    )
    parser.add_argument(
        "--path",
        default=os.getenv("MCP_HTTP_PATH", "/mcp"),
        help="HTTP path for streamable-http transport (default: /mcp)"
    )
    return parser.parse_args()


def apply_mcp_transport(
    server: "FastMCP",
    config: "BaseTransportConfig",
    args: argparse.Namespace
) -> None:
    """
    Configure and run MCP server with transport settings.

    Handles:
    - stdio transport (default)
    - streamable-http with host/port/path passed as run() kwargs

    Args:
        server: FastMCP server instance
        config: Configuration with transport settings
        args: CLI arguments from parse_transport_args()
    """
    if config.transport == "streamable-http":
        # FastMCP 3.x: host/port/path are kwargs to run(), not instance settings.
        server.run(
            transport="streamable-http",
            host=args.host,
            port=args.port,
            path=args.path,
        )
    else:
        # stdio is the default transport
        server.run(transport="stdio")
