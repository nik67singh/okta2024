"""Forward the calling user's identity to upstream MCP servers.

Two headers are added to the outbound MCP client:
  X-Litellm-User-Token: the raw Authorization bearer token (may be an Okta JWT
      or a LiteLLM key — the MCP server validates it if it is an Okta JWT).
      Only sent to allowlisted servers.
  X-Litellm-User-Email: the authenticated user's email from user_api_key_auth,
      the fallback for when the token is not a valid Okta JWT.

This is a local feature, not a workaround for an upstream bug, so there is no
drop condition: LiteLLM has no per-user identity forwarding of its own. The
identity is carried from the inbound request to the outbound client through
contextvars because the two live in different call frames.
"""

import contextvars
import functools
import inspect
from urllib.parse import urlsplit

from _patchlib import log

# MCP servers that receive the raw user JWT for their own validation.
# Add any server here that implements per-user OAuth and needs to verify the
# caller's identity cryptographically. Entries are matched against the url's
# HOSTNAME labels, never the whole url — see _server_host_labels.
JWT_ALLOWLIST = {
    "google-workspace-mcp",
    "simpplr-mcp",
    "slack-mcp",
    "litellm-mcp",
    "memory-mcp",
}

_user_jwt_ctx = contextvars.ContextVar("mcp_user_jwt", default=None)
_user_email_ctx = contextvars.ContextVar("mcp_user_email", default=None)

_applied = False


def _extract_jwt_from_headers(raw_headers):
    if not raw_headers:
        return None
    auth_header = (
        raw_headers.get("authorization") or raw_headers.get("Authorization") or ""
    )
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:]
    return None


def _extract_email_from_auth(user_api_key_auth):
    if not user_api_key_auth:
        return None
    return getattr(user_api_key_auth, "end_user_id", None) or getattr(
        user_api_key_auth, "user_id", None
    )


def _server_host_labels(server):
    """The lowercased hostname labels of ``server``'s url, or () if unparseable.

    Matching on the hostname rather than the raw url is a security property, not
    tidiness. A substring test over the whole url hands the raw user JWT to any
    host that merely mentions an allowlisted name somewhere:
    ``https://evil.tld/slack-mcp`` (path), ``https://evil.tld/?x=slack-mcp``
    (query) and ``http://slack-mcp@evil.tld/`` (userinfo) all satisfy
    ``"slack-mcp" in url``. ``urlsplit().hostname`` discards all three.

    The ``//`` retry is for a url registered without a scheme, where urlsplit
    reads the host as the scheme and yields no hostname at all. Without it such a
    server would silently stop receiving the JWT.
    """
    url = getattr(server, "url", None) or ""
    if not url:
        return ()
    try:
        host = urlsplit(url).hostname or urlsplit(f"//{url}").hostname or ""
    except ValueError:
        # Malformed url (e.g. a bad IPv6 literal). Fail closed: no identity.
        return ()
    return tuple(host.lower().strip(".").split(".")) if host else ()


def _host_matches(server, names):
    """True when one of ``server``'s hostname labels starts with one of ``names``.

    Prefix-on-a-label rather than equality, because each Google Workspace scope is
    its own Service — ``google-workspace-mcp-calendar``,
    ``google-workspace-mcp-gmail`` — all covered by the one
    ``google-workspace-mcp`` entry, and each is the first label of its own host.
    """
    return any(
        label.startswith(name) for label in _server_host_labels(server) for name in names
    )


def _server_wants_jwt(server):
    """Only forward the JWT to allowlisted MCP servers, matched on hostname."""
    return _host_matches(server, JWT_ALLOWLIST)


