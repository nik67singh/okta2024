from dataclasses import dataclass


@dataclass
class InboundAuthConfig:
    """Config for validating inbound Okta JWTs."""
    enabled: bool = False
    domain: str | None = None
    audience: str = "servicenow-mcp"
    issuer: str | None = None
    jwks_uri: str | None = None


@dataclass
class BedrockConfig:
    """Config for AWS Bedrock runtime client used by the query classifier."""
    region: str
    model_id: str


@dataclass
class CatalogConfig:
    """Config for the ServiceNow scoped HR catalog API (static service account)."""
    base_url: str
    username: str
    password: str
    path: str = "/api/x_okta2_okta_cat_0/hr_catalog/items"
    ttl_seconds: int = 86400  # 24 hours


@dataclass
class ValkeyConfig:
    """Config for the Valkey L2 cache (optional; absent => L2 disabled)."""
    url: str | None = None
    host: str | None = None
    port: int = 6379
    password: str | None = None
    ssl: bool = False
    catalog_key: str = "servicenow:hr_catalog"
    ttl_seconds: int = 86400


_HR_TICKET_PATH = "/people?id=hrm_ticket_page&table=sn_hr_core_case&sys_id="

_PORTAL_HOSTS = {
    "DEV": "oktadev.service-now.com",
    "UAT": "oktatest.service-now.com",
}


@dataclass
class ServerConfig:
    instance: str
    service_env: str = "DEV"
    bedrock: BedrockConfig | None = None
    catalog: CatalogConfig | None = None
    inbound_auth: InboundAuthConfig | None = None
    request_timeout: int = 30
    transport_host: str | None = None
    transport_port: int = 8000
    valkey: ValkeyConfig | None = None

    def base_url(self) -> str:
        return f"https://{self.instance}.service-now.com/api/now/table/"

    def catalog_base_url(self) -> str:
        return f"https://{self.instance}.service-now.com/api/sn_sc/servicecatalog/"

    def hr_ticket_url(self, sys_id: str) -> str:
        key = self.service_env.upper()
        if key not in _PORTAL_HOSTS:
            raise ValueError(f"Unknown SERVICE_ENV {self.service_env!r}. Must be one of: {', '.join(_PORTAL_HOSTS)}")
        return f"https://{_PORTAL_HOSTS[key]}{_HR_TICKET_PATH}{sys_id}"
