from fastapi.testclient import TestClient

from okta.tdi.external.api.endpoint import app
from okta.tdi.external.common.http import AgentHeaders


def test_ping_returns_200():
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/v1/status/ping")
    assert response.status_code == 200
    assert response.json() == {"status": "OK"}


def test_authping_returns_401_when_not_authenticated():
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get(
            "/v1/status/authping",
            headers={AgentHeaders.IS_AUTHENTICATED.value: "false"},
        )
    assert response.status_code == 401
    assert response.json() == {"status": "unauthorized"}
