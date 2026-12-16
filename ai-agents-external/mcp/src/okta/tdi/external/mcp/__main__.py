"""
Unified CLI entry point for running MCP servers.

Usage:
  # Run the unified server (default — all tools in one endpoint)
  python -m okta.tdi.external.mcp
  python -m okta.tdi.external.mcp --mode unified

  # Run individual servers (backward compatibilty)
  python -m okta.tdi.external.mcp --mode knowledge-search
  python -m okta.tdi.external.mcp --mode salesforce

  # Override transport
  python -m okta.tdi.external.mcp --mode unified --transport streamable-http --port 8080
"""

import argparse
import os
import sys

from okta.tdi.external.common.utils import logger

log = logger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="MCP Server — unified entry point for individual domain servers",
    )
    parser.add_argument(
        "--mode",
        choices=["unified", "knowledge-search", "salesforce"],
        default=os.getenv("MCP_MODE", "unified"),
        help="Which server to run (default: unified)",
    )
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], help="MCP transport type")
    parser.add_argument("--host", default=os.getenv("MCP_HTTP_HOST", "0.0.0.0"), help="HTTP host")
    parser.add_argument("--port", type=int, default=int(os.getenv("MCP_HTTP_PORT", "8080")), help="HTTP port")
    parser.add_argument("--path", default=os.getenv("MCP_HTTP_PATH", "/mcp"), help="HTTP path")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    mode = args.mode

    log.info(f"MCP entry point  mode={mode}")

    if mode == "unified":
        from okta.tdi.external.mcp.server import main as unified_main
        sys.argv = _rebuild_argv(args)
        unified_main()

    elif mode == "knowledge-search":
        from okta.tdi.external.mcp.knowledge_search.server import main as ks_main
        sys.argv = _rebuild_argv(args)
        ks_main()

    elif mode == "salesforce":
        from okta.tdi.external.mcp.salesforce.server import main as sf_main
        sys.argv = _rebuild_argv(args)
        sf_main()


def _rebuild_argv(args: argparse.Namespace) -> list:
    """Rebuild sys.argv for the target server's argparse (drop --mode)."""
    argv = [sys.argv[0]]
    if args.transport:
        argv.extend(["--transport", args.transport])
    if args.host:
        argv.extend(["--host", args.host])
    if args.port:
        argv.extend(["--port", str(args.port)])
    if args.path:
        argv.extend(["--path", args.path])
    return argv


if __name__ == "__main__":
    main()
