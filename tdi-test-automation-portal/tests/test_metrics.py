"""Metrics tab: the Grafana Cloud client (grafana.py) and the page state (no network)."""

import asyncio
import io
import json
import urllib.error

import pytest

from tdi_portal import grafana
from tdi_portal.pages import metrics
from tdi_portal.pages.metrics import MetricsState
from tests.test_dashboard_coverage_and_analysis import FakeUser, as_user


@pytest.fixture(autouse=True)
def grafana_env(monkeypatch):
    monkeypatch.setenv("TDI_GRAFANA_SECRET_ARN", "arn:aws:secretsmanager:us-west-2:1:secret:grafana-x")
    monkeypatch.setattr(grafana, "_credentials", {
        "prometheus_url": "https://prom.example.grafana.net/api/prom/", "user": "123", "token": "glc_secret"})


def matrix(name, *values, by="container"):
    return {"metric": {by: name}, "values": [[ts, str(v)] for ts, v in values]}


def vector(name, value, by="container"):
    return {"metric": {by: name}, "value": [1000, str(value)]}


# ---- grafana.py ----

def test_not_configured_without_the_secret(monkeypatch):
    assert grafana.is_configured()
    monkeypatch.delenv("TDI_GRAFANA_SECRET_ARN")
    assert not grafana.is_configured()


def test_each_query_selects_the_projects_namespace_on_the_envs_cluster_by_its_label():
    q = grafana.queries("cluster-a", "okta-one", 60, 3600)
    assert set(q) == set(grafana.BY) and set(grafana.RANGED) <= set(q)
    for key, query in q.items():
        by = grafana.BY[key]
        assert f"by ({by}" in query
        if by == "container":
            assert 'cluster="cluster-a",namespace="okta-one",container!="",container!="POD"' in query
        elif by == "destination_workload":
            # Counted once, at the receiving sidecar; Istio has its own namespace label.
            assert 'cluster="cluster-a",reporter="destination",destination_workload_namespace="okta-one"' in query
        else:  # HPA series have no container label, so a container filter would drop them all
            assert '{cluster="cluster-a",namespace="okta-one"}' in query and "container" not in query


def test_rates_use_at_least_five_minutes_and_restarts_cover_the_whole_range():
    q = grafana.queries("c", "n", 60, 6 * 3600)
    assert "[300s]" in q["cpu"] and "[300s]" in q["requests"]
    assert "[3600s]" in grafana.queries("c", "n", 3600, 7 * 86400)["cpu"]
    assert "increase(kube_pod_container_status_restarts_total" in q["restarts"] and "[21600s]" in q["restarts"]
    for key, resource in (("cpu_request", "cpu"), ("memory_limit", "memory")):
        assert f'resource="{resource}"' in q[key]
        assert 'kube_pod_status_phase{cluster="c",namespace="n",phase="Running"} == 1' in q[key]


def test_traffic_and_throttling_queries():
    q = grafana.queries("c", "n", 60, 3600)
    assert 'response_code=~"5.."' in q["errors"]
    # Without the fallback a service with no 5xx at all would have no line instead of 0%.
    assert " or sum by (destination_workload) (rate(istio_requests_total{" in q["errors"] and ") * 0) / " in q["errors"]
    for key, quantile in (("p50", "0.5"), ("latency", "0.95"), ("p99", "0.99")):
        assert q[key].startswith(f"histogram_quantile({quantile}, sum by (destination_workload, le) ")
    assert "container_cpu_cfs_throttled_periods_total" in q["throttling"]
    assert " / sum by (container) (rate(container_cpu_cfs_periods_total" in q["throttling"]
    assert 'reason="OOMKilled"' in q["oom_pods"]


def test_chart_merges_lines_by_time_and_keeps_names_out_of_the_data_keys():
    result = [matrix("web", (120, 0.5), (60, 0.25)), matrix("api", (60, 2), (180, 1))]
    chart = grafana.chart(result, 3600)
    assert chart["series"] == [{"key": "s0", "name": "api"}, {"key": "s1", "name": "web"}]  # highest peak first
    assert chart["rows"] == [
        {"when": "00:01", "s0": 2.0, "s1": 0.25},
        {"when": "00:02", "s1": 0.5},
        {"when": "00:03", "s0": 1.0},
    ]
    assert chart["hidden"] == 0


