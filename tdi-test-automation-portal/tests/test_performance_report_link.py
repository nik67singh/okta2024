"""The permanent /reports/performance/... link: checks access, then signs a fresh S3 URL."""

import json

import pytest
from botocore.exceptions import ClientError
from starlette.testclient import TestClient

from tdi_portal import locust_reports, tdi_portal as portal


@pytest.fixture
def client():
    with TestClient(portal.api, follow_redirects=False) as client:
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
    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "configured-only"})
    return allowed


def test_signed_out_request_is_401_and_never_signs(client, claims, grants, monkeypatch):
    claims.clear()
    monkeypatch.setattr(locust_reports, "report_url", lambda *args: pytest.fail("must not sign"))
    assert client.get("/reports/performance/okta_one/run-1.html").status_code == 401


def test_each_visit_checks_access_and_rereads_the_report(client, claims, grants, monkeypatch):
    calls = []

    def read(project, run_id):
        calls.append((project, run_id))
        return "<html>report</html>"

    monkeypatch.setattr(locust_reports, "report_html", read)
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
def test_unconfigured_project_or_malformed_run_is_404(client, claims, grants, monkeypatch, url):
    monkeypatch.setattr(locust_reports, "report_url", lambda *args: pytest.fail("must not sign"))
    assert client.get(url).status_code == 404


def test_signing_failure_is_a_controlled_502(client, claims, grants, monkeypatch):
    def fail(*args):
        raise ClientError({"Error": {"Code": "AccessDenied", "Message": "not available"}}, "GetObject")

    monkeypatch.setattr(locust_reports, "report_url", fail)
    assert client.get("/reports/performance/okta_one/run-1.html").status_code == 502


def test_signer_uses_only_the_configured_bucket(monkeypatch):
    calls = []

    class S3:
        def generate_presigned_url(self, operation, Params, ExpiresIn):
            calls.append((operation, Params, ExpiresIn))
            return "https://s3.example/signed"

    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "configured-bucket"})
    monkeypatch.setattr(locust_reports, "_client", S3)
    assert locust_reports.report_url("okta_one", "run-1") == "https://s3.example/signed"
    assert calls == [("get_object", {"Bucket": "configured-bucket", "Key": "test-results/run-1/report.html"}, 3600)]


REPORT = ('<a href="http://okta-one.tdi-locust.atko.ai/history/run-1" target="_blank" rel="noopener noreferrer">'
          'View in History ↗</a><a href="/history/run-1/logs" target="_blank" rel="noopener noreferrer">View Logs ↗</a>'
          '<a href="https://grafana.example/d/x" target="_blank" rel="noopener noreferrer">View Grafana Dashboard ↗</a>')


class FakeBody:
    def __init__(self, data):
        self.data = data

    def read(self, limit=None):
        return self.data if limit is None else self.data[:limit]


def s3_with(monkeypatch, objects):
    class S3:
        def get_object(self, Bucket, Key):
            if Key not in objects:
                raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "missing"}}, "GetObject")
            return {"Body": FakeBody(objects[Key]), "ContentLength": len(objects[Key])}
    monkeypatch.setattr(locust_reports, "_client", S3)


def test_report_links_point_to_the_portal_and_other_links_are_kept(monkeypatch):
    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "b"})
    s3_with(monkeypatch, {"test-results/run-1/report.html": REPORT.encode()})
    html = locust_reports.report_html("okta_one", "run-1")
    assert 'href="/reports/performance/okta_one/run-1/history"' in html and ">View in History ↗<" in html
    assert 'href="/reports/performance/okta_one/run-1/logs"' in html and ">View Logs ↗<" in html
    assert "tdi-locust.atko.ai" not in html and 'href="/history/' not in html
    assert 'href="https://grafana.example/d/x"' in html


def test_oversized_report_is_refused(monkeypatch):
    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "b"})
    s3_with(monkeypatch, {"test-results/run-1/report.html": b"x" * (locust_reports.MAX_REPORT_BYTES + 1)})
    with pytest.raises(ValueError):
        locust_reports.report_html("okta_one", "run-1")


def test_served_report_has_strict_headers(client, claims, grants, monkeypatch):
    monkeypatch.setattr(locust_reports, "report_html", lambda project, run_id: "<p>ok</p>")
    response = client.get(locust_reports.report_link("okta_one", "run-1"))
    assert response.status_code == 200
    assert "script-src" not in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_missing_report_is_404_not_502(client, claims, grants, monkeypatch):
    def missing(project, run_id):
        raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "missing"}}, "GetObject")
    monkeypatch.setattr(locust_reports, "report_html", missing)
    assert client.get(locust_reports.report_link("okta_one", "run-1")).status_code == 404


LOGS = (b'{"app": ["ignored"], "master": ["[2026-10-28 10:00:01,000] h/WARNING/q: CREATE FAIL [401] <b>x</b>"],'
        b' "workers": {"w1": ["[2026-10-28 10:00:00,000] h/INFO/q: RESPONSE [200]"]}}')


def test_logs_page_checks_access_escapes_and_orders_lines(client, claims, grants, monkeypatch):
    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "b"})
    s3_with(monkeypatch, {"test-results/run-1/logs.json": LOGS})
    url = locust_reports.logs_link("okta_one", "run-1")
    response = client.get(url)
    assert response.status_code == 200 and "default-src 'none'" in response.headers["content-security-policy"]
    body = response.text
    assert body.index("RESPONSE [200]") < body.index("CREATE FAIL [401]")  # oldest first
    assert "&lt;b&gt;x&lt;/b&gt;" in body and "<b>x</b>" not in body
    assert 'class="WARNING"' in body and "ignored" not in body
    assert 'href="/reports/performance/okta_one/run-1/history"' in body
    grants.clear()
    assert client.get(url).status_code == 404


