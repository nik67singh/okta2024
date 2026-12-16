import os
from dotenv import load_dotenv
from app.auth.config import BedrockConfig, CatalogConfig, InboundAuthConfig, ServerConfig, ValkeyConfig


def load_config() -> ServerConfig:
    load_dotenv()
    instance = os.getenv("SN_INSTANCE", "").strip()
    if not instance:
        raise ValueError("SN_INSTANCE environment variable is required")

    request_timeout = int((os.getenv("SN_REQUEST_TIMEOUT") or "30").strip())
    transport_host = (os.getenv("MCP_TRANSPORT_HOST") or "").strip() or None
    transport_port = int((os.getenv("MCP_TRANSPORT_PORT") or "8000").strip())

    # Bedrock (AWS region + model id; credentials come from default chain)
    bedrock = BedrockConfig(
        region=(os.getenv("AWS_REGION") or "us-west-2").strip(),
        model_id=(os.getenv("BEDROCK_MODEL_ID") or "us.anthropic.claude-haiku-4-5-20251001-v1:0").strip(),
    )

    # Catalog (ServiceNow scoped HR catalog API; static service-account creds)
    catalog_user = (os.getenv("SN_CATALOG_USER") or "").strip()
    catalog_password = (os.getenv("SN_CATALOG_PASSWORD") or "").strip()
    if not catalog_user or not catalog_password:
        raise ValueError(
            "SN_CATALOG_USER and SN_CATALOG_PASSWORD environment variables are required"
        )
    catalog = CatalogConfig(
        base_url=(
            os.getenv("SN_CATALOG_BASE_URL")
            or f"https://{instance}.service-now.com"
        ).strip(),
        username=catalog_user,
        password=catalog_password,
        path=(os.getenv("SN_CATALOG_PATH") or "/api/x_okta2_okta_cat_0/hr_catalog/items").strip(),
        ttl_seconds=int((os.getenv("SN_CATALOG_TTL") or "86400").strip()),
    )

    # Valkey L2 cache (optional). Only built when a URL or host is provided.
    valkey = None
    valkey_url = (os.getenv("VALKEY_URL") or "").strip() or None
    valkey_host = (os.getenv("VALKEY_HOST") or "").strip() or None
    if valkey_url or valkey_host:
        valkey = ValkeyConfig(
            url=valkey_url,
            host=valkey_host,
            port=int((os.getenv("VALKEY_PORT") or "6379").strip()),
            password=(os.getenv("VALKEY_PASSWORD") or "").strip() or None,
            ssl=(os.getenv("VALKEY_SSL") or "").strip().lower() == "true",
            catalog_key=(os.getenv("VALKEY_CATALOG_KEY") or "servicenow:hr_catalog").strip(),
            ttl_seconds=int((os.getenv("VALKEY_TTL") or "86400").strip()),
        )

    # Inbound auth (Okta JWT validation on incoming requests)
    inbound_auth = None
    if os.getenv("INBOUND_AUTH_ENABLED", "").strip().lower() == "true":
        domain = (os.getenv("INBOUND_AUTH_DOMAIN") or "").strip() or None
        audience = (os.getenv("INBOUND_AUTH_AUDIENCE") or "servicenow-mcp").strip()
        issuer = (os.getenv("INBOUND_AUTH_ISSUER") or "").strip() or None
        jwks_uri = (os.getenv("INBOUND_AUTH_JWKS_URI") or "").strip() or None
        inbound_auth = InboundAuthConfig(
            enabled=True,
            domain=domain,
            audience=audience,
            issuer=issuer,
            jwks_uri=jwks_uri,
        )

    _valid_envs = {"DEV", "UAT"}
    service_env = (os.getenv("SERVICE_ENV") or "DEV").strip().upper()
    if service_env not in _valid_envs:
        raise ValueError(f"Invalid SERVICE_ENV {service_env!r}. Must be one of: {', '.join(sorted(_valid_envs))}")

    return ServerConfig(
        instance=instance,
        service_env=service_env,
        bedrock=bedrock,
        inbound_auth=inbound_auth,
        catalog=catalog,
        request_timeout=request_timeout,
        transport_host=transport_host,
        transport_port=transport_port,
        valkey=valkey,
    )