def test_chart_draws_only_the_busiest_services_and_skips_non_finite_samples():
    result = [matrix(f"svc{i}", (60, i)) for i in range(grafana.MAX_LINES + 2)]
    result.append({"metric": {"container": "empty"}, "values": [[60, "NaN"], [120, "+Inf"]]})
    chart = grafana.chart(result, 3600)
    assert [s["name"] for s in chart["series"]] == [f"svc{i}" for i in range(7, 1, -1)]
    assert chart["hidden"] == 2


def test_chart_scales_values_and_labels_long_ranges_with_the_date():
    chart = grafana.chart([matrix("api", (86400 * 3, 512 * grafana.MIB))], 7 * 86400, 1 / grafana.MIB)
    assert chart["rows"] == [{"when": "Jan 04 00:00", "s0": 512.0}]


def test_chart_names_lines_by_the_given_label():
    chart = grafana.chart([matrix("okta-one-api", (60, 3), by="destination_workload")], 3600, by="destination_workload")
    assert chart["series"] == [{"key": "s0", "name": "okta-one-api"}]


def test_get_sends_basic_auth_and_returns_the_result(monkeypatch):
    sent = {}

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout):
        sent["url"], sent["auth"] = req.full_url, req.get_header("Authorization")
        return Response(json.dumps({"status": "success", "data": {"result": [vector("api", 1)]}}).encode())

    monkeypatch.setattr(grafana.urllib.request, "urlopen", urlopen)
    assert grafana._get("/api/v1/query", {"query": "up", "time": 5}) == [vector("api", 1)]
    assert sent["url"] == "https://prom.example.grafana.net/api/prom/api/v1/query?query=up&time=5"
    assert sent["auth"] == "Basic MTIzOmdsY19zZWNyZXQ="  # base64 of "123:glc_secret"


def test_http_errors_become_grafana_errors_without_the_token(monkeypatch):
    def urlopen(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b"invalid token"))

    monkeypatch.setattr(grafana.urllib.request, "urlopen", urlopen)
    with pytest.raises(grafana.GrafanaError) as e:
        grafana._get("/api/v1/query", {"query": "up"})
    assert str(e.value) == "Grafana API 401: invalid token" and "glc_secret" not in str(e.value)


def test_a_failed_query_status_is_an_error(monkeypatch):
    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(grafana.urllib.request, "urlopen", lambda req, timeout: Response(
        json.dumps({"status": "error", "error": "parse error"}).encode()))
    with pytest.raises(grafana.GrafanaError, match="parse error"):
        grafana._get("/api/v1/query", {"query": "up("})


def test_project_metrics_pairs_latest_values_per_service(monkeypatch):
    calls = []
    wl, hpa = {"by": "destination_workload"}, {"by": "horizontalpodautoscaler"}
    replies = {  # a distinctive piece of each query -> what Grafana returns for it
        "container_cpu_usage_seconds_total": [matrix("api", (60, 0.1), (120, 0.25)), matrix("worker", (60, 0.5))],
        "container_memory_working_set_bytes": [matrix("api", (120, 256 * grafana.MIB))],
        "cfs_throttled": [matrix("api", (120, 12.5))],
        'resource="cpu"': [vector("api", 0.5)],
        'resource="memory"': [vector("api", 512 * grafana.MIB)],
        "restarts_total": [vector("api", 2.0), vector("worker", 0)],
        "OOMKilled": [vector("api", 1)],
        "histogram_quantile(0.5,": [vector("svc-api", 40, **wl)],
        "histogram_quantile(0.95,": [matrix("svc-api", (120, 180), **wl)],
        "histogram_quantile(0.99,": [vector("svc-api", 900, **wl)],
        "100 * (sum by (destination_workload)": [matrix("svc-api", (120, 0.5), **wl)],
        "sum by (destination_workload) (rate(istio_requests_total": [matrix("svc-api", (120, 4.2), **wl)],
        "status_current_replicas": [matrix("api-hpa", (120, 5), **hpa)],
        "spec_min_replicas": [vector("api-hpa", 2, **hpa)],
        "spec_max_replicas": [vector("api-hpa", 5, **hpa)],
    }

    def get(path, params):
        calls.append((path, params))
        return next(reply for marker, reply in replies.items() if marker in params["query"])

    monkeypatch.setattr(grafana, "_get", get)
    monkeypatch.setattr(grafana.time, "time", lambda: 7259.0)
    data = grafana.project_metrics("okta_one_udp", "uat", "1h")
    assert len(calls) == len(grafana.BY)
    assert all('cluster="platform-pipeline-eks-cluster-uat"' in p["query"] and "udp-rag" in p["query"] for _, p in calls)
    ranged = {p["query"] for path, p in calls if path == "/api/v1/query_range"}
    q = grafana.queries("platform-pipeline-eks-cluster-uat", "udp-rag", 60, 3600)
    assert ranged == {q[name] for name in grafana.RANGED}
    assert all((p["start"], p["end"], p["step"]) == (3600, 7200, 60)  # end aligned to the step
               for path, p in calls if path == "/api/v1/query_range")
    assert all(p == {"query": p["query"], "time": 7200} for path, p in calls if path == "/api/v1/query")
    assert data["usage"] == [
        {"service": "api", "cpu": 0.25, "cpu_request": 0.5, "memory": 256.0, "memory_limit": 512.0,
         "throttled": 12.5, "restarts": 2.0, "oom_pods": 1.0},
        {"service": "worker", "cpu": 0.5, "cpu_request": None, "memory": None, "memory_limit": None,
         "throttled": None, "restarts": 0.0, "oom_pods": 0},
    ]
    assert data["traffic"] == [{"service": "svc-api", "rps": 4.2, "errors": 0.5, "p50": 40.0, "p95": 180.0, "p99": 900.0}]
    assert data["scaling"] == [{"name": "api-hpa", "current": 5.0, "min": 2.0, "max": 5.0}]
    assert data["memory"]["rows"] == [{"when": "00:02", "s0": 256.0}]
    assert data["replicas"]["series"] == [{"key": "s0", "name": "api-hpa"}]


