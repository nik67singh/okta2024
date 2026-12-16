import pytest
from app.auth.config import BedrockConfig, CatalogConfig, InboundAuthConfig, ServerConfig
from app.utils.config import load_config


@pytest.fixture
def bedrock_cfg(monkeypatch) -> BedrockConfig:
    """Real BedrockConfig built by load_config(), driven entirely by env vars."""
    monkeypatch.setenv("SN_INSTANCE", "dev12345")
    monkeypatch.setenv("SN_CATALOG_USER", "svc")
    monkeypatch.setenv("SN_CATALOG_PASSWORD", "pw")
    monkeypatch.delenv("INBOUND_AUTH_ENABLED", raising=False)
    return load_config().bedrock


@pytest.fixture
def catalog_cfg() -> CatalogConfig:
    return CatalogConfig(base_url="https://dev12345.service-now.com", username="svc", password="pw")


def test_server_config_base_url(bedrock_cfg, catalog_cfg):
    config = ServerConfig(instance="dev12345", bedrock=bedrock_cfg, catalog=catalog_cfg)
    assert config.base_url() == "https://dev12345.service-now.com/api/now/table/"


def test_server_config_base_url_uses_instance(bedrock_cfg, catalog_cfg):
    config = ServerConfig(instance="mycompany", bedrock=bedrock_cfg, catalog=catalog_cfg)
    assert "mycompany" in config.base_url()


def test_server_config_catalog_base_url():
    config = ServerConfig(instance="dev12345")
    assert (config.catalog_base_url() == "https://dev12345.service-now.com/api/sn_sc/servicecatalog/")

def test_server_config_defaults(bedrock_cfg, catalog_cfg):
    config = ServerConfig(instance="dev12345", bedrock=bedrock_cfg, catalog=catalog_cfg)
    assert config.inbound_auth is None
    assert config.request_timeout == 30
    assert config.transport_port == 8000


def test_inbound_auth_config_defaults():
    cfg = InboundAuthConfig()
    assert cfg.enabled is False
    assert cfg.audience == "servicenow-mcp"
    assert cfg.domain is None
