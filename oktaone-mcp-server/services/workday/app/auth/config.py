from __future__ import annotations

from dataclasses import dataclass


@dataclass
class InboundAuthConfig:
    """Config for validating inbound Okta JWTs."""
    enabled: bool = False
    domain: str | None = None
    audience: str = "workday-mcp"
    issuer: str | None = None
    jwks_uri: str | None = None


@dataclass
class ServerConfig:
    tenant: str
    base_url: str
    # WSDL version is intentionally NOT pinned in source. When empty,
    # Workday routes to the tenant's currently-active version for both
    # the SOAP URL and the request body's `wd:version` attribute.
    wsdl_version: str = ""
    request_timeout: int = 30

    # Inbound auth — validates the Okta JWT on each request. The Workday
    # access token rides alongside it as X-App-Token and is consumed by
    # AuthManager. This MCP no longer mints tokens itself; the upstream
    # orchestrator is the credential holder.
    inbound_auth: InboundAuthConfig | None = None

    # Transport — uvicorn host/port. HTTP-only; stdio mode was removed
    # when outbound OAuth was moved upstream.
    transport_host: str = "0.0.0.0"
    transport_port: int = 8085

    def soap_endpoint(self, service: str) -> str:
        base = f"{self.base_url.rstrip('/')}/ccx/service/{self.tenant}/{service}"
        return f"{base}/{self.wsdl_version}" if self.wsdl_version else base

    def rest_endpoint(self, service: str, version: str, resource_path: str) -> str:
        """Build a REST API URL on the main SOAP host (base_url, tenant in path).

        Pattern: {base_url}/ccx/api/{service}/{version}/{tenant}/{resource_path}
        e.g. https://wd5-impl-services1.workday.com/ccx/api/absenceManagement/v5/osv_okta1/balances
        """
        base = f"{self.base_url.rstrip('/')}/ccx/api/{service}/{version}/{self.tenant}"
        return f"{base}/{resource_path.lstrip('/')}"