def test_logs_page_signed_out_is_401(client, claims, grants, monkeypatch):
    claims.clear()
    assert client.get(locust_reports.logs_link("okta_one", "run-1")).status_code == 401


def test_logs_page_for_run_without_logs_is_404(client, claims, grants, monkeypatch):
    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "b"})
    s3_with(monkeypatch, {})
    assert client.get(locust_reports.logs_link("okta_one", "run-1")).status_code == 404


@pytest.mark.parametrize("url", ["/reports/performance/okta_one/..%2Frun/logs", "/reports/performance/unknown/run-1/logs"])
def test_logs_page_rejects_bad_targets(client, claims, grants, monkeypatch, url):
    monkeypatch.setattr(locust_reports, "run_logs", lambda *a: pytest.fail("must not read"))
    assert client.get(url).status_code == 404


RECORD = {"run_id": "run-1", "timestamp": "2026-10-28T06:54:11", "host": "https://one.dev.example/api",
          "endpoints": {"thread": "/t"}, "one_shot": False, "auth_method": "cookie", "mode": "stress",
          "results": [{"stage": 1, "label": "</script><script>alert(1)</script>", "type": "hold", "chartable": True}],
          "total_sent": 5, "total_ok": 5, "total_failures": 0, "status_breakdown_by_endpoint": [],
          "history_url": "http://okta-one.tdi-locust.atko.ai/history/run-1", "logs_url": "/history/run-1/logs"}


def test_report_history_link_opens_the_runs_own_page(monkeypatch):
    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "b"})
    s3_with(monkeypatch, {"test-results/run-1/report.html": REPORT.encode()})
    assert 'href="/reports/performance/okta_one/run-1/history"' in locust_reports.report_html("okta_one", "run-1")


def test_run_page_embeds_the_record_safely_with_portal_links(client, claims, grants, monkeypatch):
    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "b"})
    s3_with(monkeypatch, {"test-results/run-1/results.json": json.dumps(RECORD).encode(),
                          "test-results/run-1/report.html": REPORT.encode()})
    response = client.get("/reports/performance/okta_one/run-1/history")
    assert response.status_code == 200
    body = response.text
    # A hostile label can't close the data tag or run.
    assert "</script><script>alert(1)" not in body and "\\u003c/script\\u003e" in body
    # The record's runner URLs are dropped; the page links stay on the portal.
    assert "tdi-locust.atko.ai" not in body and "/history/run-1/logs" not in body
    assert 'href="/reports/performance/okta_one/run-1.html"' in body
    assert 'href="/reports/performance/okta_one/run-1/logs"' in body
    assert 'href="https://grafana.example/d/x"' in body
    csp = response.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    assert '<script src="/locust/run_page.js">' in body


def test_run_page_checks_access(client, claims, grants, monkeypatch):
    monkeypatch.setattr(locust_reports, "run_record", lambda *a: pytest.fail("must not read"))
    grants.clear()
    assert client.get("/reports/performance/okta_one/run-1/history").status_code == 404
    claims.clear()
    assert client.get("/reports/performance/okta_one/run-1/history").status_code == 401


def test_run_page_for_missing_run_is_404(client, claims, grants, monkeypatch):
    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "b"})
    s3_with(monkeypatch, {})
    assert client.get("/reports/performance/okta_one/run-1/history").status_code == 404


def test_run_page_without_report_shows_dashboards_as_na(client, claims, grants, monkeypatch):
    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "b"})
    s3_with(monkeypatch, {"test-results/run-1/results.json": json.dumps(RECORD).encode()})
    body = client.get("/reports/performance/okta_one/run-1/history").text
    assert body.count(">N/A<") == 2


def test_run_page_script_has_no_inline_handlers_and_escapes_record_values():
    from pathlib import Path
    js = (Path(__file__).parents[1] / "assets/locust/run_page.js").read_text()
    assert "onclick=" not in js and "eval(" not in js and "new Function" not in js
    assert "const esc" in js and "esc(s.label)" in js and "esc(name)" in js and "esc(row.label)" in js


# ---- Copilot review: log ordering and in-flight counts ----

def test_log_lines_sort_by_full_timestamp_across_master_and_workers(monkeypatch):
    data = (b'{"master": ["[2026-10-28 10:00:00,900] h/INFO/q: master later"],'
            b' "workers": {"w1": ["[2026-10-28 10:00:00,100] h/INFO/q: worker earlier"]}}')
    monkeypatch.setattr(locust_reports, "buckets", lambda: {"okta_one": "b"})
    s3_with(monkeypatch, {"test-results/run-1/logs.json": data})
    lines = locust_reports.run_logs("okta_one", "run-1")
    assert [row["text"].split(": ")[-1] for row in lines] == ["worker earlier", "master later"]
    assert lines[0]["time"] == "2026-10-28 10:00:00,100"


def test_run_page_counts_in_flight_requests_as_data():
    from pathlib import Path
    js = (Path(__file__).parents[1] / "assets/locust/run_page.js").read_text()
    assert "num(s.in_progress) > 0" in js and "num(e.in_progress) > 0" in js
