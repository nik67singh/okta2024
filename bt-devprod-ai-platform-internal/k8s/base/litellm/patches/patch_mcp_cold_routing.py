"""Opt-in authenticated discovery when a worker has no managed-tool mapping."""

import asyncio
import functools
import inspect
import logging
import os

log = logging.getLogger(__name__)
DISCOVERY_SECONDS = 10
_applied = False


def dispatch_owner(original):
    # 1.104.1 moved dispatch and its shared registries into operations.
    if inspect.unwrap(original).__module__ == "litellm.proxy._experimental.mcp_server.operations":
        from litellm.proxy._experimental.mcp_server import operations

        return operations
    from litellm.proxy._experimental.mcp_server import server

    return server


def dispatch_source(original):
    source = inspect.getsource(inspect.unwrap(original))
    if "return await GatewayOperations().execute(operation, context)" in source:
        from litellm.proxy._experimental.mcp_server.operations import _execute_mcp_tool

        source = inspect.getsource(_execute_mcp_tool)
    return source


def apply():
    global _applied
    if _applied or os.getenv("LITELLM_MCP_COLD_ROUTING_ENABLED") != "true":
        return

    from fastapi import HTTPException
    from litellm.proxy._experimental.mcp_server import server as endpoint
    from litellm.proxy._experimental.mcp_server.exceptions import (
        MCPServerListError,
    )
    from litellm.proxy._experimental.mcp_server.utils import (
        iter_known_server_prefixes,
        match_known_server_prefix,
        normalize_server_name,
        strip_known_server_prefix,
    )

    original = endpoint.execute_mcp_tool
    owner = dispatch_owner(original)
    signature = inspect.signature(original)
    required = {
        "name",
        "arguments",
        "allowed_mcp_servers",
        "start_time",
        "raw_headers",
        "user_api_key_auth",
        "oauth2_headers",
        "kwargs",
    }
    if not required <= signature.parameters.keys() or (
        "_handle_local_mcp_tool(original_tool_name, arguments)"
        not in dispatch_source(original)
    ):
        raise RuntimeError("MCP execution source changed; review cold routing patch")

    @functools.wraps(original)
    async def execute(*args, **kwargs):
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        values = bound.arguments
        manager = owner.global_mcp_server_manager
        allowed = values["allowed_mcp_servers"]
        name = endpoint._resolve_display_name_to_original(values["name"], allowed)
        if (
            not allowed
            or owner.global_mcp_tool_registry.get_tool(name) is not None
            or manager._get_mcp_server_from_tool_name(name) is not None
        ):
            return await original(*args, **kwargs)

        # Resolve prefixes from the registry first; filtering first could turn a
        # forbidden longer prefix into a permitted shorter prefix.
        owners = {}
        for candidate in manager.get_registry().values():
            for prefix in iter_known_server_prefixes(candidate):
                owners.setdefault(normalize_server_name(prefix), []).append(candidate)
        matched = match_known_server_prefix(name, owners.keys())
        requested_id = values["kwargs"].get("requested_server_id")
        target = None
        if matched is not None:
            candidates = {s.server_id: s for s in owners[matched[0]]}
            if len(candidates) != 1:
                raise HTTPException(503, "MCP server prefix is ambiguous")
            target = next(iter(candidates.values()))
        elif requested_id:
            target = next((s for s in allowed if s.server_id == requested_id), None)
        elif len(allowed) == 1:
            target = allowed[0]
        if target is None or target.spec_path:
            return await original(*args, **kwargs)
        if target.server_id not in {s.server_id for s in allowed} or (
            requested_id and requested_id != target.server_id
        ):
            raise HTTPException(
                403, "User not allowed to call this tool on this server"
            )

        auth_header, extra_headers = endpoint._prepare_mcp_server_headers(
            server=target,
            mcp_server_auth_headers=values["mcp_server_auth_headers"],
            mcp_auth_header=values["mcp_auth_header"],
            oauth2_headers=values["oauth2_headers"],
            raw_headers=values["raw_headers"],
            user_api_key_auth=values["user_api_key_auth"],
            scope_servers=[target],
        )
        deadline = asyncio.timeout(DISCOVERY_SECONDS)
        caller = asyncio.current_task()
        cancellations = caller.cancelling()
        try:
            async with deadline:
                tools = await manager._get_tools_from_server(
                    server=target,
                    mcp_auth_header=auth_header,
                    extra_headers=extra_headers,
                    raw_headers=values["raw_headers"],
                    user_api_key_auth=values["user_api_key_auth"],
                    oauth2_headers=values["oauth2_headers"],
                )
        except TimeoutError as error:
            raise HTTPException(
                503, "MCP tool discovery timed out", headers={"Retry-After": "1"}
            ) from error
        except MCPServerListError as error:
            # Native listing wraps cancellation. Restore caller cancellation,
            # but translate our own elapsed deadline into the retryable error.
            if isinstance(error.__cause__, asyncio.CancelledError) and (
                caller.cancelling() > cancellations or not deadline.expired()
            ):
                raise error.__cause__
            if not deadline.expired():
                raise
            raise HTTPException(
                503, "MCP tool discovery timed out", headers={"Retry-After": "1"}
            ) from error
        if not tools:
            raise HTTPException(
                503,
                "MCP tool discovery returned no tools",
                headers={"Retry-After": "1"},
            )
        bare = strip_known_server_prefix(name, target)
        if not any(
            strip_known_server_prefix(tool.name, target) == bare for tool in tools
        ):
            raise HTTPException(404, "Tool not found on the selected MCP server")
        # Native dispatch still enforces tool, key/team, parameter and provider
        # permissions. Only discovery is retried; tools are dispatched once.
        return await original(*args, **kwargs)

    endpoint.execute_mcp_tool = execute
    _applied = True
    log.warning("Installed authenticated MCP discovery for cold worker routing")
