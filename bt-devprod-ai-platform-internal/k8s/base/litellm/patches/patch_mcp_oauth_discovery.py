"""Admit ``MCPAuth.oauth2_id_jag`` in MCP OAuth discovery.

Upstream implements ID-JAG egress but excludes it from protected-resource
metadata. Dest does not ship ``patch_okta_id_jag`` (STS / direct ID-JAG
leave-behind), so discovery names the JWT issuers LiteLLM already trusts
instead of a per-server login issuer.
"""

import functools

from _patchlib import arg_at, log

_applied = False


def apply():
    global _applied
    if _applied:
        return

    try:
        from litellm.proxy._experimental.mcp_server import discoverable_endpoints
        from litellm.types.mcp import MCPAuth
    except Exception as exc:
        log(f"Could not import MCP ID-JAG discovery targets: {exc}")
        return

    id_jag = getattr(MCPAuth, "oauth2_id_jag", None)
    if id_jag is None:
        log("MCPAuth has no oauth2_id_jag; skipping ID-JAG discovery patch")
        return

    original_gate = getattr(
        discoverable_endpoints, "_raise_unless_oauth2_discovery_server", None
    )
    original_obo = getattr(
        discoverable_endpoints, "_obo_protected_resource_response", None
    )
    if original_gate is None or original_obo is None:
        log(
            "LiteLLM changed the MCP OAuth discovery internals; "
            "ID-JAG servers stay undiscoverable"
        )
        return
    if getattr(original_gate, "_okta_id_jag_discovery_patch", False):
        _applied = True
        return

    @functools.wraps(original_obo)
    def _obo_protected_resource_response_with_id_jag(*args, **kwargs):
        response = original_obo(*args, **kwargs)
        if response is not None:
            return response
        mcp_server = arg_at(args, kwargs, 0, "mcp_server")
        resource_url = arg_at(args, kwargs, 1, "resource_url")
        if mcp_server is None or getattr(mcp_server, "auth_type", None) != id_jag:
            return None
        if not resource_url:
            log(
                "No resource_url on an ID-JAG discovery call; leaving the document "
                "to upstream (LiteLLM changed the signature)"
            )
            return None
        try:
            issuers = discoverable_endpoints._jwt_auth_issuers()
        except Exception as exc:
            log(f"Could not read JWT auth issuers for ID-JAG: {exc}")
            return None
        if not issuers:
            # Nothing to name as the authorization server. Returning None lets
            # the caller fall through to the gateway-default document, which is
            # still a 200 whose `resource` matches the per-server URL.
            return None
        scopes = getattr(mcp_server, "scopes", None)
        return {
            "authorization_servers": issuers,
            "resource": resource_url,
            "scopes_supported": scopes if scopes else [],
        }

    @functools.wraps(original_gate)
    def _raise_unless_oauth2_discovery_server_with_id_jag(*args, **kwargs):
        mcp_server = arg_at(args, kwargs, 0, "mcp_server")
        mcp_server_name = arg_at(args, kwargs, 1, "mcp_server_name")
        if (
            mcp_server_name is not None
            and mcp_server is not None
            and getattr(mcp_server, "auth_type", None) == id_jag
        ):
            # Only the protected resource lives here. The named authorization
            # server would advertise unsupported authorize/token/register routes.
            # Verify this upstream description on LiteLLM version bumps; drop
            # the gate override when native AS discovery handles ID-JAG.
            if (
                arg_at(args, kwargs, 2, "description")
                != "not an OAuth authorization server"
            ):
                return
        return original_gate(*args, **kwargs)

    _raise_unless_oauth2_discovery_server_with_id_jag._okta_id_jag_discovery_patch = (
        True
    )
    discoverable_endpoints._obo_protected_resource_response = (
        _obo_protected_resource_response_with_id_jag
    )
    discoverable_endpoints._raise_unless_oauth2_discovery_server = (
        _raise_unless_oauth2_discovery_server_with_id_jag
    )
    _applied = True
    log("Installed ID-JAG (Cross App Access) MCP OAuth discovery support")
