"""Page URLs without a trailing slash must redirect relatively, keeping the
browser's own scheme, host and port (HTTPS ALB, local login proxy)."""

import pytest
from starlette.testclient import TestClient

from tdi_portal import tdi_portal as portal
from tdi_portal.nav import MOVED, ROUTES


@pytest.fixture
def client():
    with TestClient(portal.api, follow_redirects=False) as client:
        yield client


@pytest.mark.parametrize("path", [*ROUTES.values(), *(f"/{old}" for old in MOVED)])
def test_every_page_redirects_relatively(client, path):
    response = client.get(path, headers={"host": "tdi-devprod-portal.atko.ai", "x-forwarded-proto": "https"})
    assert response.status_code == 307
    assert response.headers["location"] == path + "/"


def test_query_string_is_kept(client):
    response = client.get("/performance?project=okta_one&days=7")
    assert response.headers["location"] == "/performance/?project=okta_one&days=7"


@pytest.mark.parametrize("path", ["/performance/", "/reports/performance/okta_one/run-1.html", "/api/logout"])
def test_other_paths_are_not_redirected_by_it(client, path, monkeypatch):
    monkeypatch.setattr(portal, "request_claims", lambda headers: {})  # signed out
    response = client.get(path)
    assert response.headers.get("location", "") != path + "/"
