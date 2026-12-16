"""
Knowledge Search MCP Server — exposes a Bedrock Knowledge Base as MCP tools.

Tools: query_support_kb (hybrid search), system_health (connectivity check).
Transports: stdio, streamable-http.

See documentation/knowledge-search-mcp-server.md for full details.
"""
import asyncio
from typing import Any, Dict

from fastmcp import FastMCP

from okta.tdi.external.common.utils import logger, default_if_absent
from okta.tdi.external.mcp.common.transport import apply_mcp_transport, parse_transport_args
from .config import KnowledgeSearchConfig
from .tools import query_support_kb_impl, system_health_impl

log = logger(__name__)


# ---------------------------------------------------------------------------
# Configuration (singleton, loaded at startup)
# ---------------------------------------------------------------------------

cfg = KnowledgeSearchConfig()


# ---------------------------------------------------------------------------
# MCP server instance
# ---------------------------------------------------------------------------

mcp = FastMCP("knowledge-search-mcp")


# ---------------------------------------------------------------------------
# MCP TOOLS
# ---------------------------------------------------------------------------

@mcp.tool(name="retrieve")
async def retrieve(query: str, threshold: float = 0, top_k: int = 8) -> Dict[str, Any]:
    """
    Search the Okta KB.

    Args:
        query: Natural language search query
        top_k: Number of top results to return (default: 8, max: 25)

    Returns:
        Structured response with ranked results, metadata, and latency info
    """
    return await query_support_kb_impl(query=query, threshold=threshold, top_k=top_k, cfg=cfg)


@mcp.tool(name="retrieve_multi")
async def retrieve_multi(queries: list[str], threshold: float = 0, top_k: int = 8) -> Dict[str, Any]:
    tasks = []
    async with asyncio.TaskGroup() as task_group:
        for query in queries:
            tasks.append(task_group.create_task(
                query_support_kb_impl(query=query, threshold=threshold, top_k=top_k, cfg=cfg)
            ))
    task_results = [
        it
        for task in tasks if task.result()["status"] == "success"
        for it in default_if_absent(task.result(), "results", [])
    ]
    task_results.sort(key=lambda it: -it["score"])
    task_results = task_results[:top_k]
    return {
        "status": "success",
        "results": task_results
    }


@mcp.tool(name="system_health")
async def system_health() -> Dict[str, Any]:
    """Report AWS connectivity and KB sync state."""
    return await system_health_impl(cfg)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main() -> None:
    """Main entry point for the Knowledge Search MCP server."""
    args = parse_transport_args("Bedrock Knowledge Base MCP server")
    cfg.load(args)

    mode_label = " (MOCK)" if cfg.mock_mode else ""
    log.info(
        f"Starting knowledge-search-mcp{mode_label}  "
        f"kb={cfg.knowledge_base_id}  "
        f"region={cfg.aws_region}  "
        f"transport={cfg.transport}"
    )

    apply_mcp_transport(mcp, cfg, args)


if __name__ == "__main__":
    main()
