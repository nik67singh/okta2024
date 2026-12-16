"""Throttle delegated token exchange without changing native auth or ASGI handlers."""

from contextvars import ContextVar
import functools
import inspect
import os
from collections import Counter
from uuid import uuid4

from _patchlib import arg_at, log

_applied = False
# Store sanitized fields only: no request bodies, headers, or response streams.
_request_fields = ContextVar("mcp_oauth_diagnostic_fields", default=None)
_correlation = ContextVar("mcp_oauth_correlation", default=None)
COUNTERS = Counter()


def recovery_event(classification):
    import oauth_rate_limit as limiter

    COUNTERS[classification] += 1
    limiter._LOGGER.info(
        "MCP_OAUTH_RECOVERY classification=%s correlation=%s count=%d",
        classification,
        _correlation.get() or "none",
        COUNTERS[classification],
    )


class ChallengeContextMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        from starlette.requests import Request
        from oauth_rate_limit import diagnostic_fields

        token = _request_fields.set(diagnostic_fields(Request(scope)))
        correlation = _correlation.set(uuid4().hex)
        try:
            await self.app(scope, receive, send)
        finally:
            _request_fields.reset(token)
            _correlation.reset(correlation)


def apply():
    global _applied
    if _applied:
        return

    from fastapi import HTTPException, Request
    from litellm.proxy import proxy_server
    from litellm.proxy._experimental.mcp_server import (
        discoverable_endpoints as endpoints,
    )
    from litellm.proxy._experimental.mcp_server import server
    from litellm.proxy._experimental.mcp_server.auth import (
        user_api_key_auth_mcp as auth,
    )
    from litellm.proxy._experimental.mcp_server.exceptions import MCPUpstreamAuthError
    from litellm.proxy.auth.handle_jwt import JWTHandler
    from litellm.proxy._types import ProxyException
    import jwt
    import oauth_rate_limit as limiter

    # Validate before changing any targets. An incompatible image must not report
    # that the containment is installed when its request path bypasses it.
    original = endpoints.exchange_token_with_server
    signature = inspect.signature(original)
    for name in ("request", "mcp_server", "grant_type", "client_id"):
        if name not in signature.parameters:
            raise RuntimeError("MCP OAuth exchange signature changed")
    gateway = auth._gateway_dcr_challenge
    challenge = server.get_passthrough_www_authenticate
    classify = endpoints.classify_upstream_token_rejection
    upstream = MCPUpstreamAuthError.to_http_exception
    stream = proxy_server._stream_mcp_asgi_response
    jwt_auth = JWTHandler.auth_jwt
    if tuple(inspect.signature(jwt_auth).parameters) != ("self", "token"):
        raise RuntimeError("Gateway JWT authentication signature changed")
    if tuple(inspect.signature(stream).parameters) != ("handle_fn", "scope", "receive"):
        raise RuntimeError("MCP streaming bridge signature changed")
    for target in (gateway, challenge, classify, upstream):
        if not callable(target):
            raise RuntimeError("MCP OAuth challenge target changed")
    if os.getenv("LITELLM_MCP_OAUTH_TOKEN_LIMIT_ENABLED", "false").lower() == "true":
        limiter.OAuthTokenLimits(
            int(os.getenv("LITELLM_MCP_OAUTH_TOKEN_LIMIT_RPM", "120")),
            int(os.getenv("LITELLM_MCP_OAUTH_TOKEN_LIMIT_BURST", "30")),
        )

    @functools.wraps(original)
    async def exchange(*args, **kwargs):
        values = signature.bind(*args, **kwargs).arguments
        request, mcp_server = values["request"], values["mcp_server"]
        endpoints._raise_if_not_oauth2(mcp_server)
        if values["grant_type"] not in ("authorization_code", "refresh_token"):
            raise HTTPException(400, "Unsupported grant_type")
        await limiter.enforce_token_limit(request, mcp_server, values["client_id"])
        token = _request_fields.set(limiter.diagnostic_fields(request))
        correlation = _correlation.set(_correlation.get() or uuid4().hex)
        try:
            return await original(*args, **kwargs)
        finally:
            _request_fields.reset(token)
            _correlation.reset(correlation)

    @functools.wraps(gateway)
    def gateway_challenge(*args, **kwargs):
        result = gateway(*args, **kwargs)
        limiter.challenge_diagnostic(arg_at(args, kwargs, 0, "request"), "gateway")
        return result

    @functools.wraps(challenge)
    def missing_challenge(*args, **kwargs):
        result = challenge(*args, **kwargs)
        origin = (
            "upstream"
            if arg_at(args, kwargs, 2, "invalid_token", False)
            else "missing_credential"
        )
        limiter.challenge_diagnostic(Request(arg_at(args, kwargs, 0, "scope")), origin)
        return result

    @functools.wraps(classify)
    def token_rejection(*args, **kwargs):
        response = arg_at(args, kwargs, 0, "response")
        fields = _request_fields.get()
        if response.status_code == 401 and fields is not None:
            limiter.emit_challenge(fields, "upstream")
        result = classify(*args, **kwargs)
        if response.status_code in (400, 401):
            recovery_event("provider_rejection")
        return result

    @functools.wraps(jwt_auth)
    async def gateway_jwt(self, token):
        try:
            return await jwt_auth(self, token)
        except ProxyException as error:
            # Count only expiry established by the native signature validator.
            if (
                isinstance(error.__context__, jwt.ExpiredSignatureError)
                and _request_fields.get() is not None
            ):
                recovery_event("gateway_expiry")
            raise

    @functools.wraps(upstream)
    def upstream_challenge(self, *args, **kwargs):
        result = upstream(self, *args, **kwargs)
        fields = _request_fields.get()
        if result.status_code == 401 and fields is not None:
            limiter.emit_challenge(fields, "upstream")
        return result

    @functools.wraps(stream)
    async def stream_with_diagnostics(handle_fn, scope, receive):
        # Named, bare, proxy and toolset routes bypass server.app. Attach context
        # inside the ASGI producer, whose lifetime can outlast this bridge call.
        return await stream(ChallengeContextMiddleware(handle_fn), scope, receive)

    # This middleware forwards receive/send directly; it never consumes or
    # buffers SSE/streamable bodies. Native mounted handler identities stay intact.
    server.app.add_middleware(ChallengeContextMiddleware)
    proxy_server._stream_mcp_asgi_response = stream_with_diagnostics
    endpoints.exchange_token_with_server = exchange
    auth._gateway_dcr_challenge = gateway_challenge
    server.get_passthrough_www_authenticate = missing_challenge
    endpoints.classify_upstream_token_rejection = token_rejection
    MCPUpstreamAuthError.to_http_exception = upstream_challenge
    JWTHandler.auth_jwt = gateway_jwt
    _applied = True
    log("Installed delegated OAuth token limits and sampled challenge diagnostics")
