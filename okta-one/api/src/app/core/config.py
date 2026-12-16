from __future__ import annotations

import json
import os
import urllib.parse
from functools import lru_cache
from typing import Annotated, Any, Literal, Optional

from cryptography.fernet import Fernet
from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file.

    All fields can be overridden via environment variables (case-insensitive).
    Example: ``APP_NAME`` env var overrides the ``app_name`` field.
    """

    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application metadata ──────────────────────────────────────────────
    app_name: str = "okta-one-api"
    app_version: str = "0.1.0"
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = False
    enable_docs: bool = False

    # ── Server ────────────────────────────────────────────────────────────
    host: str = "0.0.0.0"  # noqa: S104
    port: int = 8000
    workers: int = 1

    # ── Logging ───────────────────────────────────────────────────────────
    log_level: str = "INFO"
    log_json: bool = True

    # ── CORS ──────────────────────────────────────────────────────────────
    # Default = empty; every environment MUST set CORS_ORIGINS explicitly.
    cors_origins: list[str] = []
    cors_allow_credentials: bool = True
    cors_allow_methods: list[str] = ["GET", "POST", "OPTIONS"]
    cors_allow_headers: list[str] = ["Content-Type", "X-Request-ID"]

    # ── Okta OIDC ─────────────────────────────────────────────────────────
    okta_domain: str = ""
    okta_client_id: str = ""
    okta_client_secret: str = ""
    okta_redirect_uri: str = "http://localhost:3000/api/auth/callback"
    okta_redirect_cli_uri: str = "http://localhost:8765/api/auth/callback"
    okta_principal_id: str = ""
    okta_private_jwk: dict[str, Any] = {}
    okta_scopes: Annotated[list[str], NoDecode] = ["openid", "profile", "email", "offline_access"]

    # ── Okta AI Agent Directory ──────────────────────────────────────────
    # Dex uses a distinct OAuth client and private key. Category access tokens
    # are cached encrypted in the user record for at most 60 seconds; Dex
    # ID/refresh credentials are persisted to perform cache-miss exchanges.
    agent_delegation_enabled: bool = False
    okta_agent_client_id: str = ""
    okta_agent_private_jwk: dict[str, Any] = {}
    okta_agent_redirect_uri: str = ""
    okta_agent_custom_as_issuer: str = ""
    okta_agent_categories: dict[str, dict[str, str]] = {}
    okta_agent_scopes: Annotated[list[str], NoDecode] = ["openid", "offline_access"]
    okta_agent_token_refresh_buffer_seconds: int = 300
    # Experimental: sign in with the Dex agent client alone (no okta-one app
    # login) via /auth/agent/*. Users who sign in that way call LangGraph
    # with Dex's own access token. On when this callback URI is set and
    # AGENT_DELEGATION_ENABLED is on (see agent_auth_enabled).
    agent_auth_redirect_uri: str = ""
    # Apps other than the okta-one web frontend that may start an agent
    # login and get the browser back: client id -> {"origins": [...]}.
    # Example: {"studio-web": {"origins": ["https://studio.one.dev.atko.ai"]}}.
    # Only origins under COOKIE_DOMAIN can use the session cookie it sets.
    agent_auth_clients: dict[str, dict[str, Any]] = {}

    connector_sts_via_agent: bool = False

    # ── Slack link rendering ──────────────────────────────────────────────
    # Destinations whose links may render label-only. Every other link visibly includes its
    # hostname, so model text cannot conceal where a link goes. Each entry is matched exactly
    # against the link's hostname; ``*.example.com`` instead matches any subdomain of
    # ``example.com`` (not the bare apex). Never use ``*.`` on a multi-tenant platform's shared
    # domain (``atlassian.net``, ``service-now.com``, ``slack.com``, ``okta.com``,
    # ``oktapreview.com``): list the tenant host exactly.
    slack_trusted_link_hosts: list[str] = [
        "*.atko.ai",
        "okta.service-now.com",
        "oktadev.service-now.com",
        "oktainc.atlassian.net",
        "okta.slack.com",
        "okta.app.simpplr.com",
        "www.okta.com",
    ]

    # ── Connectors — STS resource indicators ─────────────────────────────
    # Set each to the Okta Managed Connection resource indicator URI for the
    # corresponding app.  Leave empty to skip STS exchange for that connector.
    servicenow_resource_indicator: str = ""
    google_resource_indicator: str = ""
    jira_resource_indicator: str = ""
    workday_resource_indicator: str = ""

    # ── Redis (AWS ElastiCache) ───────────────────────────────────────────
    # Data classification: Okta Restricted — Okta Data Classification and
    # Handling Standard. redis_password and session_secret below are secrets,
    # and the Redis store these front holds session/token material (see
    # auth_store.py, session.py), which is Restricted.
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""
    redis_ssl: bool = False
    redis_db: int = 0
    token_ttl_seconds: int = 900

    # ── Session and credential protection ─────────────────────────────────
    # SESSION_SECRET signs the browser session cookie only. TOKEN_SECRET is a
    # separately generated Fernet key for tokens stored in Redis.
    session_secret: str = ""
    token_secret: str = ""
    # 1 day — matches the expected lifetime of the Okta refresh_token stored
    # encrypted inside the session. Shortening this would force re-login before
    # the refresh_token itself expires.
    session_ttl_seconds: int = 86400
    # Cookie Domain attribute for the session cookie. When unset (default),
    # the cookie is host-only — only sent back to the exact host that issued
    # it. When set to a parent like `one.dev.atko.ai`, the cookie is sent to
    # that host AND every subdomain (`api.one.dev.atko.ai`, `studio.one.*`,
    # etc.). Required so the session issued by the frontend at
    # `one.<env>.atko.ai` is recognized when the browser hits the api at
    # `api.one.<env>.atko.ai` (sibling subdomain — without Domain set, the
    # browser doesn't send the cookie cross-host and the api re-initiates
    # OAuth). Populated per env via the platform's envOverrides in
    # cicd/ci.yaml. Empty string falls back to host-only behavior.
    cookie_domain: str = ""
    # 90 days — shared per-user credential record. Cookie sessions are short
    # pointers to this record; activity slides both lifetimes independently.
    user_record_ttl_seconds: int = 7776000

    # ── Okta user access token ────────────────────────────────────────────
    # How long before an access_token's expiry we proactively refresh it.
    # 5 minutes gives plenty of headroom for a downstream request to complete
    # without the token expiring mid-flight.
    access_token_refresh_buffer_seconds: int = 300

    # ── Connector token ref_id ────────────────────────────────────────────
    # Before sending a ref_id off to the LangGraph agent (which may hand it
    # to MCP servers), we check its remaining Redis TTL. If under this
    # buffer, we re-run the STS exchange and send a fresh ref_id. 10 minutes
    # provides a pre-handoff safety window but is below the agent's 15-minute
    # run guardrail and does not guarantee a ref_id will outlive the longest
    # possible run.
    ref_id_refresh_buffer_seconds: int = 600

    # ── LangGraph Agent (LangGraph Platform deployment) ───────────────────
    # Base URL of the LangGraph Platform deployment (ELB hostname, no path).
    # The /lgp/<deployment_id>/ prefix is appended in code so we can swap
    # deployments without editing the base URL.
    langgraph_api_url: str = "http://localhost:8123"
    # Deployment-specific segment (e.g. "okta-one-orchestrator-40a6055f9f...").
    # Every outbound request path is built as
    #   {langgraph_api_url}/lgp/{langgraph_deployment_id}/threads/...
    langgraph_deployment_id: str = ""
    # Graph / assistant name — sent in the request body as "assistant_id".
    langgraph_graph_id: str = "okta-one-orchestrator"
    # Optional API key if the deployment enforces one on top of our Bearer auth.
    langgraph_api_key: str = ""

    # ── Connectors — app-specific config ─────────────────────────────
    servicenow_instance: str = ""
    jira_site: str = ""

    # ── Middleware DB ─────────────────────────────────────────────────────
    # Postgres connection URI for the okta-one Aurora cluster's ``middleware``
    # logical DB (separate from the agent DB; the api never connects to
    # agent). In K8s the ai-agent chart's ``connections: [db]`` +
    # ``database: middleware`` wiring provisions a pgbouncer sidecar that
    # handles RDS IAM token rotation; this URI then points at
    # localhost:5432/middleware (the sidecar). See cicd/ci.yaml's api
    # service block. Locally docker-compose sets it to the dev postgres.
    # When unset (e.g. running the api without docker-compose, or test env)
    # the api still boots; feedback persistence just no-ops.
    database_uri: Optional[str] = None

    # ── Frontend ──────────────────────────────────────────────────────────
    frontend_url: str = "http://localhost:3000"

    # ── Slack (Dex agent surface) ─────────────────────────────────────────
    # Data classification: Okta Restricted — both tokens are credentials.
    # slack_enabled is the master switch; when False nothing Slack-related starts.
    # No client secret or signing secret is needed: the former is only for the
    # distributed "Add to Slack" install flow, and Socket Mode connections are
    # pre-authenticated by the app token, so there is no request to verify.
    slack_enabled: bool = False
    slack_bot_token: str = ""  # xoxb- — Web API calls
    slack_app_token: str = ""  # xapp- — Socket Mode connection
    # 7 days, fixed from the last Slack-initiated sign-in. Deliberately not slid
    # by activity: a binding written to the wrong Okta user must still lapse
    # even if it is used every day.
    slack_link_ttl_seconds: int = 604800

    # ── MCP server ────────────────────────────────────────────────────────
    # MCP_ENABLED mounts Dex's MCP endpoint at /mcp inside this api.
    # The issuer is a dedicated authorization server: sharing one with another
    # token type would let a token minted for that purpose replay here.
    mcp_enabled: bool = False
    # The URL that hosts reach: the api's own public URL, for example
    # https://api.one.atko.ai. It is the resource identifier in the tokens.
    mcp_public_base_url: str = "http://localhost:8000"
    mcp_oauth_issuer: str = ""
    mcp_oauth_audience: str = "api://okta-one-mcp"
    mcp_oauth_scope: str = "dex:ask"
    mcp_oauth_client_ids: Annotated[list[str], NoDecode] = []
    # Cross App Access: a gateway redeems an ID-JAG at the Dex resource
    # authorization server. The client IDs are the resource-side clients that
    # redeem it (the token's ``cid``), not the gateway's own client.
    mcp_xaa_enabled: bool = False
    mcp_xaa_issuer: str = ""
    mcp_xaa_audience: str = ""
    mcp_xaa_client_ids: Annotated[list[str], NoDecode] = []
    mcp_xaa_jwks_uri: str = ""
    # Run Dex for an XAA caller with no web sign-in: Dex swaps the XAA token for
    # the agent, category and connector tokens. Off: an XAA caller needs a user
    # record from the web sign-in, as before.
    mcp_xaa_delegation_enabled: bool = False
    # The agent token that Dex mints for an XAA caller. Its audience is the
    # custom authorization server's audience; Okta sets it, not the request.
    mcp_agent_token_scope: str = "oktaone.agent.access"  # noqa: S105 - a scope name
    mcp_agent_token_audience: str = ""
    # Slackbot aborts a tool call at 60s; the remainder covers transport and rendering.
    mcp_inline_budget_seconds: int = 45

    # ── Validators ────────────────────────────────────────────────────────

    @field_validator("token_secret")
    @classmethod
    def validate_token_secret(cls, v: str) -> str:
        """Accept only Fernet-compatible encryption keys when one is provided."""
        if not v:
            return v
        try:
            Fernet(v.encode())
        except ValueError as exc:
            raise ValueError(
                "TOKEN_SECRET must be a URL-safe base64-encoded 32-byte Fernet key"
            ) from exc
        return v

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = v.upper()
        if upper not in valid:
            raise ValueError(f"log_level must be one of {valid}")
        return upper

    @field_validator("okta_private_jwk", "okta_agent_private_jwk", mode="before")
    @classmethod
    def parse_jwk(cls, v: Any) -> dict[str, Any]:
        """Accept both a JSON string and a dict for the private JWK."""
        if isinstance(v, str):
            try:
                return json.loads(v)  # type: ignore[no-any-return]
            except json.JSONDecodeError:
                return {}
        if isinstance(v, dict):
            return v
        return {}

    @field_validator("agent_auth_clients")
    @classmethod
    def validate_agent_auth_clients(cls, v: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """Each client needs bare ``scheme://host[:port]`` origins, so return URLs stay exact."""
        for client_id, config in v.items():
            origins = config.get("origins") if isinstance(config, dict) else None
            if not isinstance(origins, list) or not origins:
                raise ValueError(f"agent_auth_clients[{client_id!r}] needs a non-empty 'origins' list")
            for origin in origins:
                parsed = urllib.parse.urlsplit(str(origin))
                if (
                    parsed.scheme not in {"http", "https"}
                    or not parsed.netloc
                    or f"{parsed.scheme}://{parsed.netloc}" != origin
                ):
                    raise ValueError(f"agent_auth_clients[{client_id!r}] origin is not a bare origin: {origin!r}")
        return v

    @field_validator("okta_scopes", "okta_agent_scopes", mode="before")
    @classmethod
    def parse_scopes(cls, v: Any) -> list[str]:
        """Accept a space-separated string or a list."""
        if isinstance(v, str):
            value = v.strip()
            if value.startswith("["):
                try:
                    parsed = json.loads(value)
                except json.JSONDecodeError:
                    parsed = None
                if isinstance(parsed, list):
                    return [str(scope) for scope in parsed]
            return v.split()
        return v  # type: ignore[no-any-return]

    @field_validator("mcp_oauth_client_ids", "mcp_xaa_client_ids", mode="before")
    @classmethod
    def parse_client_ids(cls, v: Any) -> list[str]:
        """Accept a comma- or space-separated string, or a list."""
        if isinstance(v, str):
            return [part for part in v.replace(",", " ").split() if part]
        return v  # type: ignore[no-any-return]

    @field_validator("slack_trusted_link_hosts", mode="before")
    @classmethod
    def parse_trusted_link_hosts(cls, v: Any) -> list[str]:
        """Require a list of strings (no comma/space-separated or JSON string); entries are lowercased."""
        if not isinstance(v, list) or not all(isinstance(host, str) for host in v):
            raise ValueError("slack_trusted_link_hosts must be a list of strings")
        return [host.strip().lower() for host in v if host.strip()]

    # ── Startup validation ────────────────────────────────────────────────

    def validate_required_for_auth(self) -> list[str]:
        """Return a list of missing auth-related settings (empty == all good)."""
        required_fields = [
            "okta_domain",
            "okta_client_id",
            "okta_client_secret",
            "session_secret",
            "token_secret",
        ]
        if not self.connector_sts_via_agent:
            required_fields.append("okta_principal_id")
        missing: list[str] = []
        for field_name in required_fields:
            val = getattr(self, field_name)
            if not val or (isinstance(val, dict) and not val):
                missing.append(field_name.upper())

        if not self.connector_sts_via_agent:
            jwk = self.okta_private_jwk
            if not jwk or "kty" not in jwk:
                missing.append("OKTA_PRIVATE_JWK")
        elif not self.agent_delegation_enabled:
            missing.append("AGENT_DELEGATION_ENABLED (required by CONNECTOR_STS_VIA_AGENT)")

        if self.agent_delegation_enabled:
            agent_required = (
                "okta_agent_client_id",
                "okta_agent_redirect_uri",
                "okta_agent_custom_as_issuer",
                "okta_agent_categories",
            )
            for field_name in agent_required:
                value = getattr(self, field_name)
                if not value:
                    missing.append(field_name.upper())
            agent_jwk = self.okta_agent_private_jwk
            if not agent_jwk or "kty" not in agent_jwk:
                missing.append("OKTA_AGENT_PRIVATE_JWK")

        if self.agent_auth_redirect_uri:
            if not self.agent_delegation_enabled:
                missing.append("AGENT_DELEGATION_ENABLED (required by AGENT_AUTH_REDIRECT_URI)")
            if self.environment != "development":
                for client_id, config in self.agent_auth_clients.items():
                    if any(not str(origin).startswith("https://") for origin in config.get("origins", [])):
                        missing.append(f"AGENT_AUTH_CLIENTS (non-HTTPS origin for {client_id})")

        # ── CORS validation (all environments) ─────────────────────────
        if "*" in self.cors_origins and self.cors_allow_credentials:
            missing.append("CORS_ORIGINS (cannot use '*' with credentials)")

        # ── Block insecure defaults in non-development environments ────────
        if self.environment != "development":
            if self.session_secret in ("", "change-me-in-production"):
                missing.append("SESSION_SECRET (insecure default)")
            if not self.token_secret:
                missing.append("TOKEN_SECRET (missing Fernet key)")
            if not self.cors_origins:
                missing.append("CORS_ORIGINS (must not be empty)")
            if "*" in self.cors_origins:
                missing.append("CORS_ORIGINS (wildcard not allowed in production)")
            for origin in self.cors_origins:
                if origin != "*" and not origin.startswith("https://"):
                    missing.append(f"CORS_ORIGINS (non-HTTPS origin: {origin})")
                    break
            if self.frontend_url == "http://localhost:3000":
                missing.append("FRONTEND_URL (still localhost)")
            if not self.redis_ssl:
                missing.append("REDIS_SSL (must be True in production)")
            # Require a Redis AUTH token outside development so access control
            # does not reduce to network reachability (security review I-027).
            # The client only sends AUTH when redis_password is non-empty (see
            # core/redis.py, core/async_redis.py: ``redis_password or None``).
            if not self.redis_password:
                missing.append("REDIS_PASSWORD (must be set in production)")

        return missing

    def missing_mcp_xaa_delegation_settings(self) -> list[str]:
        """Settings that ``MCP_XAA_DELEGATION_ENABLED`` needs but that are not set."""
        missing: list[str] = []
        if not (self.mcp_enabled and self.mcp_xaa_enabled):
            missing.append("MCP_ENABLED and MCP_XAA_ENABLED")
        if not (self.agent_delegation_enabled and self.connector_sts_via_agent):
            missing.append("AGENT_DELEGATION_ENABLED and CONNECTOR_STS_VIA_AGENT")
        if not self.mcp_agent_token_audience:
            missing.append("MCP_AGENT_TOKEN_AUDIENCE")
        return missing

    @property
    def mcp_xaa_delegation_active(self) -> bool:
        """Delegation is on and complete. An incomplete setup turns it off but does not stop the api."""
        return self.mcp_xaa_delegation_enabled and not self.missing_mcp_xaa_delegation_settings()

    @property
    def agent_auth_enabled(self) -> bool:
        """The agent login is configured: its callback URI is set and delegation is on."""
        return bool(self.agent_auth_redirect_uri) and self.agent_delegation_enabled


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance.

    If AWS_SECRET_NAME is set, secrets are fetched from AWS Secrets Manager
    and injected into os.environ before Settings is constructed. This keeps
    pydantic-settings unaware of the secret source — it just reads env vars.

    Local dev: leave AWS_SECRET_NAME unset; .env.local is used as normal.
    """
    secret_name = os.environ.get("AWS_SECRET_NAME", "").strip()
    if secret_name:
        region = os.environ.get("AWS_REGION", "us-east-1").strip()
        from app.core.secrets import load_aws_secrets
        load_aws_secrets(secret_name, region)
    return Settings()


settings = get_settings()