def test_one_failed_query_fails_the_load(monkeypatch):
    def get(path, params):
        if "istio_requests_total" in params["query"]:
            raise grafana.GrafanaError("Grafana API 422: bad query")
        return []

    monkeypatch.setattr(grafana, "_get", get)
    with pytest.raises(grafana.GrafanaError, match="422"):
        grafana.project_metrics("okta_one", "prod", "6h")


def test_unknown_project_env_or_range_is_rejected():
    for args in (("external_cs", "prod", "6h"), ("okta_one", "qa", "6h"), ("okta_one", "prod", "1y")):
        with pytest.raises(KeyError):
            grafana.project_metrics(*args)


# ---- page helpers ----

def test_a_service_keeps_its_colour_across_charts():
    taken = {}
    cpu = metrics._colored([{"key": "s0", "name": "api"}, {"key": "s1", "name": "web"}], taken)
    memory = metrics._colored([{"key": "s0", "name": "db"}, {"key": "s1", "name": "web"}], taken)
    assert [s["color"] for s in cpu] == metrics.PALETTE[:2]
    assert memory[1]["color"] == cpu[1]["color"] and memory[0]["color"] != cpu[1]["color"]
    assert len({s["color"] for s in memory}) == 2


USAGE = {"service": "api", "cpu": 0.1234, "cpu_request": 0.5, "memory": 300.4, "memory_limit": None,
         "throttled": None, "restarts": 3.0, "oom_pods": 1.0}


def test_usage_rows_show_dashes_for_what_isnt_set():
    assert metrics._usage_row(USAGE) == {
        "service": "api", "cpu": "0.123", "cpu_request": "0.500", "cpu_pct": "25%", "throttled": "—",
        "memory": "300", "memory_limit": "—", "memory_pct": "—", "restarts": "3", "oom_pods": "1"}
    row = metrics._usage_row({**USAGE, "cpu_request": 0.0, "throttled": 41.6, "restarts": None, "oom_pods": 0})
    assert (row["cpu_pct"], row["throttled"], row["restarts"], row["oom_pods"]) == ("—", "42%", "—", "0")


def test_traffic_rows_show_rates_and_milliseconds():
    assert metrics._traffic_row({"service": "api", "rps": 4.256, "errors": 0.04, "p50": 40.2, "p95": None,
                                 "p99": 912.7}) == {
        "service": "api", "rps": "4.26", "errors": "0.0%", "p50": "40 ms", "p95": "—", "p99": "913 ms"}


@pytest.mark.parametrize("current,top,headroom", [(3.0, 5.0, "2 more"), (5.0, 5.0, "At max"), (None, 5.0, "—"),
                                                  (2.0, None, "—")])
