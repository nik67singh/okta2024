import pytest
from app.utils.config import load_config
from app.auth.config import BedrockConfig, ServerConfig


def test_load_config_minimal(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "dev12345")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.delenv("INBOUND_AUTH_ENABLED", raising=False)

    config = load_config()

    assert config.instance == "dev12345"
    assert config.inbound_auth is None
    assert config.request_timeout == 30


def test_load_config_missing_instance_raises(monkeypatch):
    monkeypatch.delenv("SN_INSTANCE", raising=False)
    with pytest.raises(ValueError, match="SN_INSTANCE"):
        load_config()


def test_load_config_transport(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "dev12345")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.setenv("MCP_TRANSPORT_HOST", "0.0.0.0")
    monkeypatch.setenv("MCP_TRANSPORT_PORT", "8084")
    monkeypatch.delenv("INBOUND_AUTH_ENABLED", raising=False)

    config = load_config()

    assert config.transport_host == "0.0.0.0"
    assert config.transport_port == 8084


def test_load_config_bedrock_uses_defaults_when_unset(monkeypatch):
    """When AWS_REGION / BEDROCK_MODEL_ID are unset, load_config() still
    produces a usable BedrockConfig (non-empty fallback values, so the
    Bedrock client can boot without explicit env config)."""
    monkeypatch.setenv("SN_INSTANCE", "dev12345")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.delenv("AWS_REGION", raising=False)
    monkeypatch.delenv("BEDROCK_MODEL_ID", raising=False)

    cfg = load_config()

    assert isinstance(cfg.bedrock, BedrockConfig)
    assert cfg.bedrock.region
    assert cfg.bedrock.model_id


def test_load_config_bedrock_reads_env_vars(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "dev12345")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.setenv("AWS_REGION", "eu-central-1")
    monkeypatch.setenv("BEDROCK_MODEL_ID", "anthropic.claude-3-5-haiku-20241022-v1:0")

    cfg = load_config()

    assert cfg.bedrock.region == "eu-central-1"
    assert cfg.bedrock.model_id == "anthropic.claude-3-5-haiku-20241022-v1:0"


def test_load_config_reads_catalog_config(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "oktadev")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    from app.utils.config import load_config
    cfg = load_config()
    assert cfg.catalog.base_url == "https://oktadev.service-now.com"
    assert cfg.catalog.username == "svc"
    assert cfg.catalog.password == "pw"
    assert cfg.catalog.ttl_seconds == 86400


def test_load_config_catalog_base_url_override(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "oktadev")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.setenv("SN_CATALOG_BASE_URL", "https://other.service-now.com")
    monkeypatch.setenv("SN_CATALOG_TTL", "60")
    from app.utils.config import load_config
    cfg = load_config()
    assert cfg.catalog.base_url == "https://other.service-now.com"
    assert cfg.catalog.ttl_seconds == 60


def test_load_config_raises_without_catalog_creds(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "oktadev")
    monkeypatch.delenv("SN_CATALOG_USER", raising=False)
    monkeypatch.delenv("SN_CATALOG_PASSWORD", raising=False)
    from app.utils.config import load_config
    import pytest
    with pytest.raises(ValueError, match="SN_CATALOG_USER"):
        load_config()


def test_load_config_valkey_none_when_unset(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "oktadev")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.delenv("VALKEY_URL", raising=False)
    monkeypatch.delenv("VALKEY_HOST", raising=False)
    from app.utils.config import load_config
    cfg = load_config()
    assert cfg.valkey is None


def test_load_config_valkey_from_url(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "oktadev")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.setenv("VALKEY_URL", "redis://cache:6379/0")
    from app.utils.config import load_config
    cfg = load_config()
    assert cfg.valkey.url == "redis://cache:6379/0"
    assert cfg.valkey.catalog_key == "servicenow:hr_catalog"
    assert cfg.valkey.ttl_seconds == 86400


def test_load_config_valkey_from_host(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "oktadev")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.delenv("VALKEY_URL", raising=False)
    monkeypatch.setenv("VALKEY_HOST", "cache.internal")
    monkeypatch.setenv("VALKEY_PORT", "6380")
    monkeypatch.setenv("VALKEY_CATALOG_KEY", "custom:key")
    monkeypatch.setenv("VALKEY_TTL", "60")
    from app.utils.config import load_config
    cfg = load_config()
    assert cfg.valkey.host == "cache.internal"
    assert cfg.valkey.port == 6380
    assert cfg.valkey.catalog_key == "custom:key"
    assert cfg.valkey.ttl_seconds == 60


def test_load_config_valkey_ssl_default_false(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "oktadev")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.setenv("VALKEY_HOST", "cache.internal")
    monkeypatch.delenv("VALKEY_SSL", raising=False)
    from app.utils.config import load_config
    cfg = load_config()
    assert cfg.valkey.ssl is False


def test_load_config_valkey_ssl_true(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "oktadev")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.setenv("VALKEY_HOST", "cache.internal")
    monkeypatch.setenv("VALKEY_SSL", "true")
    from app.utils.config import load_config
    cfg = load_config()
    assert cfg.valkey.ssl is True


def test_load_config_valkey_ssl_case_insensitive(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "oktadev")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.setenv("VALKEY_HOST", "cache.internal")
    monkeypatch.setenv("VALKEY_SSL", "TRUE")
    from app.utils.config import load_config
    cfg = load_config()
    assert cfg.valkey.ssl is True


def test_load_config_service_env_defaults_to_dev(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "oktadev")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.delenv("SERVICE_ENV", raising=False)
    cfg = load_config()
    assert cfg.service_env == "DEV"


def test_load_config_service_env_normalized(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "oktadev")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.setenv("SERVICE_ENV", " uat ")
    cfg = load_config()
    assert cfg.service_env == "UAT"


def test_load_config_service_env_invalid_raises(monkeypatch):
    monkeypatch.setenv("SN_INSTANCE", "oktadev")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.setenv("SERVICE_ENV", "STAGING")
    with pytest.raises(ValueError, match="SERVICE_ENV"):
        load_config()


def test_hr_ticket_url_dev():
    cfg = ServerConfig(instance="oktadev", service_env="DEV")
    url = cfg.hr_ticket_url("abc123")
    assert url == "https://oktadev.service-now.com/people?id=hrm_ticket_page&table=sn_hr_core_case&sys_id=abc123"


def test_hr_ticket_url_uat():
    cfg = ServerConfig(instance="oktatest", service_env="UAT")
    url = cfg.hr_ticket_url("abc123")
    assert url == "https://oktatest.service-now.com/people?id=hrm_ticket_page&table=sn_hr_core_case&sys_id=abc123"
