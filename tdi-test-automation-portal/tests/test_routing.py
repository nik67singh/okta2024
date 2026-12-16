"""Real page registration and authenticated report URLs (no external services)."""

from urllib.parse import parse_qsl, quote, urlsplit

import pytest
from botocore.exceptions import ClientError
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from tdi_portal import locust_reports, s3_reports, tdi_portal as portal
from tdi_portal.auth import UserState
from tdi_portal.nav import NavState, legacy_destination
from tdi_portal.roles import Role


@pytest.mark.parametrize("component,path,loader", [
    (portal.overview_page, "/overview", portal.ReportsState.load_page),
    (portal.onboarding_page, "/onboarding", [portal.OnboardingState.load_from_link, portal.TroubleshootState.load_allowance]),
    (portal.dashboard_page, "/dashboard", portal.ReportsState.load_page),
    (portal.reports_page, "/reports", portal.ReportsState.load_page),
    (portal.metrics_page, "/metrics", portal.MetricsState.load_page),
    (portal.performance_page, "/performance", [portal.PerformanceState.load_if_needed,
                                               portal.PerformanceState.open_default_runner,
                                               portal.PerformanceState.open_linked_run]),
    (portal.gitops_page, "/gitops", portal.ActionsState.load_if_needed),
    (portal.accessibility_page, "/accessibility", portal.AxeState.load_if_needed),
    (portal.access_page, "/access", portal.AccessState.load),
])
def test_each_page_has_its_own_route_and_auth_first(component, path, loader):
    page = next(p for p in portal.app._unevaluated_pages.values() if p.component is component)
    assert "/" + page.route.strip("/") == path
    assert page.on_load == [UserState.load_user, *(loader if isinstance(loader, list) else [loader])]


def test_root_only_redirects_instead_of_loading_unrelated_data():
    page = next(p for p in portal.app._unevaluated_pages.values() if p.component is portal.index)
    assert page.on_load is NavState.open_from_link


def test_old_actions_and_workflows_pages_only_redirect_to_gitops():
    moved = {p.route.strip("/"): p for p in portal.app._unevaluated_pages.values() if p.component is portal.moved_page}
    assert set(moved) == {"actions", "workflows"}
    assert all(p.on_load is NavState.open_moved for p in moved.values())


def test_legacy_redirect_preserves_query_pairs_and_fragment_without_the_tab():
    target = legacy_destination(
        "https://portal.example/?tab=actions&project=external_cs&days=30&branch=all&tag=a%26b&tag=c&empty=#ga-workflows"
    )
    parts = urlsplit(target)
    assert parts.path == "/gitops" and not parts.netloc
    assert parse_qsl(parts.query, keep_blank_values=True) == [
        ("project", "external_cs"), ("days", "30"), ("branch", "all"),
        ("tag", "a&b"), ("tag", "c"), ("empty", ""),
    ]
    assert parts.fragment == "ga-workflows"
    assert legacy_destination("/") == "/overview"


@pytest.fixture
def client():
    # Exercise real report route matching, with a stand-in for the frontend
    # mount: no report leaf may consume the independent /reports UI route.
    routes = [route for route in portal.api.routes if isinstance(route, Route)]
    # The exported page is served at /reports/ (the slashless URL redirects to it).
    routes.append(Route("/reports/", lambda request: PlainTextResponse("Reports UI")))
    with TestClient(Starlette(routes=routes), follow_redirects=False) as client:
        yield client


@pytest.fixture
def claims(monkeypatch):
    identity = {"email": "viewer@okta.com", "groups": []}
    monkeypatch.setattr(portal, "request_claims", lambda headers: identity)
    return identity


@pytest.fixture
def grants(monkeypatch):
    allowed = {"okta_one"}
    monkeypatch.setattr(portal, "can_see_project", lambda claims, project: project in allowed)
    return allowed


def test_reports_page_is_not_shadowed_by_report_endpoints(client):
    redirect = client.get("/reports")
    assert redirect.status_code == 307 and redirect.headers["location"] == "/reports/"
    response = client.get("/reports/")
    assert response.status_code == 200 and response.text == "Reports UI"


@pytest.mark.parametrize("url", ["/reports/axescan_42.html", "/api/axe-report/42",
                                "/reports/ci/okta_one/dev/smoke/run/report.html",
                                "/api/report?key=okta_one/dev/smoke/run/report.html",
                                "/reports/performance/okta_one/run-1.html"])
def test_report_endpoints_require_http_identity_not_a_ui_session(client, claims, monkeypatch, url):
    claims.clear()
    monkeypatch.setattr(s3_reports, "report_url", lambda *args: pytest.fail("must not sign"))
    monkeypatch.setattr(locust_reports, "report_url", lambda *args: pytest.fail("must not sign"))
    monkeypatch.setattr(portal.axe_store, "get_scan", lambda *args: pytest.fail("must not read"))
    assert client.get(url).status_code == 401