def test_scaling_rows_say_how_far_from_the_maximum(current, top, headroom):
    row = metrics._scaling_row({"name": "api-hpa", "current": current, "min": 2.0, "max": top})
    assert row["headroom"] == headroom and row["min"] == "2"


# ---- state ----

@pytest.fixture
def state():
    return MetricsState(_reflex_internal_init=True)


@pytest.fixture
def load_context(monkeypatch):
    # The handler normally gets its async context from Reflex's state manager.
    async def enter(self):
        return self

    async def leave(self, *args):
        return False

    monkeypatch.setattr(MetricsState, "__aenter__", enter)
    monkeypatch.setattr(MetricsState, "__aexit__", leave)


def run(handler, state, *args):
    return asyncio.run(MetricsState.event_handlers[handler].fn(state, *args))


DATA = {
    **{name: {"rows": [], "series": [], "hidden": 0} for name in metrics.CHARTS},
    "cpu": {"rows": [{"when": "00:01", "s0": 0.2}], "series": [{"key": "s0", "name": "api"}], "hidden": 0},
    "memory": {"rows": [{"when": "00:01", "s0": 300.0}], "series": [{"key": "s0", "name": "api"}], "hidden": 1},
    "usage": [{**USAGE, "cpu": 0.2, "cpu_request": 0.4, "memory": 300.0, "memory_limit": 600.0}],
    "traffic": [{"service": "api", "rps": 1.0, "errors": 0.0, "p50": 10.0, "p95": 20.0, "p99": 30.0}],
    "scaling": [{"name": "api-hpa", "current": 5.0, "min": 2.0, "max": 5.0}],
}


@pytest.mark.parametrize("user,allowed", [
    (FakeUser(teams=("okta_one_studio",)), ["okta_one_studio"]),
    (FakeUser(admin=True), ["okta_one", "okta_one_studio", "okta_one_udp"]),
    (FakeUser(teams=("external_cs",)), []),  # no metrics for External CS yet
    (FakeUser(email=""), []),
])
def test_projects_are_scoped_to_the_users_teams(state, monkeypatch, user, allowed):
    as_user(state, monkeypatch, user)
    followup = run("load_page", state)
    assert state.allowed_projects == allowed and state.no_access is (not allowed)
    assert state.project == (allowed[0] if allowed else "") and state.signed_in is bool(user.email)
    assert (followup is not None) is bool(allowed)
    assert user.refreshed == 1  # grants re-read from the database, not the session


def test_nothing_is_fetched_when_grafana_isnt_configured(state, monkeypatch, load_context):
    monkeypatch.delenv("TDI_GRAFANA_SECRET_ARN")
    monkeypatch.setattr(grafana, "project_metrics", lambda *a, **k: pytest.fail("fetched without a secret"))
    as_user(state, monkeypatch, FakeUser(admin=True))
    assert run("load_page", state) is None and state.configured is False
    assert run("load", state) is None and state.loading is False


def test_a_project_the_user_cant_see_cant_be_selected(state, monkeypatch):
    as_user(state, monkeypatch, FakeUser(teams=("okta_one",)))
    run("load_page", state)
    assert run("set_project", state, "okta_one_udp") is None and state.project == "okta_one"
    assert run("set_env", state, "qa") is None and state.env == "prod"
    assert run("set_range", state, "1y") is None and state.range_key == "6h"


def test_load_shows_the_selected_projects_metrics(state, monkeypatch, load_context):
    asked = []
    monkeypatch.setattr(grafana, "project_metrics", lambda *a, **k: asked.append((*a, k)) or DATA)
    as_user(state, monkeypatch, FakeUser(teams=("okta_one",)))
    run("load_page", state)
    run("set_env", state, "dev")
    assert run("load", state) is None
    assert asked == [("okta_one", "dev", "6h", {"end": None})] and state.loaded and not state.loading and state.error == ""
    assert state.chart_series["cpu"] == [{"key": "s0", "name": "api", "color": metrics.PALETTE[0]}]
    assert state.chart_hidden["memory"] == 1 and state.usage_rows[0]["memory_pct"] == "50%"
    assert state.traffic_rows[0]["p95"] == "20 ms" and state.scaling_rows[0]["headroom"] == "At max"
    assert set(state.chart_rows) == set(metrics.CHARTS)  # every chart key stays present for the page


