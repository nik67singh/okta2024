"""MCP tool registration and discovery routes.

`lookup_tool_by_identifier` lives here (rather than with its only caller, Agents) because it
resolves a `Tool` row by id-or-name — conceptually a Tools-domain lookup, imported by
`agents.py` for its create/update flows.
"""
import json
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import boto3
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from config import AWS_REGION
from database import Tool, get_db
from enums import ToolStatus
from optional_columns import columns_available, loaded_value
from middleware.rbac import Principal, require_authenticated, require_super_admin
from observability import get_logger
from util.audit import audit
from schemas import (
    CreateToolRequest,
    DiscoverToolsRequest,
    DiscoverToolsResponse,
    DiscoveredTool,
    ToolListResponse,
    ToolResponse,
    UpdateToolRequest,
)

logger = get_logger(__name__)

router = APIRouter()


def _audit(action: str, *, actor: str, **fields: Any) -> None:
    """Thin wrapper around the shared `audit()` helper, tagged for tools.

    Mirrors the `skills_audit` / `eval_audit` / `rag_audit` convention so the tools domain
    stays independently searchable.
    """
    audit(action, actor, tools_audit=True, **fields)

# Tools have no owner concept — Super-Admin-only is the whole permission matrix for
# mutating them, per the note on require_super_admin. One shared instance rather than
# calling require_super_admin() at each of the three routes below, purely to avoid
# constructing an identical closure three times.
_super_admin_only = require_super_admin()

# Reads and the discovery/healthcheck probes carry no ownership concept either, but still
# need a real identity behind them — see require_authenticated's "Identity-only reads" case.
_authenticated_only = require_authenticated()


def _safe_log(value: Any) -> str:
    """Strip CR/LF from values before logging to prevent log-injection."""
    return str(value).replace("\r", "").replace("\n", "")


async def lookup_tool_by_identifier(db: AsyncSession, tool_identifier: str) -> Tool:
    """
    Look up a tool by either UUID (tool_id) or string (mcp_server_name).
    Raises HTTPException if tool not found.
    """
    try:
        # Try to parse as UUID first
        tool_uuid = uuid.UUID(tool_identifier)
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        tool_result = await db.execute(
            select(Tool).where(Tool.tool_id == tool_uuid)
        )
    except ValueError:
        # If not a valid UUID, treat as MCP server name
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        tool_result = await db.execute(
            select(Tool).where(Tool.tool_server_name == tool_identifier)
        )

    tool = tool_result.scalar_one_or_none()
    if not tool:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Tool not found: {tool_identifier}"
        )

    return tool


@router.get(
    "/api/tools",
    response_model=List[ToolListResponse],
    tags=["tools"],
    dependencies=[Depends(_authenticated_only)],
)
async def get_all_tools(db: AsyncSession = Depends(get_db)):
    """Get all available tools for agent creation"""
    try:
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(
            select(Tool).where(
                Tool.deleted_at.is_(None)
            )
        )
        tools = result.scalars().all()

        return [
            ToolListResponse(
                id=str(tool.tool_id),
                name=tool.tool_server_name or f"Tool-{str(tool.tool_id)[:8]}",
                mcpServerName=tool.tool_server_name,
                toolNames=[tool.tool_name] if tool.tool_name else [],
                description=loaded_value(tool, "tool_description"),
                inputSchema=loaded_value(tool, "input_schema"),
                mcpUrl=tool.tool_server_url,
                status=tool.status or ToolStatus.Active,
                authMethod=tool.auth_method or "none",
                toolCount=1 if tool.tool_name else 0,
                lastModifiedDate=tool.last_modified_date.isoformat() if tool.last_modified_date else None,
                lastModifiedUser=tool.last_modified_user,
            )
            for tool in tools
        ]

    except Exception as e:
        logger.exception("tools_list_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch tools: {str(e)}"
        )


