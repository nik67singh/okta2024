"""
Salesforce MCP Server — exposes Salesforce case management and contact tools.

Tools:
  - sf_get_case         : Get a case by ID with full details
  - sf_query_cases      : Query cases with filters (by account, contact, status, etc.)
  - sf_describe_case    : Get Case object schema/metadata
  - sf_get_contact      : Get contact information by ID
  - sf_system_health    : Check connectivity and org limits

Resources:
  - sf://org/limits     : Current API limits and usage

Transports: stdio, streamable-http.
Set MOCK_MODE=true to run without Salesforce infrastructure.

See documentation/multi_mcp.md for architecture details.
"""

import json
import os
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_headers

from okta.tdi.external.common.cache.client import close_cache_client
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import logger
from okta.tdi.external.mcp.common.transport import apply_mcp_transport, parse_transport_args
from .config import SalesforceConfig
from .mock_data import MOCK_ORG_LIMITS
from .tools import (
    sf_describe_case_impl,
    sf_get_case_impl,
    sf_get_contact_impl,
    sf_query_cases_impl,
    sf_system_health_impl,
    sf_user_profile_impl,
)

log = logger(__name__)


# ---------------------------------------------------------------------------
# Configuration (singleton, loaded at startup)
# ---------------------------------------------------------------------------

cfg = SalesforceConfig()


# ---------------------------------------------------------------------------
# MCP server instance
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(server):
    yield
    await close_cache_client()

mcp = FastMCP("salesforce-mcp", lifespan=lifespan)


# ---------------------------------------------------------------------------
# MCP TOOLS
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
    return await sf_user_profile_impl(cfg, ref_id=ref_id)


@mcp.tool(name="sf_get_case")
async def sf_get_case(case_id: str) -> Dict[str, Any]:
    """
    Retrieve a Salesforce case by ID with all details.

    Args:
        case_id: The Salesforce Case ID (e.g., 500MOCK000001)

    Returns full case details including Subject, Status, Priority, Description, etc.
    """
    return await sf_get_case_impl(case_id, cfg)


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
    return await sf_query_cases_impl(account_id, contact_id, status, priority, limit, cfg)


@mcp.tool(name="sf_describe_case")
async def sf_describe_case() -> Dict[str, Any]:
    """
    Get the Case object schema/metadata.
    Returns field definitions (name, type, label, required) for the Case object.
    """
    return await sf_describe_case_impl(cfg)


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
    return await sf_get_contact_impl(cfg, ref_id=ref_id)


@mcp.tool(name="sf_system_health")
async def sf_system_health() -> Dict[str, Any]:
    """
    Check Salesforce connectivity, API limits, and server status.
    Use this to verify the Salesforce connection before running queries.
    """
    return await sf_system_health_impl(cfg)


# ---------------------------------------------------------------------------
# MCP RESOURCES
# ---------------------------------------------------------------------------

@mcp.resource("sf://org/limits")
async def sf_org_limits() -> str:
    """Current Salesforce org API limits and usage."""
    if cfg.mock_mode:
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

4. **Check knowledge base**: If a knowledge search server is available, use the retrieve tool
   to search the knowledge base for relevant documentation about the issue.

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
            "service_name": "mcp-salesforce",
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
    """Main entry point for the Salesforce MCP server."""
    args = parse_transport_args("Salesforce MCP server")
    init_env()
    cfg.load(args)

    mode_label = " (MOCK)" if cfg.mock_mode else ""
    log.info(
        f"Starting salesforce-mcp{mode_label}  "
        f"instance={cfg.instance_url}  "
        f"transport={cfg.transport}  "
        f"read_only={cfg.read_only}"
    )

    apply_mcp_transport(mcp, cfg, args)


if __name__ == "__main__":
    main()
