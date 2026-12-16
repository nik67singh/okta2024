"""
Tool implementations for Salesforce MCP server.

Business logic for all Salesforce tools:
- sf_get_case: Retrieve case by ID
- sf_query_cases: Query cases with filters
- sf_describe_case: Get Case object schema
- sf_get_contact: Retrieve contact by ID
- sf_system_health: Health check
"""

import time
import uuid
from typing import Any, Dict, Optional

from okta.tdi.external.common.http import fetch_json
from okta.tdi.external.common.utils import logger
from okta.tdi.external.mcp.common.errors import ErrorCategory, MCPToolError
from .config import SalesforceConfig
from .mock_data import MOCK_FIELD_SCHEMAS, MOCK_ORG_LIMITS, MOCK_RECORDS
from .utils import filter_cases

log = logger(__name__)


async def sf_get_case_impl(case_id: str, cfg: SalesforceConfig) -> Dict[str, Any]:
    """
    Retrieve a Salesforce case by ID.

    Args:
        case_id: Case ID (e.g., 500MOCK000001)
        cfg: Salesforce configuration

    Returns:
        Dict with status, case details, request_id
    """
    request_id = uuid.uuid4().hex[:12]

    if not case_id:
        return MCPToolError(
            category=ErrorCategory.CLIENT_ERROR,
            error_code="INVALID_INPUT",
            message="case_id is required.",
            query_id=request_id,
        ).to_dict()

    if cfg.mock_mode:
        cases = MOCK_RECORDS.get("Case", [])
        for case in cases:
            if case.get("Id") == case_id:
                log.info(f"Mock get case  request_id={request_id}  case_id={case_id}")
                return {"status": "success", "case": case, "request_id": request_id, "mock": True}

        return MCPToolError(
            category=ErrorCategory.CLIENT_ERROR,
            error_code="NOT_FOUND",
            message=f"No Case found with Id '{case_id}'.",
            query_id=request_id,
        ).to_dict()

    return MCPToolError(
        category=ErrorCategory.SERVER_ERROR,
        error_code="NOT_IMPLEMENTED",
        message="Production Salesforce client not yet integrated. Use MOCK_MODE=true.",
        query_id=request_id,
    ).to_dict()


async def sf_query_cases_impl(
    account_id: Optional[str],
    contact_id: Optional[str],
    status: Optional[str],
    priority: Optional[str],
    limit: int,
    cfg: SalesforceConfig,
) -> Dict[str, Any]:
    """
    Query cases with optional filters.

    Args:
        account_id: Filter by Account ID
        contact_id: Filter by Contact ID
        status: Filter by status
        priority: Filter by priority
        limit: Max results (capped at 200)
        cfg: Salesforce configuration

    Returns:
        Dict with status, cases list, latency_ms, request_id
    """
    request_id = uuid.uuid4().hex[:12]
    started = time.perf_counter()

    if limit > 200:
        limit = 200

    filters = {}
    if account_id:
        filters["AccountId"] = account_id
    if contact_id:
        filters["ContactId"] = contact_id
    if status:
        filters["Status"] = status
    if priority:
        filters["Priority"] = priority

    if cfg.mock_mode:
        cases = filter_cases(list(MOCK_RECORDS.get("Case", [])), filters) if filters else list(MOCK_RECORDS.get("Case", []))
        cases = cases[:limit]

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        log.info(f"Mock query cases  request_id={request_id}  results={len(cases)}  filters={filters}")
        return {
            "status": "success",
            "total_size": len(cases),
            "cases": cases,
            "latency_ms": elapsed_ms,
            "request_id": request_id,
            "mock": True,
        }

    return MCPToolError(
        category=ErrorCategory.SERVER_ERROR,
        error_code="NOT_IMPLEMENTED",
        message="Production Salesforce client not yet integrated. Use MOCK_MODE=true.",
        query_id=request_id,
    ).to_dict()


async def sf_describe_case_impl(cfg: SalesforceConfig) -> Dict[str, Any]:
    """
    Get Case object schema/metadata.

    Args:
        cfg: Salesforce configuration

    Returns:
        Dict with status, field definitions, request_id
    """
    request_id = uuid.uuid4().hex[:12]

    if cfg.mock_mode:
        fields = MOCK_FIELD_SCHEMAS.get("Case", [])
        return {
            "status": "success",
            "sobject_name": "Case",
            "field_count": len(fields),
            "fields": fields,
            "request_id": request_id,
            "mock": True,
        }

    return MCPToolError(
        category=ErrorCategory.SERVER_ERROR,
        error_code="NOT_IMPLEMENTED",
        message="Production Salesforce client not yet integrated. Use MOCK_MODE=true.",
        query_id=request_id,
    ).to_dict()