@router.post(
    "/api/tools/discover",
    response_model=DiscoverToolsResponse,
    tags=["tools"],
    dependencies=[Depends(_authenticated_only)],
)
async def discover_mcp_tools(
    request_body: DiscoverToolsRequest,
    request: Request,
    authorization: Optional[str] = Header(None),
):
    """
    Discover tools from an MCP server by calling its tools/list endpoint.
    Supports multiple auth methods: none, m2m_auth0, okta_bearer, api_key.
    """
    import httpx

    from ssrf_guard import UnsafeUrlError, assert_safe_url

    mcp_url = request_body.mcpUrl.strip().rstrip("/")

    # SSRF protection: resolve the hostname and reject private/loopback/link-local/
    # metadata-service destinations regardless of scheme. A scheme-only check (e.g.
    # "non-localhost must be HTTPS") is bypassable by any attacker-controlled DNS
    # name that resolves into RFC1918 space, or by simply using https:// against
    # the cloud metadata IP — the destination itself must be validated.
    try:
        parsed = assert_safe_url(mcp_url)
    except UnsafeUrlError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    hostname = parsed.hostname or ""

    # Build auth headers based on method
    headers: Dict[str, str] = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }

    try:
        if request_body.authMethod == "m2m_auth0":
            # Fetch M2M token via client_credentials grant
            if not all([request_body.auth0ClientId, request_body.auth0ClientSecret,
                        request_body.auth0TokenUrl]):
                raise HTTPException(status_code=400, detail="M2M auth requires clientId, clientSecret, and tokenUrl")
            # SSRF protection: token URL must be HTTPS and must not resolve to a
            # private/internal address (blocks redirecting credentials to internal services).
            # Apply the HTTPS check to the SAME parsed/normalized URL assert_safe_url
            # validated (it strips whitespace internally) rather than re-parsing the
            # raw request field — re-parsing the unstripped value could disagree with
            # what was actually validated.
            try:
                token_parsed = assert_safe_url(
                    request_body.auth0TokenUrl, allow_allowlisted_internal=False
                )
            except UnsafeUrlError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            if token_parsed.scheme != "https":
                raise HTTPException(status_code=400, detail="tokenUrl must use HTTPS")
            validated_token_url = request_body.auth0TokenUrl.strip()
            async with httpx.AsyncClient(timeout=10) as token_client:
                token_resp = await token_client.post(
                    validated_token_url,
                    json={
                        "grant_type": "client_credentials",
                        "client_id": request_body.auth0ClientId,
                        "client_secret": request_body.auth0ClientSecret,
                        "audience": request_body.auth0Audience or mcp_url,
                    },
                )
                if token_resp.status_code != 200:
                    raise HTTPException(status_code=502, detail=f"Failed to obtain M2M token: {token_resp.text[:200]}")
                access_token = token_resp.json().get("access_token")
                if not access_token:
                    raise HTTPException(status_code=502, detail="M2M token response missing access_token")
            headers["Authorization"] = f"Bearer {access_token}"

        elif request_body.authMethod == "okta_bearer":
            # Forward the caller's Okta JWT
            if not authorization:
                raise HTTPException(status_code=401, detail="Okta Bearer auth requires a valid Authorization header")
            headers["Authorization"] = authorization if authorization.startswith("Bearer ") else f"Bearer {authorization}"

        elif request_body.authMethod == "api_key":
            if not request_body.apiKey:
                raise HTTPException(status_code=400, detail="API Key auth requires an apiKey value")
            headers["x-api-key"] = request_body.apiKey

        elif request_body.authMethod == "okta_agent_delegated":
            # Studio cannot get a category token, so discovery must not run unauthenticated.
            raise HTTPException(
                status_code=400,
                detail=(
                    "Tool discovery is not available for the okta_agent_delegated "
                    "auth method. Register the tool without discovery."
                ),
            )

        elif request_body.authMethod != "none":
            # Fail closed: an unsupported method (e.g. okta_workload) must not silently
            # downgrade to an unauthenticated tools/list call.
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported authMethod for tool discovery: {_safe_log(request_body.authMethod)}",
            )

        # Re-validate immediately before connecting: closes the DNS-rebind/TOCTOU
        # window between the check above and this request (headers may now carry
        # a live bearer token, so a rebind here would be a credential leak too).
        try:
            assert_safe_url(mcp_url)
        except UnsafeUrlError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        # Call the MCP server's tools/list endpoint (JSON-RPC 2.0)
        jsonrpc_payload = {
            "jsonrpc": "2.0",
            "method": "tools/list",
            "id": 1,
        }

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(mcp_url, json=jsonrpc_payload, headers=headers)

        if resp.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail=f"MCP server returned {resp.status_code}: {resp.text[:300]}"
            )

        # MCP servers may respond as plain JSON or as SSE (text/event-stream).
        # SSE format: one or more "data: {...}" lines; extract the first JSON payload.
        raw = resp.text.strip()
        body: Dict[str, Any] = {}
        try:
            body = resp.json()
        except Exception:
            for line in raw.splitlines():
                if line.startswith("data:"):
                    try:
                        body = json.loads(line[5:].strip())
                        break
                    except Exception:
                        continue

        # Parse JSON-RPC response
        if "error" in body:
            raise HTTPException(status_code=502, detail=f"MCP error: {body['error']}")

        mcp_tools = body.get("result", {}).get("tools", [])
        # Some servers may return tools at top level
        if not mcp_tools and isinstance(body.get("tools"), list):
            mcp_tools = body["tools"]

        # Derive a friendly server name from hostname
        server_name = hostname.split(".")[0] if hostname else "mcp-server"

        discovered = [
            DiscoveredTool(
                name=t.get("name", "unknown"),
                description=t.get("description"),
                requiredScope=(t.get("annotations") or {}).get("x-required-scope"),
                inputSchema=t.get("inputSchema"),
            )
            for t in mcp_tools
        ]

        logger.info("tools_discovered", count=len(discovered), mcp_url=_safe_log(mcp_url))
        return DiscoverToolsResponse(tools=discovered, serverName=server_name)

    except HTTPException:
        raise
    except httpx.ConnectError:
        raise HTTPException(status_code=502, detail=f"Could not connect to MCP server at {mcp_url}")
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="MCP server did not respond within 15 seconds")
    except Exception as e:
        logger.exception("tools_discovery_failed", error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Tool discovery failed: {str(e)}")


@router.post(
    "/api/tools",
    response_model=ToolResponse,
    status_code=201,
    tags=["tools"],
)
async def create_tool(
    request_body: CreateToolRequest,
    principal: Principal = Depends(_super_admin_only),
    db: AsyncSession = Depends(get_db),
):
    """Register a new tool (MCP server) in the database."""
    from ssrf_guard import assert_safe_url_or_400

    current_user = principal.email
    now = datetime.now()

    # SSRF protection: the agent later attaches a live M2M/Okta bearer token to
    # every request it makes to tool_server_url, so an unvalidated destination
    # persisted here is a credential-exfiltration vector, not just a discovery-time
    # concern. Validate before the value is ever written to the DB.
    assert_safe_url_or_400(request_body.mcpUrl)

    try:
        # Store sensitive credentials in AWS Secrets Manager if applicable
        secret_name = None
        if request_body.authMethod in ("m2m_auth0", "api_key"):
            secret_payload: Dict[str, Any] = {"auth_method": request_body.authMethod}
            if request_body.authMethod == "m2m_auth0":
                secret_payload.update({
                    "client_id":     request_body.auth0ClientId,
                    "client_secret": request_body.auth0ClientSecret,
                    "audience":      request_body.auth0Audience,
                    "token_url":     request_body.auth0TokenUrl,
                })
            elif request_body.authMethod == "api_key":
                secret_payload["api_key"] = request_body.apiKey

            # Attempt to store in Secrets Manager
            try:
                secret_name = f"oap/tool/{request_body.mcpServerName}/{uuid.uuid4().hex[:8]}"
                session = boto3.session.Session(profile_name=os.getenv("AWS_PROFILE"))
                sm_client = session.client("secretsmanager", region_name=AWS_REGION)
                sm_client.create_secret(
                    Name=secret_name,
                    SecretString=json.dumps(secret_payload),
                    Description=f"MCP tool auth for {request_body.mcpServerName}",
                )
                logger.info("tool_secret_stored", secret_name=_safe_log(secret_name))
            except Exception as sm_err:
                logger.warning("tool_secret_store_failed", error=_safe_log(sm_err))
                secret_name = None

        details_by_name = {
            detail.get("name"): detail for detail in request_body.toolDetails if detail.get("name")
        }
        selected_tool_names = list(dict.fromkeys(request_body.toolNames)) or [None]
        has_schema_columns = await columns_available(
            db, Tool, Tool.tool_description, Tool.input_schema
        )
        rows = []
        for selected_tool_name in selected_tool_names:
            selected_tool_detail = details_by_name.get(selected_tool_name, {})
            row = {
                "tool_id": uuid.uuid4(),
                "tool_server_name": request_body.mcpServerName,
                "tool_name": selected_tool_name,
                "tool_server_url": request_body.mcpUrl,
                "aws_secret_name": secret_name,
                "status": ToolStatus.Active.value,
                "auth_method": request_body.authMethod,
                "deleted_at": None,
                "last_modified_date": now,
                "last_modified_user": current_user,
            }
            # A Core INSERT names only the keys given, so on a database that has not run
            # 202610120001 the statement never mentions the missing columns. (An ORM add()
            # would, filling them with NULL.)
            if has_schema_columns:
                row["tool_description"] = selected_tool_detail.get("description")
                row["input_schema"] = selected_tool_detail.get("inputSchema")
            rows.append(row)

        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        await db.execute(insert(Tool), rows)
        await db.commit()

        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        loaded = await db.execute(select(Tool).where(Tool.tool_id.in_([r["tool_id"] for r in rows])))
        tools_by_id = {tool.tool_id: tool for tool in loaded.scalars().all()}
        new_tools = [tools_by_id[r["tool_id"]] for r in rows]

        primary_tool = new_tools[0]

        _audit(
            "tool.create",
            actor=current_user,
            target_type="tool",
            target_id=str(primary_tool.tool_id),
            tool_count=len(new_tools),
            tool_name=_safe_log(primary_tool.tool_server_name),
            auth_method=request_body.authMethod,
        )
        return ToolResponse(
            id=str(primary_tool.tool_id),
            name=primary_tool.tool_server_name or f"Tool-{str(primary_tool.tool_id)[:8]}",
            mcpServerName=primary_tool.tool_server_name,
            toolNames=request_body.toolNames,
            description=loaded_value(primary_tool, "tool_description"),
            inputSchema=loaded_value(primary_tool, "input_schema"),
            mcpUrl=primary_tool.tool_server_url,
            awsSecretName=primary_tool.aws_secret_name,
            status=primary_tool.status or ToolStatus.Active,
            authMethod=primary_tool.auth_method or "none",
            toolCount=len(request_body.toolNames),
            lastModifiedDate=primary_tool.last_modified_date.isoformat()
            if primary_tool.last_modified_date
            else None,
            lastModifiedUser=primary_tool.last_modified_user,
        )

    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.exception("tool_create_failed", actor=current_user, error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Failed to create tool: {str(e)}")


@router.put(
    "/api/tools/{tool_id}",
    response_model=ToolResponse,
    tags=["tools"],
)
async def update_tool(
    tool_id: str,
    request_body: UpdateToolRequest,
    principal: Principal = Depends(_super_admin_only),
    db: AsyncSession = Depends(get_db),
):
    """Update an existing tool."""
    from ssrf_guard import assert_safe_url_or_400

    current_user = principal.email
    now = datetime.now()

    # SSRF protection: see create_tool — validate before persisting to tool_server_url.
    assert_safe_url_or_400(request_body.mcpUrl)

    if request_body.toolNames is not None and len(request_body.toolNames) > 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A tool row can only be updated with one tool name",
        )

    try:
        tool_uuid = uuid.UUID(tool_id)
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(
            select(Tool).where(Tool.tool_id == tool_uuid).where(
                Tool.deleted_at.is_(None)
            )
        )
        tool = result.scalar_one_or_none()
        if not tool:
            raise HTTPException(status_code=404, detail="Tool not found")

        update_values: Dict[str, Any] = {
            "last_modified_date": now,
            "last_modified_user": current_user,
        }
        if request_body.mcpServerName is not None:
            update_values["tool_server_name"] = request_body.mcpServerName
        if request_body.mcpUrl is not None:
            update_values["tool_server_url"] = request_body.mcpUrl
        if request_body.toolNames is not None:
            update_values["tool_name"] = request_body.toolNames[0] if request_body.toolNames else None
        if request_body.toolDetails is not None:
            selected_tool_name = tool.tool_name
            if request_body.toolNames is not None:
                selected_tool_name = request_body.toolNames[0] if request_body.toolNames else None
            selected_tool_detail = next(
                (
                    detail
                    for detail in request_body.toolDetails
                    if detail.get("name") == selected_tool_name
                ),
                {},
            )
            if await columns_available(db, Tool, Tool.tool_description, Tool.input_schema):
                update_values["tool_description"] = selected_tool_detail.get("description")
                update_values["input_schema"] = selected_tool_detail.get("inputSchema")
        if request_body.status is not None:
            update_values["status"] = request_body.status.value
        if request_body.authMethod is not None:
            update_values["auth_method"] = request_body.authMethod

        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        await db.execute(
            update(Tool).where(Tool.tool_id == tool_uuid).values(**update_values)
        )
        await db.commit()

        # Refresh and return
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result2 = await db.execute(select(Tool).where(Tool.tool_id == tool_uuid))
        updated_tool = result2.scalar_one()

        _audit(
            "tool.update",
            actor=current_user,
            target_type="tool",
            target_id=tool_id,
            # Names of the fields changed, never their values: the URL and secret name are
            # not for a log line.
            changed_fields=sorted(k for k in update_values if not k.startswith("last_modified")),
        )
        return ToolResponse(
            id=str(updated_tool.tool_id),
            name=updated_tool.tool_server_name or f"Tool-{str(updated_tool.tool_id)[:8]}",
            mcpServerName=updated_tool.tool_server_name,
            toolNames=[updated_tool.tool_name] if updated_tool.tool_name else [],
            description=loaded_value(updated_tool, "tool_description"),
            inputSchema=loaded_value(updated_tool, "input_schema"),
            mcpUrl=updated_tool.tool_server_url,
            awsSecretName=updated_tool.aws_secret_name,
            status=updated_tool.status or ToolStatus.Active,
            authMethod=updated_tool.auth_method or "none",
            toolCount=1 if updated_tool.tool_name else 0,
            lastModifiedDate=updated_tool.last_modified_date.isoformat() if updated_tool.last_modified_date else None,
            lastModifiedUser=updated_tool.last_modified_user,
        )

    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.exception("tool_update_failed", tool_id=tool_id, actor=current_user, error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Failed to update tool: {str(e)}")


@router.delete(
    "/api/tools/{tool_id}",
    tags=["tools"],
)
async def delete_tool(
    tool_id: str,
    principal: Principal = Depends(_super_admin_only),
    db: AsyncSession = Depends(get_db),
):
    """Soft-delete a tool."""
    current_user = principal.email
    now = datetime.now()

    try:
        tool_uuid = uuid.UUID(tool_id)
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(
            select(Tool).where(Tool.tool_id == tool_uuid).where(
                Tool.deleted_at.is_(None)
            )
        )
        tool = result.scalar_one_or_none()
        if not tool:
            raise HTTPException(status_code=404, detail="Tool not found")

        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        await db.execute(
            update(Tool)
            .where(Tool.tool_id == tool_uuid)
            .values(deleted_at=now, last_modified_user=current_user, last_modified_date=now)
        )
        await db.commit()
        _audit("tool.delete", actor=current_user, target_type="tool", target_id=_safe_log(tool_id))
        return {"success": True, "id": tool_id}

    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.exception("tool_delete_failed", tool_id=tool_id, actor=current_user, error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Failed to delete tool: {str(e)}")


@router.get(
    "/api/tools/healthcheck",
    tags=["tools"],
    dependencies=[Depends(_authenticated_only)],
)
async def tool_healthcheck(
    mcp_url: str = Query(..., description="MCP server URL to derive health endpoint from"),
    authorization: Optional[str] = Header(None),
):
    """
    Proxy a health-check call to an MCP server.
    Derives the health URL from mcpUrl by replacing the trailing /mcp segment with /health.
    SSRF-mitigated: only the known internal ALB host:port and localhost:8000 are permitted.
    """
    import httpx
    from urllib.parse import urlparse, urlunparse

    from ssrf_guard import ALLOWLISTED_HOST_PORTS, host_port

    # This endpoint is intentionally locked to a fixed, small set of known internal
    # targets — NOT a general-purpose SSRF-safe fetcher like /api/tools/discover.
    # Allowlist is by host AND PORT together: a hostname-only allowlist would permit
    # e.g. 127.0.0.1 on any port, including an Envoy/Istio sidecar's unauthenticated
    # admin API on 127.0.0.1:15000. Reuses ssrf_guard's ALLOWLISTED_HOST_PORTS as the
    # single source of truth, rather than a second copy that can drift out of sync.
    parsed_input = urlparse(mcp_url.rstrip("/"))
    if parsed_input.scheme not in ("http", "https"):
        raise HTTPException(status_code=400, detail="URL must use http or https scheme")
    if host_port(parsed_input) not in ALLOWLISTED_HOST_PORTS:
        raise HTTPException(
            status_code=400,
            detail=f"Health check not allowed for {host_port(parsed_input)}",
        )

    # Derive the health URL by editing the PARSED path, not by concatenating raw
    # URL text — string concatenation lets a trailing "#fragment" on mcp_url cause
    # the intended "/health" suffix to land after the fragment marker, which HTTP
    # clients then strip before sending, so the attacker's original path (not
    # /health) is what actually gets requested.
    path = parsed_input.path
    if path.endswith("/mcp"):
        health_path = path[: -len("/mcp")] + "/health"
    else:
        health_path = path.rstrip("/") + "/health"
    parsed = parsed_input._replace(path=health_path, query="", fragment="")
    health_url = urlunparse(parsed)

    # Re-validate the fully-derived URL against the same allowlist: defends against
    # any edge case in path derivation changing the effective host/port.
    parsed_final = urlparse(health_url)
    if host_port(parsed_final) not in ALLOWLISTED_HOST_PORTS:
        raise HTTPException(
            status_code=400,
            detail=f"Health check not allowed for {host_port(parsed_final)}",
        )

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(health_url)
            try:
                data = response.json()
            except Exception:
                data = {"raw": response.text}
            return {
                "status_code": response.status_code,
                "health_url": health_url,
                "data": data,
                "healthy": response.status_code == 200,
            }
    except httpx.ConnectError:
        return {
            "status_code": 503,
            "health_url": health_url,
            "data": {"error": "Connection failed — service may be unreachable from this environment"},
            "healthy": False,
        }
    except httpx.TimeoutException:
        return {
            "status_code": 504,
            "health_url": health_url,
            "data": {"error": "Health check timed out after 10 seconds"},
            "healthy": False,
        }
    except Exception as e:
        logger.exception("tool_healthcheck_failed", health_url=health_url, error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Health check failed: {str(e)}")
