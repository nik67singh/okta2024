"""Outbound auth header builder for Workday calls.

The MCP no longer holds Workday OAuth credentials. The upstream
orchestrator owns the OAuth STS Token Exchange (ID token + client
assertion → Workday access_token, with one-time interactive consent
on first use), refreshes that token on its side, and forwards the
resulting access token on every inbound request as `X-App-Token`.

`InboundAuthMiddleware` parks the token on the `request_auth`
ContextVar; this manager just reads it back and stamps the SOAP
request headers. If the token is missing or expired, we surface
the 401 to the orchestrator and let it re-mint — the MCP never
attempts to refresh.
"""

from __future__ import annotations

import structlog

from app.auth.context import request_auth

logger = structlog.get_logger(__name__)


class AuthManager:
    """Stateless reader of the per-request Workday access token."""

    def get_headers(self, soap_action: str = "") -> dict[str, str]:
        token = self._resolve_token()
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "text/xml; charset=utf-8",
            "Accept": "text/xml, application/soap+xml",
            "SOAPAction": f'"{soap_action}"',
        }

    def get_rest_headers(self) -> dict[str, str]:
        token = self._resolve_token()
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    @staticmethod
    def _resolve_token() -> str:
        ctx = request_auth.get()
        if ctx and ctx.app_token:
            return ctx.app_token
        raise ValueError(
            "No Workday auth context. The inbound request must carry "
            "X-App-Token; this MCP does not mint tokens."
        )