async def sf_get_contact_impl(
    cfg: SalesforceConfig,
    ref_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Retrieve the authenticated user's Salesforce profile.

    In non-mock mode, uses the ref_id to obtain a federated SF token and
    user_id from cfg.token_provider (cached), then queries the User object.

    Args:
        cfg: Salesforce configuration (includes token_provider when not mock)
        ref_id: Reference ID from X-Ref-Id header (required in non-mock mode)

    Returns:
        Dict with status, contact/user details, request_id
    """
    request_id = uuid.uuid4().hex[:12]

    if cfg.mock_mode:
        contacts = MOCK_RECORDS.get("Contact", [])
        if contacts:
            contact = contacts[0]
            log.info(f"Mock get contact  request_id={request_id}")
            return {"status": "success", "contact": contact, "request_id": request_id, "mock": True}

        return MCPToolError(
            category=ErrorCategory.SERVER_ERROR,
            error_code="NO_MOCK_DATA",
            message="No mock contact data available.",
            query_id=request_id,
        ).to_dict()

    #  Below is the non-mock flow: obtain federated token + user_id from IDGW / userinfo

    if not ref_id:
        return MCPToolError(
            category=ErrorCategory.CLIENT_ERROR,
            error_code="MISSING_REF_ID",
            message="X-Ref-Id header is required to obtain a Salesforce token.",
            query_id=request_id,
        ).to_dict()

    sf_token, sf_user_id = await cfg.token_provider.get_credentials(ref_id)
    if not sf_token or not sf_user_id:
        return MCPToolError(
            category=ErrorCategory.EXTERNAL_ERROR,
            error_code="TOKEN_EXCHANGE_FAILED",
            message="Failed to obtain federated Salesforce token or user_id from IDGW.",
            retryable=True,
            query_id=request_id,
        ).to_dict()

    query = f"SELECT+Id,FirstName,LastName,Email,Phone,Title,AccountId+FROM+User+WHERE+Id='{sf_user_id}'"
    api_url = f"{cfg.instance_url}/services/data/{cfg.api_version}/query/?q={query}"

    try:
        result = await fetch_json(
            url=api_url,
            method="GET",
            headers={"Authorization": f"Bearer {sf_token}"},
            timeout=30,
        )
        records = result.get("records", [])
        if not records:
            return MCPToolError(
                category=ErrorCategory.CLIENT_ERROR,
                error_code="NOT_FOUND",
                message="No Salesforce user found for the authenticated identity.",
                query_id=request_id,
            ).to_dict()

        log.info(f"Get user request_id={request_id}")
        return {"status": "success", "user": records[0], "request_id": request_id}
    except Exception as e:
        error_msg = str(e)
        log.exception(f"Salesforce API error  request_id={request_id}")
        return MCPToolError(
            category=ErrorCategory.EXTERNAL_ERROR,
            error_code="SF_API_ERROR",
            message=f"Salesforce API call failed: {error_msg}",
            retryable=True,
            query_id=request_id,
        ).to_dict()


async def sf_system_health_impl(cfg: SalesforceConfig) -> Dict[str, Any]:
    """
    Check Salesforce connectivity, API limits, and server status.

    Args:
        cfg: Salesforce configuration

    Returns:
        Dict with healthy status, connectivity, limits
    """
    if cfg.mock_mode:
        return {
            "healthy": True,
            "mock": True,
            "instance_url": cfg.instance_url,
            "api_version": cfg.api_version,
            "read_only": cfg.read_only,
            "connectivity": {
                "ok": True,
                "identity": {
                    "username": "mock-user@example.com",
                    "org_id": "00DMOCK000001",
                }
            },
            "limits": MOCK_ORG_LIMITS,
        }

    return MCPToolError(
        category=ErrorCategory.SERVER_ERROR,
        error_code="NOT_IMPLEMENTED",
        message="Production Salesforce client not yet integrated. Use MOCK_MODE=true.",
    ).to_dict()


async def sf_user_profile_impl(
    cfg: SalesforceConfig,
    ref_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Retrieve user profile with contact info and active cases.

    This tool is used by the backend agent to personalize responses by:
    - Addressing the user by name in greetings
    - Including case context when user asks about their cases
    - Adding user's cases as dynamic intent categories

    Args:
        cfg: Salesforce configuration
        ref_id: Identity reference ID from agent (X-Ref-Id header)

    Returns:
        Dict matching UserProfile format:
        {
            "name": "Jane Doe",
            "cases": [
                {
                    "case_id": "500...",
                    "case_status": "Open",
                    "case_title": "SSO Login Failure",
                    "case_description": "Users unable to SSO..."
                }
            ]
        }
    """
    request_id = uuid.uuid4().hex[:12]

    if not ref_id or len(ref_id.strip()) == 0:
        log.warning(f"User profile request missing ref_id  request_id={request_id}")
        return {}

    # TODO: Replace mock data below with real Salesforce API integration

    contacts = MOCK_RECORDS.get("Contact", [])
    if not contacts:
        log.warning(f"No mock contact data available  request_id={request_id}")
        return {}

    contact = contacts[0]
    contact_id = contact.get("Id")

    # Build full name from contact
    first_name = contact.get("FirstName", "")
    last_name = contact.get("LastName", "")
    full_name = f"{first_name} {last_name}".strip()

    # Get all cases for this contact
    all_cases = MOCK_RECORDS.get("Case", [])
    contact_cases = [
        {
            "case_id": case.get("Id"),
            "case_status": case.get("Status"),
            "case_title": case.get("Subject"),
            "case_description": case.get("Description", ""),
        }
        for case in all_cases
        if case.get("ContactId") == contact_id
    ]

    log.info(f"Mock user profile  request_id={request_id}  ref_id={ref_id}  name={full_name}  cases={len(contact_cases)}  mock_mode={cfg.mock_mode}")

    return {
        "name": full_name,
        "cases": contact_cases,
    }
