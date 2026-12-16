"""
Base configuration shared across all MCP servers.

Provides transport config, mock mode detection, and common environment loading.
"""

import argparse
import os
from typing import Optional

DEFAULT_TRANSPORT = "stdio"
DEFAULT_HTTP_HOST = "0.0.0.0"
DEFAULT_HTTP_PORT = 8080
DEFAULT_HTTP_PATH = "/mcp"


class BaseTransportConfig:
    """Transport and runtime configuration shared by all MCP servers."""

    def __init__(self):
        self.transport: str = DEFAULT_TRANSPORT
        self.http_host: str = DEFAULT_HTTP_HOST
        self.http_port: int = DEFAULT_HTTP_PORT
        self.http_path: str = DEFAULT_HTTP_PATH
        self.mock_mode: bool = False

    def load_transport(self, args: Optional[argparse.Namespace] = None) -> None:
        """Load transport settings from environment and CLI args."""
        self.mock_mode = os.getenv("MOCK_MODE", "").strip().lower() == "true"

        env_transport = os.getenv("MCP_TRANSPORT", DEFAULT_TRANSPORT).strip().lower()
        cli_transport = (getattr(args, "transport", None) or "").strip().lower()
        self.transport = cli_transport or env_transport or DEFAULT_TRANSPORT

        if self.transport not in {"stdio", "streamable-http"}:
            raise ValueError("MCP transport must be one of: stdio, streamable-http")

        self.http_host = getattr(args, "host", None) or os.getenv("MCP_HTTP_HOST", DEFAULT_HTTP_HOST)
        self.http_port = int(getattr(args, "port", None) or os.getenv("MCP_HTTP_PORT", str(DEFAULT_HTTP_PORT)))
        self.http_path = getattr(args, "path", None) or os.getenv("MCP_HTTP_PATH", DEFAULT_HTTP_PATH)
