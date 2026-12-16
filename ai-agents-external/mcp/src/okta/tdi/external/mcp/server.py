"""
Unified MCP Server — single server exposing all KB and Salesforce tools.

Consolidates knowledge-search-mcp and salesforce-mcp into one FastMCP instance.
All business logic remains in domain modules (knowledge_search/, salesforce/).
This server is a thin registration shell that delegates to _impl functions.

Tools (9 total):
  KB:  retrieve, retrieve_multi
  SF:  user_profile, sf_get_case, sf_query_cases,
       sf_describe_case, sf_get_contact, sf_system_health
  Ops: system_health (combined KB + SF)

Resources:
  sf://org/limits

Prompts:
  sf_case_investigation

Transports: stdio, streamable-http.
Set MOCK_MODE=true to run without AWS/Salesforce infrastructure.
"""

import asyncio
import json
import os
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_headers

from okta.tdi.external.common.cache.client import close_cache_client
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import logger, default_if_absent
from okta.tdi.external.mcp.common.transport import apply_mcp_transport, parse_transport_args

# Domain configs
from okta.tdi.external.mcp.knowledge_search.config import KnowledgeSearchConfig
from okta.tdi.external.mcp.salesforce.config import SalesforceConfig

# Domain tool implementations
from okta.tdi.external.mcp.knowledge_search.tools import (
    query_support_kb_impl,
    system_health_impl as kb_system_health_impl,
)
from okta.tdi.external.mcp.salesforce.tools import (
    sf_describe_case_impl,
    sf_get_case_impl,
    sf_get_contact_impl,
    sf_query_cases_impl,
    sf_system_health_impl,
    sf_user_profile_impl,
)
from okta.tdi.external.mcp.salesforce.mock_data import MOCK_ORG_LIMITS

log = logger(__name__)


# ---------------------------------------------------------------------------
# Unified configuration (composes KB + SF configs)
# ---------------------------------------------------------------------------

class UnifiedConfig:
    """Loads both Knowledge Search and Salesforce configs."""

    def __init__(self):
        self.kb = KnowledgeSearchConfig()
        self.sf = SalesforceConfig()

    def load(self, args=None) -> "UnifiedConfig":
        self.kb.load(args)
        self.sf.load(args)
        return self

    @property
    def transport(self) -> str:
        return self.kb.transport

    @property
    def mock_mode(self) -> bool:
        return self.kb.mock_mode and self.sf.mock_mode


cfg = UnifiedConfig()


# ---------------------------------------------------------------------------
# MCP server instance
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(server):
    yield
    await close_cache_client()


mcp = FastMCP("unified-mcp", lifespan=lifespan)


# ---------------------------------------------------------------------------
# KB TOOLS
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
    return await query_support_kb_impl(query=query, threshold=threshold, top_k=top_k, cfg=cfg.kb)


