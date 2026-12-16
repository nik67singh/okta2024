"""
Salesforce-specific configuration.

Loads connection settings from environment variables.
In mock mode, uses sensible defaults and skips real Salesforce connectivity.
"""

import os
from typing import TYPE_CHECKING, Optional, Set

from okta.tdi.external.mcp.common.config import BaseTransportConfig
from okta.tdi.external.mcp.salesforce.idgw_token_provider import IdgwTokenProvider

if TYPE_CHECKING:
    from .idgw_token_provider import IdgwTokenProvider


class SalesforceConfig(BaseTransportConfig):
    """Salesforce connection configuration — loaded once at startup."""

    def __init__(self):
        super().__init__()
        self.instance_url: str = ""
        self.access_token: str = ""
        self.api_version: str = "v62.0"
        self.read_only: bool = True
        self.max_soql_records: int = 200
        self.allowed_objects: Optional[Set[str]] = None
        self.idgw_server_url: str = ""
        self.sf_connection_name: str = ""
        self.token_provider: Optional["IdgwTokenProvider"] = None

    def load(self, args=None) -> "SalesforceConfig":
        self.load_transport(args)

        # Convention: AWS_REGION=local or MOCK_MODE=true → skip real SF
        aws_region = os.getenv("AWS_REGION", "").strip().lower()
        if aws_region == "local" and not self.mock_mode:
            self.mock_mode = True

        self.instance_url = os.getenv("SF_INSTANCE_URL", "").strip()
        self.access_token = os.getenv("SF_ACCESS_TOKEN", "").strip()
        self.api_version = os.getenv("SF_API_VERSION", "v62.0").strip()
        self.read_only = os.getenv("SF_READ_ONLY", "true").strip().lower() != "false"
        self.max_soql_records = int(os.getenv("SF_MAX_SOQL_RECORDS", "200"))

        allowed_raw = os.getenv("SF_ALLOWED_OBJECTS", "").strip()
        if allowed_raw:
            self.allowed_objects = {o.strip() for o in allowed_raw.split(",") if o.strip()}

        self.idgw_server_url = os.getenv("IDGW_SERVER_URL", "").strip()
        self.sf_connection_name = os.getenv("SF_CONNECTION_NAME", "").strip()

        if self.mock_mode:
            self.instance_url = self.instance_url or "https://mock.salesforce.com"
            self.access_token = self.access_token or "MOCK_TOKEN"
        else:
            if not self.instance_url:
                raise ValueError("SF_INSTANCE_URL is required (or set MOCK_MODE=true)")
            if not self.idgw_server_url:
                raise ValueError("IDGW_SERVER_URL is required (or set MOCK_MODE=true)")
            if not self.sf_connection_name:
                raise ValueError("SF_CONNECTION_NAME is required (or set MOCK_MODE=true)")

            self.token_provider = IdgwTokenProvider(
                idgw_base_url=self.idgw_server_url,
                sf_instance_url=self.instance_url,
                connection=self.sf_connection_name,
            )

        return self
