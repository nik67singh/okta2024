"""Build the MCP server: OAuth resource server, Dex tools, Streamable HTTP.

The SDK enforces auth before any tool runs: a request without a valid token
gets ``401`` with ``WWW-Authenticate: Bearer resource_metadata=...``, and the
host discovers the authorization server from the protected resource metadata.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from mcp.server.auth.routes import create_protected_resource_routes
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

# The SDK evaluates tool signatures at registration, so CallToolResult must be importable at runtime.
from mcp.types import CallToolResult, ToolAnnotations
from pydantic import AnyHttpUrl

from app.mcp import tools
from app.mcp.auth import OktaJwtVerifier, trusted_issuers

if TYPE_CHECKING:
    from starlette.applications import Starlette
    from starlette.routing import Route

    from app.core.config import Settings
    from app.mcp.services import ServicesHolder

SERVER_NAME = "okta-one-dex"
SERVER_VERSION = "0.1.0"
MCP_PATH = "/mcp"

INSTRUCTIONS = (
    "Dex is Okta's internal AI assistant. Use ask_dex for questions about Okta IT, HR, "
    "finance, legal or company knowledge, and for actions such as raising a ticket. "
    "Send the user's words unchanged; Dex does its own routing. Show Dex's answer to "
    "the user as it is. When a result has status needs_input, use dex_respond. Only "
    "the user can submit an action, in the Dex web app; never say it was submitted."
)


def _transport_security(settings: Settings) -> TransportSecuritySettings:
    """Keep the SDK's DNS-rebinding check, and allow the configured public host.

    Hosts are ``Host`` header values. Origins include the scheme.
    """
    hosts = ["localhost", "127.0.0.1", "localhost:*", "127.0.0.1:*"]
    origins = ["http://localhost", "http://127.0.0.1", "http://localhost:*", "http://127.0.0.1:*"]
    public = urlparse(settings.mcp_public_base_url)
    if public.netloc and public.netloc not in hosts:
        hosts.extend([public.netloc, public.netloc.split(":")[0]])
    if public.scheme and public.netloc:
        origins.append(f"{public.scheme}://{public.netloc}")
    return TransportSecuritySettings(allowed_hosts=hosts, allowed_origins=origins)


def _resource_url(settings: Settings) -> AnyHttpUrl:
    return AnyHttpUrl(f"{settings.mcp_public_base_url.rstrip('/')}{MCP_PATH}")


def _protected_resource_routes(settings: Settings) -> list[Route]:
    """RFC 9728 metadata that lists every accepted authorization server.

    The SDK route advertises only ``AuthSettings.issuer_url``. XAA comes first,
    so a gateway that picks the first server uses the XAA one, and direct OAuth
    hosts can still find their own.
    """
    return create_protected_resource_routes(
        resource_url=_resource_url(settings),
        authorization_servers=[AnyHttpUrl(entry.issuer) for entry in trusted_issuers(settings)],
        scopes_supported=[settings.mcp_oauth_scope],
    )


def build_mcp_server(services: ServicesHolder) -> MCPServer:
    settings = services.settings
    issuers = trusted_issuers(settings)
    server = MCPServer(
        name=SERVER_NAME,
        version=SERVER_VERSION,
        instructions=INSTRUCTIONS,
        token_verifier=OktaJwtVerifier(issuers=issuers, required_scope=settings.mcp_oauth_scope),
        auth=AuthSettings(
            issuer_url=AnyHttpUrl(issuers[0].issuer),
            resource_server_url=_resource_url(settings),
            required_scopes=[settings.mcp_oauth_scope],
            # The verifier checks ``aud`` itself; Okta does not bind tokens to the
            # RFC 8707 resource the client sends.
            validate_token_resource=False,
        ),
    )

    async def ask_dex(question: str, thread_id: str = "") -> CallToolResult:
        """Ask Dex a question.

        Args:
            question: The user's question, in their own words.
            thread_id: Optional. Continue this Dex conversation.
        """
        return await tools.ask_dex(services.get(), question, thread_id)

    async def ask_dex_status(thread_id: str) -> CallToolResult:
        """Get the latest result of a Dex conversation.

        Args:
            thread_id: The thread_id that ask_dex returned.
        """
        return await tools.ask_dex_status(services.get(), thread_id)

    async def dex_respond(
        thread_id: str,
        decision: str,
        answer: str = "",
        form_values: dict[str, Any] | None = None,
        tool_call_id: str = "",
    ) -> CallToolResult:
        """Reply to Dex when it is waiting for input.

        Args:
            thread_id: The thread_id of the paused Dex conversation.
            decision: "answer", "cancel" or "feedback". "submit" is always refused.
            answer: The user's answer, or the requested change for "feedback".
            form_values: Optional. Form answers keyed by field id.
            tool_call_id: Optional. The tool_call_id from the needs_input result.
        """
        return await tools.dex_respond(
            services.get(), thread_id, decision, answer, form_values, tool_call_id
        )

    server.add_tool(
        ask_dex,
        name="ask_dex",
        title="Ask Dex",
        description=tools.ASK_DEX_DESCRIPTION,
        # Not read-only: Dex can raise tickets (only after the user approves).
        annotations=ToolAnnotations(read_only_hint=False, open_world_hint=True),
        structured_output=False,
    )
    server.add_tool(
        ask_dex_status,
        name="ask_dex_status",
        title="Dex result",
        description=tools.ASK_DEX_STATUS_DESCRIPTION,
        annotations=ToolAnnotations(read_only_hint=True, idempotent_hint=True),
        structured_output=False,
    )
    server.add_tool(
        dex_respond,
        name="dex_respond",
        title="Reply to Dex",
        description=tools.DEX_RESPOND_DESCRIPTION,
        # Cancel stops a pending action, so it is not read-only.
        annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False),
        structured_output=False,
    )
    return server


def build_mcp_app(server: MCPServer, settings: Settings) -> Starlette:
    """The Streamable HTTP app. Stateless with JSON responses, so any replica can serve any request."""
    app = server.streamable_http_app(
        streamable_http_path=MCP_PATH,
        json_response=True,
        stateless_http=True,
        transport_security=_transport_security(settings),
    )
    # Insert before the SDK's own metadata route, which lists one issuer only.
    app.router.routes[:0] = _protected_resource_routes(settings)
    return app