@pytest.mark.parametrize("legacy", [False, True])
def test_ci_route_preserves_encoded_key_and_rechecks_access(client, claims, grants, monkeypatch, legacy):
    key = "okta_one/dev/smoke/run 1/report +#?.html"
    signed = []
    monkeypatch.setattr(s3_reports, "report_url", lambda value: signed.append(value) or "https://s3.example/fresh")
    url = "/api/report?key=" + quote(key, safe="") if legacy else s3_reports.report_link(key)
    response = client.get(url)
    assert response.status_code == 302
    assert response.headers["location"] == "https://s3.example/fresh"
    assert response.headers["cache-control"] == "private, no-store"
    assert signed == [key]
    grants.clear()
    assert client.get(url).status_code == 404
    assert signed == [key]


@pytest.mark.parametrize("key", ["other.txt", "okta_one/dev/smoke/run/", "okta_one//smoke/run/report.html",
                                "okta_one/../smoke/run/report.html", "okta_one/dev/smoke/run/a\\b.html",
                                "okta_one/dev/smoke/run/a\x00.html"])
def test_ci_key_validation_rejects_malformed_paths(key):
    assert not s3_reports.is_report_key(key)


def test_performance_links_recheck_access_each_time(client, claims, grants, monkeypatch):
    calls = []

    def read(project, run_id):
        calls.append((project, run_id))
        return "<html>report</html>"

    monkeypatch.setattr(locust_reports, "report_html", read)
    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "configured-only"})
    url = locust_reports.report_link("okta_one", "run +#?")
    first, second = client.get(url), client.get(url)
    assert first.status_code == second.status_code == 200
    assert first.text == "<html>report</html>"
    assert first.headers["cache-control"] == "private, no-store"
    assert "default-src 'none'" in first.headers["content-security-policy"]
    assert calls == [("okta_one", "run +#?")] * 2
    grants.clear()  # access revoked: the same link now looks like a missing report
    assert client.get(url).status_code == 404
    assert len(calls) == 2


@pytest.mark.parametrize("url", ["/reports/performance/unknown/run-1.html",
                                "/reports/performance/okta_one/..run.html",
                                "/reports/performance/okta_one/a%5Cb.html",
                                "/reports/performance/okta_one/run%00.html"])
def test_performance_endpoint_rejects_unconfigured_or_malformed_reports(client, claims, grants, monkeypatch, url):
    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "configured-only"})
    monkeypatch.setattr(locust_reports, "report_url", lambda *args: pytest.fail("must not sign"))
    assert client.get(url).status_code == 404


def test_performance_signer_uses_only_the_configured_bucket(monkeypatch):
    calls = []

    class S3:
        def generate_presigned_url(self, operation, Params, ExpiresIn):
            calls.append((operation, Params, ExpiresIn))
            return "https://s3.example/signed"

    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "configured-bucket"})
    monkeypatch.setattr(locust_reports, "_client", S3)
    assert locust_reports.report_url("okta_one", "run-1") == "https://s3.example/signed"
    assert calls == [("get_object", {"Bucket": "configured-bucket", "Key": "test-results/run-1/report.html"}, 3600)]


@pytest.mark.parametrize("url", ["/reports/axescan_42.html", "/api/axe-report/42"])
def test_axe_report_alias_preserves_security_headers(client, claims, monkeypatch, url):
    claims["groups"] = [Role.ADMIN.group]
    scan = {"email": "author@okta.com", "project": "okta_one", "result": {}}
    monkeypatch.setattr(portal.axe_store, "get_scan", lambda scan_id: scan if scan_id == 42 else None)
    monkeypatch.setattr(portal, "report_meta", lambda scan: {})
    monkeypatch.setattr(portal.axe_scan, "report_html", lambda result, meta: "<h1>Saved scan</h1>")
    response = client.get(url)
    assert response.status_code == 200 and response.text == "<h1>Saved scan</h1>"
    assert response.headers["content-type"].startswith("text/html")
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"


@pytest.mark.parametrize("scan_id", ["0", "-1", "bad", "²", "9" * 100])
def test_axe_route_rejects_bad_ids_before_database_lookup(client, claims, monkeypatch, scan_id):
    monkeypatch.setattr(portal.axe_store, "get_scan", lambda *args: pytest.fail("must not read"))
    assert client.get(f"/reports/axescan_{quote(scan_id)}.html").status_code == 404


@pytest.mark.parametrize("missing", [False, True])
def test_axe_missing_and_forbidden_reports_are_indistinguishable(client, claims, monkeypatch, missing):
    scan = None if missing else {"email": "author@okta.com", "project": "custom", "result": {}}
    monkeypatch.setattr(portal.axe_store, "get_scan", lambda scan_id: scan)
    monkeypatch.setattr(portal.db, "get_grants", lambda email: ([], []))
    response = client.get("/reports/axescan_42.html")
    assert response.status_code == 404 and response.text == "No such report"


@pytest.mark.parametrize("url,module", [("/reports/ci/okta_one/dev/smoke/run/report.html", s3_reports),
                                      ("/reports/performance/okta_one/run-1.html", locust_reports)])
def test_signing_failure_returns_a_controlled_error(client, claims, grants, monkeypatch, url, module):
    def fail(*args):
        raise ClientError({"Error": {"Code": "AccessDenied", "Message": "not available"}}, "GetObject")

    monkeypatch.setattr(module, "report_url", fail)
    assert client.get(url).status_code == 502