def test_a_failed_load_says_why_and_can_be_retried(state, monkeypatch, load_context):
    def fail(*a, **k):
        raise grafana.GrafanaError("Grafana API 401: invalid token")

    monkeypatch.setattr(grafana, "project_metrics", fail)
    as_user(state, monkeypatch, FakeUser(admin=True))
    run("load_page", state)
    run("load", state)
    assert state.error == "Grafana API 401: invalid token" and not state.loading and not state.loaded

    def secret_unreadable(*a, **k):
        raise RuntimeError("no secret")

    monkeypatch.setattr(grafana, "project_metrics", secret_unreadable)
    run("load", state)
    assert state.error == "Couldn't load metrics: RuntimeError" and not state.loading


def test_a_result_for_an_old_selection_is_dropped_and_reloaded(state, monkeypatch, load_context):
    as_user(state, monkeypatch, FakeUser(admin=True))
    run("load_page", state)

    def fetch(*a, **k):
        state.range_key = "24h"  # the user picks another range while this one is fetched
        return DATA

    monkeypatch.setattr(grafana, "project_metrics", fetch)
    followup = run("load", state)
    assert followup is MetricsState.event_handlers["load"]
    assert not state.loaded and state.chart_rows["cpu"] == [] and not state.loading


def test_losing_access_clears_the_shown_metrics(state, monkeypatch, load_context):
    user = FakeUser(teams=("okta_one", "udp"))  # team keys: UDP's team owns okta_one_udp
    as_user(state, monkeypatch, user)
    monkeypatch.setattr(grafana, "project_metrics", lambda *a, **k: DATA)
    run("load_page", state)
    run("load", state)
    assert state.project == "okta_one" and state.loaded
    user.teams = {"udp"}  # an admin removed the Okta One team on the Access tab
    run("set_range", state, "6h")  # any handler re-checks access, even one that changes nothing
    assert state.project == "okta_one_udp" and not state.loaded and state.usage_rows == []
    assert state.traffic_rows == [] and state.chart_series == {name: [] for name in metrics.CHARTS}


# ---- time controls, tabs and Grafana links ----

def test_quick_ranges_match_grafanas_and_keep_charts_readable():
    keys = [key for key, _, _, _ in grafana.RANGES]
    assert keys == ["5m", "15m", "30m", "1h", "3h", "6h", "12h", "24h", "2d", "7d"]
    for _, _, seconds, step in grafana.RANGES:
        assert step >= 60 and seconds // step <= 180  # no finer than the scrapes, at most 180 points


def test_a_window_moved_back_ends_where_asked(monkeypatch):
    asked = []
    monkeypatch.setattr(grafana, "_get", lambda path, params: asked.append(params) or [])
    grafana.project_metrics("okta_one", "uat", "1h", end=7259)
    assert {p.get("end", p.get("time")) for p in asked} == {7200}  # aligned to the step, like now


def test_grafana_link_opens_the_namespace_page_on_the_same_window():
    live = grafana.k8s_app_url("okta_one_studio", "dev", "cpu", 2 * 86400)
    assert live.startswith("https://oktatdi.grafana.net/a/grafana-k8s-app/navigation/namespace/"
                           "platform-pipeline-eks-cluster-dev/okta-one-studio/cpu?")
    assert "var-datasource=grafanacloud-oktatdi-prom" in live and "from=now-172800s&to=now" in live
    moved = grafana.k8s_app_url("okta_one", "uat", "overview", 3600, end=7200)
    assert "from=3600000&to=7200000" in moved  # Grafana takes milliseconds


def test_overview_tiles_add_up_the_services_and_flag_what_needs_a_look():
    tiles = metrics._tiles({
        "traffic": [{"service": "a", "rps": 9.0, "errors": 0.0, "p95": 120.0},
                    {"service": "b", "rps": 1.0, "errors": 20.0, "p95": 480.0}],
        "usage": [{"cpu": 0.1, "cpu_request": 0.5, "memory": 100.0, "memory_limit": 400.0, "restarts": 2.0, "oom_pods": 0},
                  {"cpu": 0.3, "cpu_request": None, "memory": None, "memory_limit": None, "restarts": None, "oom_pods": 1.0}],
        "scaling": [{"current": 3.0, "max": 3.0}, {"current": 1.0, "max": 5.0}],
    })
    assert tiles["requests"]["value"] == "10.00" and tiles["requests"]["note"] == "across 2 services"
    assert tiles["errors"] == {"value": "2.0%", "note": "of all requests", "alert": "1"}  # 20% of b's 1 req/s of 10
    assert tiles["latency"]["value"] == "480 ms"  # the slowest service
    assert tiles["cpu"]["value"] == "20%" and tiles["memory"]["value"] == "25%"  # only services with a request/limit
    assert (tiles["restarts"]["value"], tiles["restarts"]["alert"]) == ("2", "1")
    assert (tiles["oom"]["value"], tiles["at_max"]["value"], tiles["at_max"]["alert"]) == ("1", "1 of 2", "1")