@mcp.tool(name="retrieve_multi")
async def retrieve_multi(queries: list[str], threshold: float = 0, top_k: int = 8) -> Dict[str, Any]:
    """
    Search the Okta KB with multiple queries in parallel.

    Args:
        queries: List of natural language search queries
        threshold: Minimum score threshold (default: 0)
        top_k: Number of top results to return (default: 8, max: 25)

    Returns:
        Merged and ranked results from all queries
    """
    tasks = []
    async with asyncio.TaskGroup() as task_group:
        for query in queries:
            tasks.append(task_group.create_task(
                query_support_kb_impl(query=query, threshold=threshold, top_k=top_k, cfg=cfg.kb)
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
        "results": task_results,
    }


# ---------------------------------------------------------------------------
# SF TOOLS
# ---------------------------------------------------------------------------

@mcp.tool(name="user_profile")
async def user_profile(ref_id: str) -> Dict[str, Any]:
    """
    Get authenticated user's Salesforce profile with contact info and cases.

    Used by the backend agent to personalize responses:
    - Address user by name in greetings
    - Include case context when user asks about their cases
    - Add user's cases as dynamic intent categories

    Args:
        ref_id: Identity reference ID provided by the calling agent

    Returns:
        Dict matching common.agent.state.UserProfile:
        {
            "name": "Jane Doe",
            "cases": [
                {
                    "case_id": str,
                    "case_status": str,
                    "case_title": str,
                    "case_description": str
                }
            ]
        }
    """
    return await sf_user_profile_impl(cfg.sf, ref_id=ref_id)


@mcp.tool(name="sf_get_case")
async def sf_get_case(case_id: str) -> Dict[str, Any]:
    """
    Retrieve a Salesforce case by ID with all details.

    Args:
        case_id: The Salesforce Case ID (e.g., 500MOCK000001)

    Returns full case details including Subject, Status, Priority, Description, etc.
    """
    return await sf_get_case_impl(case_id, cfg.sf)


@mcp.tool(name="sf_query_cases")
async def sf_query_cases(
    account_id: Optional[str] = None,
    contact_id: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    limit: int = 50,
) -> Dict[str, Any]:
    """
    Query cases with optional filters.

    Args:
        account_id: Filter by Salesforce Account ID
        contact_id: Filter by Salesforce Contact ID
        status: Filter by status (Open, In Progress, Escalated, Closed, etc.)
        priority: Filter by priority (Low, Medium, High, Critical)
        limit: Maximum number of cases to return (default: 50, max: 200)

    Returns matching cases.
    """
    return await sf_query_cases_impl(account_id, contact_id, status, priority, limit, cfg.sf)


@mcp.tool(name="sf_describe_case")
async def sf_describe_case() -> Dict[str, Any]:
    """
    Get the Case object schema/metadata.
    Returns field definitions (name, type, label, required) for the Case object.
    """
    return await sf_describe_case_impl(cfg.sf)


@mcp.tool(name="sf_get_contact")
async def sf_get_contact() -> Dict[str, Any]:
    """
    Retrieve the authenticated user's Salesforce profile.

    Requires the X-Ref-Id header to identify the user. The Salesforce user_id
    is resolved automatically from the federated token.

    Returns user details including Name, Email, Phone, Title, etc.
    """
    headers = get_http_headers(include={"x-ref-id"})
    ref_id = headers.get("x-ref-id") or None
    return await sf_get_contact_impl(cfg.sf, ref_id=ref_id)


@mcp.tool(name="sf_system_health")
async def sf_system_health() -> Dict[str, Any]:
    """
    Check Salesforce connectivity, API limits, and server status.
    Use this to verify the Salesforce connection before running queries.
    """
    return await sf_system_health_impl(cfg.sf)


# ---------------------------------------------------------------------------
# UNIFIED HEALTH
# ---------------------------------------------------------------------------

@mcp.tool(name="system_health")
async def system_health() -> Dict[str, Any]:
    """
    Combined health check for all domains (Knowledge Search + Salesforce).
    Reports connectivity and status for each subsystem.
    """
    kb_health = await kb_system_health_impl(cfg.kb)
    sf_health = await sf_system_health_impl(cfg.sf)

    # Determine overall status
    kb_ok = kb_health.get("status") == "success" or kb_health.get("healthy", False)
    sf_ok = sf_health.get("status") == "success" or sf_health.get("healthy", False)

    return {
        "status": "success" if (kb_ok and sf_ok) else "degraded",
        "knowledge_search": kb_health,
        "salesforce": sf_health,
    }


# ---------------------------------------------------------------------------
# MCP RESOURCES
# ---------------------------------------------------------------------------

@mcp.resource("sf://org/limits")
async def sf_org_limits() -> str:
    """Current Salesforce org API limits and usage."""
    if cfg.sf.mock_mode:
        return json.dumps(MOCK_ORG_LIMITS, indent=2)
    return json.dumps({"error": "Production Salesforce client not yet integrated."})


# ---------------------------------------------------------------------------
# MCP PROMPTS
# ---------------------------------------------------------------------------

@mcp.prompt(name="sf_case_investigation")
async def sf_case_investigation_prompt(case_id: str) -> str:
    """Structured prompt for investigating a Salesforce support case."""
    return f"""You are investigating Salesforce Case {case_id}. Follow these steps:

1. **Retrieve the case**: Use sf_get_case with case_id="{case_id}"
   to get the case details (Subject, Status, Priority, Description, ContactId, AccountId).

2. **Get contact information**: If the case has a ContactId, use sf_get_contact
   to retrieve contact details (Name, Email, Phone, Title).

3. **Search for related cases**: If the case has an AccountId or ContactId,
   use sf_query_cases with appropriate filters to find related cases for context.

4. **Check knowledge base**: Use the retrieve tool to search the knowledge base
   for relevant documentation about the issue.

5. **Summarize findings**: Provide a summary with:
   - Case details and current status
   - Contact information and context
   - Related cases or patterns
   - Relevant documentation/KB articles
   - Recommended next steps
"""


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def init_env():
    """Initialize environment singleton with cache configuration."""
    Env.set_current(
        default_env={
            "service_name": "mcp-unified",
            "cache_uri": "memory",
        },
        os_env={
            "cache_uri": "CACHE_URI",
        },
        secrets_env={
            "secrets_name": os.getenv("APP_CONFIG_SECRET_NAME"),
            "parameters": {
                "cache_uri": "CACHE_URI",
            },
        } if os.getenv("APP_CONFIG_SECRET_NAME") is not None else None,
    )


def main() -> None:
    """Main entry point for the Unified MCP server."""
    args = parse_transport_args("Unified MCP server (Knowledge Search + Salesforce)")
    init_env()
    cfg.load(args)

    kb_label = " (MOCK)" if cfg.kb.mock_mode else ""
    sf_label = " (MOCK)" if cfg.sf.mock_mode else ""
    log.info(
        f"Starting unified-mcp  "
        f"KB{kb_label}: kb={cfg.kb.knowledge_base_id}  "
        f"SF{sf_label}: instance={cfg.sf.instance_url}  "
        f"transport={cfg.transport}"
    )

    apply_mcp_transport(mcp, cfg.kb, args)


if __name__ == "__main__":
    main()
