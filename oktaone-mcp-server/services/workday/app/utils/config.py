import os
from pathlib import Path

from dotenv import load_dotenv

from app.auth.config import InboundAuthConfig, ServerConfig


# Package root: app/utils/config.py → up two levels = workday-mcp/
_PACKAGE_ROOT = Path(__file__).resolve().parent.parent.parent


def load_config() -> ServerConfig:
    # Look for .env at the workday-mcp directory regardless of cwd. Used
    # for local dev / docker-compose; in production env vars come from the
    # ECS task definition.
    load_dotenv(_PACKAGE_ROOT / ".env")

    tenant = (os.getenv("WORKDAY_TENANT") or "").strip()
    if not tenant:
        raise ValueError("WORKDAY_TENANT environment variable is required")

    base_url = (os.getenv("WORKDAY_BASE_URL") or "").strip()
    if not base_url:
        raise ValueError("WORKDAY_BASE_URL environment variable is required")

    # Empty when unset — soap_endpoint() will then drop the version
    # segment and Workday will route to the tenant's active version.
    wsdl_version = (os.getenv("WORKDAY_WSDL_VERSION") or "").strip()
    request_timeout = int((os.getenv("WORKDAY_REQUEST_TIMEOUT") or "30").strip())

    transport_host = (os.getenv("MCP_TRANSPORT_HOST") or "0.0.0.0").strip()
    transport_port = int((os.getenv("MCP_TRANSPORT_PORT") or "8085").strip())

    # ── Inbound auth — Okta JWT validation ──
    inbound_auth = None
    if os.getenv("INBOUND_AUTH_ENABLED", "").strip().lower() == "true":
        inbound_auth = InboundAuthConfig(
            enabled=True,
            domain=(os.getenv("INBOUND_AUTH_DOMAIN") or "").strip() or None,
            audience=(os.getenv("INBOUND_AUTH_AUDIENCE") or "workday-mcp").strip(),
            issuer=(os.getenv("INBOUND_AUTH_ISSUER") or "").strip() or None,
            jwks_uri=(os.getenv("INBOUND_AUTH_JWKS_URI") or "").strip() or None,
        )

    return ServerConfig(
        tenant=tenant,
        base_url=base_url,
        wsdl_version=wsdl_version,
        request_timeout=request_timeout,
        inbound_auth=inbound_auth,
        transport_host=transport_host,
        transport_port=transport_port,
    )