def test_quiet_services_raise_no_alerts():
    tiles = metrics._tiles({"traffic": [], "usage": [], "scaling": []})
    assert tiles["errors"]["value"] == "—" and tiles["cpu"]["value"] == "—"
    assert not any(t["alert"] for t in tiles.values()) and set(tiles) == set(metrics.NO_TILES)


def test_a_moved_window_is_labelled_with_its_times():
    assert metrics._window_label(0, 6 * 3600) == "Jan 01 00:00 – 06:00"
    assert metrics._window_label(20 * 3600, 30 * 3600) == "Jan 01 20:00 – Jan 02 06:00"


NOW = 100 * 86400  # a fixed "now" for the time controls


@pytest.fixture
def timed(state, monkeypatch):
    monkeypatch.setattr(metrics.time, "time", lambda: float(NOW))
    as_user(state, monkeypatch, FakeUser(admin=True))
    run("load_page", state)
    return state


def test_back_and_forward_move_by_half_the_range_and_forward_stops_at_now(timed):
    assert timed.is_live and timed.range_label == "Last 6 hours"
    assert run("shift", timed, -1) is MetricsState.load and timed.end_at == NOW - 3 * 3600
    assert timed.range_label == "Apr 10 15:00 – 21:00" and not timed.is_live
    run("shift", timed, -1)
    assert timed.end_at == NOW - 6 * 3600
    run("shift", timed, 1)
    run("shift", timed, 1)
    assert timed.end_at == 0 and timed.is_live  # back to following the clock
    assert run("shift", timed, 1) is None  # already at now: nothing to load


def test_a_quick_range_brings_the_window_back_to_now(timed):
    run("shift", timed, -1)
    assert run("set_range", timed, "6h") is MetricsState.load  # same range, but up to now again
    assert timed.end_at == 0 and timed.range_key == "6h"


def test_zoom_out_widens_around_the_same_middle(timed):
    run("set_range", timed, "1h")
    timed.end_at = NOW - 86400  # a day back: an hour ending then, centred half an hour before it
    run("zoom_out", timed)
    assert timed.range_key == "3h" and timed.end_at == NOW - 86400 - 1800 + 5400
    timed.end_at = 0
    run("zoom_out", timed)  # from now it stays at now
    assert timed.range_key == "6h" and timed.is_live
    run("set_range", timed, "7d")
    assert not timed.can_zoom_out and run("zoom_out", timed) is None


def test_a_moved_window_is_loaded_up_to_its_end(timed, monkeypatch, load_context):
    asked = []
    monkeypatch.setattr(grafana, "project_metrics", lambda *a, **k: asked.append((*a, k)) or DATA)
    run("shift", timed, -1)
    run("load", timed)
    assert asked == [("okta_one", "prod", "6h", {"end": NOW - 3 * 3600})] and timed.loaded
    assert timed.tiles["requests"]["value"] == "1.00"


def test_tabs_switch_without_loading_and_the_grafana_link_follows_them(timed):
    assert timed.tab == "overview" and "/okta-one/overview?" in timed.grafana_href
    assert set_tab(timed, "traffic") is None and "/network?" in timed.grafana_href
    set_tab(timed, "memory")
    assert "/memory?" in timed.grafana_href and "from=now-21600s" in timed.grafana_href
    set_tab(timed, "nope")
    assert timed.tab == "memory"
    run("shift", timed, -1)  # the link opens the same moved window
    assert f"to={(NOW - 3 * 3600) * 1000}" in timed.grafana_href


def set_tab(state, value):
    return MetricsState.event_handlers["set_tab"].fn(state, value)  # a plain (not async) handler
