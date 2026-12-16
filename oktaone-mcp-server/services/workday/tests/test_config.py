import pytest

from app.auth.config import ServerConfig
from app.utils.config import load_config


def test_load_config_minimum(monkeypatch):
    monkeypatch.setenv("WORKDAY_TENANT", "osv_okta1")
    monkeypatch.setenv("WORKDAY_BASE_URL", "https://wd5-impl-services1.workday.com")
    cfg = load_config()
    assert isinstance(cfg, ServerConfig)
    assert cfg.tenant == "osv_okta1"
    # Default — empty so Workday routes to the tenant's active WSDL version.
    assert cfg.wsdl_version == ""
    assert cfg.inbound_auth is None
    assert cfg.transport_host == "0.0.0.0"
    assert cfg.transport_port == 8085


def test_load_config_with_inbound_auth(monkeypatch):
    monkeypatch.setenv("WORKDAY_TENANT", "osv_okta1")
    monkeypatch.setenv("WORKDAY_BASE_URL", "https://wd5-impl-services1.workday.com")
    monkeypatch.setenv("INBOUND_AUTH_ENABLED", "true")
    monkeypatch.setenv("INBOUND_AUTH_DOMAIN", "example.okta.com/oauth2/default")
    monkeypatch.setenv("INBOUND_AUTH_AUDIENCE", "workday-mcp")
    monkeypatch.setenv("INBOUND_AUTH_ISSUER", "https://example.okta.com")
    cfg = load_config()
    assert cfg.inbound_auth is not None
    assert cfg.inbound_auth.audience == "workday-mcp"
    assert cfg.inbound_auth.domain == "example.okta.com/oauth2/default"


def test_soap_endpoint_format_with_pinned_version(monkeypatch):
    monkeypatch.setenv("WORKDAY_TENANT", "osv_okta1")
    monkeypatch.setenv("WORKDAY_BASE_URL", "https://wd5-impl-services1.workday.com")
    monkeypatch.setenv("WORKDAY_WSDL_VERSION", "v46.1")
    cfg = load_config()
    assert cfg.soap_endpoint("Absence_Management") == (
        "https://wd5-impl-services1.workday.com/ccx/service/osv_okta1/Absence_Management/v46.1"
    )


def test_soap_endpoint_omits_version_segment_when_unset(monkeypatch):
    monkeypatch.setenv("WORKDAY_TENANT", "osv_okta1")
    monkeypatch.setenv("WORKDAY_BASE_URL", "https://wd5-impl-services1.workday.com")
    cfg = load_config()
    # No trailing /vNN — Workday routes to the tenant-active version.
    assert cfg.soap_endpoint("Absence_Management") == (
        "https://wd5-impl-services1.workday.com/ccx/service/osv_okta1/Absence_Management"
    )


def test_load_config_missing_tenant_raises(monkeypatch):
    monkeypatch.setenv("WORKDAY_BASE_URL", "https://x.workday.com")
    with pytest.raises(ValueError, match="WORKDAY_TENANT"):
        load_config()
