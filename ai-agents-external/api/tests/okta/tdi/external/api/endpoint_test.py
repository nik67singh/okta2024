import re

import pytest
from fastapi.testclient import TestClient

from okta.tdi.external.api.endpoint import app, CORS_ORIGIN_REGEX
from okta.tdi.external.common.agent.client import READYZ_THRESHOLD
from okta.tdi.external.common.metrics import GaugeMetrics, get_gauge


def test_cors_origin_regex():
    pattern = re.compile(CORS_ORIGIN_REGEX)
    assert pattern.fullmatch("https://support.clouditude.com")
    assert pattern.fullmatch("https://support.trexcloud.com")


@pytest.fixture(autouse=True)
def reset_gauge():
    if g := get_gauge(GaugeMetrics.active_backend_calls):
        g.set(0)
    yield
    if g := get_gauge(GaugeMetrics.active_backend_calls):
        g.set(0)


def test_readyz_ok():
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json()["status"] == "OK"
    assert response.json()["active"] == 0


def test_readyz_at_capacity():
    g = get_gauge(GaugeMetrics.active_backend_calls)
    assert g is not None
    g.set(READYZ_THRESHOLD)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json()["status"] == "OK"
    assert response.json()["active"] == READYZ_THRESHOLD