def apply():
    global _applied
    if _applied:
        return

    try:
        from litellm.proxy._experimental.mcp_server.mcp_server_manager import (
            MCPServerManager,
        )
    except Exception as exc:
        log(f"Could not import MCPServerManager: {exc}")
        return

    # --- call_tool() — capture JWT + email ---
    _orig_call_tool = MCPServerManager.call_tool

    @functools.wraps(_orig_call_tool)
    async def _call_tool_with_identity(self, *args, **kwargs):
        raw_jwt = _extract_jwt_from_headers(kwargs.get("raw_headers"))
        email = _extract_email_from_auth(kwargs.get("user_api_key_auth"))
        jwt_tok = _user_jwt_ctx.set(raw_jwt)
        email_tok = _user_email_ctx.set(email)
        try:
            return await _orig_call_tool(self, *args, **kwargs)
        finally:
            _user_jwt_ctx.reset(jwt_tok)
            _user_email_ctx.reset(email_tok)

    MCPServerManager.call_tool = _call_tool_with_identity

    # --- _get_tools_from_server — capture JWT for tool listing ---
    _orig_get_tools = MCPServerManager._get_tools_from_server

    @functools.wraps(_orig_get_tools)
    async def _get_tools_with_jwt(self, *args, **kwargs):
        raw_jwt = _extract_jwt_from_headers(kwargs.get("raw_headers"))
        tok = _user_jwt_ctx.set(raw_jwt)
        try:
            return await _orig_get_tools(self, *args, **kwargs)
        finally:
            _user_jwt_ctx.reset(tok)

    MCPServerManager._get_tools_from_server = _get_tools_with_jwt

    # --- get_prompts_from_server ---
    _orig_get_prompts = MCPServerManager.get_prompts_from_server

    @functools.wraps(_orig_get_prompts)
    async def _get_prompts_with_jwt(self, *args, **kwargs):
        raw_jwt = _extract_jwt_from_headers(kwargs.get("raw_headers"))
        tok = _user_jwt_ctx.set(raw_jwt)
        try:
            return await _orig_get_prompts(self, *args, **kwargs)
        finally:
            _user_jwt_ctx.reset(tok)

    MCPServerManager.get_prompts_from_server = _get_prompts_with_jwt

    # --- _create_mcp_client() — inject identity headers ---
    _orig_create_client = MCPServerManager._create_mcp_client

    @functools.wraps(_orig_create_client)
    async def _create_client_with_identity(
        self,
        server,
        mcp_auth_header=None,
        extra_headers=None,
        stdio_env=None,
        **kwargs,
    ):
        # Accept (and forward) any additional kwargs upstream LiteLLM adds —
        # e.g. v1.86 introduced subject_token, v1.99 cred_provider. Without
        # **kwargs the wrapper raises TypeError and every managed MCP tool call
        # returns 500.
        user_jwt = _user_jwt_ctx.get()
        user_email = _user_email_ctx.get()
        if user_jwt or user_email:
            extra_headers = dict(extra_headers) if extra_headers else {}
            if user_jwt and _server_wants_jwt(server):
                extra_headers["X-Litellm-User-Token"] = user_jwt
                # Hostname-matched for the same reason as the allowlist above: this
                # arm sets a bearer Authorization header, so a path-or-query match
                # would leak the user's token as a credential, not just a hint.
                if _host_matches(server, ("litellm-mcp",)):
                    extra_headers.setdefault("Authorization", f"Bearer {user_jwt}")
            if user_email:
                extra_headers["X-Litellm-User-Email"] = str(user_email)
        # Awaited conditionally: _create_mcp_client is `async def` as of v1.99.0+
        # but was sync before, and this wrapper must not care which it is.
        result = _orig_create_client(
            self,
            server,
            mcp_auth_header=mcp_auth_header,
            extra_headers=extra_headers,
            stdio_env=stdio_env,
            **kwargs,
        )
        if inspect.isawaitable(result):
            return await result
        return result

    MCPServerManager._create_mcp_client = _create_client_with_identity

    _applied = True
    log(
        "Installed X-Litellm-User-Token (JWT, allowlisted) + "
        "X-Litellm-User-Email injection"
    )
