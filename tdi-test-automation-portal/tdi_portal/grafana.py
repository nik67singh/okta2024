"""Grafana Cloud metrics for the Metrics tab: traffic, CPU, memory and scaling
of each project's services on the platform EKS clusters. Plain stdlib + boto3, no Reflex imports
(same shape as jira.py).

The clusters ship their metrics to Grafana Cloud (oktatdi.grafana.net) through
the k8s-monitoring chart (bt-devprod-ai-platform-internal). They are read back
with the Prometheus HTTP API, using one Secrets Manager secret
(TDI_GRAFANA_SECRET_ARN) holding a read-only (metrics:read) access-policy token:
    {"prometheus_url": "https://prometheus-prod-36-prod-us-west-0.grafana.net/api/prom",
     "user": "<Prometheus instance ID>", "token": "glc_..."}
Locally, set TDI_GRAFANA_SECRET_ARN and AWS_PROFILE; the same code path runs.
"""

import base64
import json
import math
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import boto3

REGION = os.environ.get("AWS_REGION", "us-west-2")

# Portal project -> its namespace on the platform clusters (products.yaml in
# bt-devprod-ai-platform-internal). External CS runs on the separate external
# clusters and isn't covered yet.
NAMESPACES = {"okta_one": "okta-one", "okta_one_studio": "okta-one-studio", "okta_one_udp": "udp-rag"}
CLUSTERS = {
    "dev": "platform-pipeline-eks-cluster-dev",
    "uat": "platform-pipeline-eks-cluster-uat",
    "prod": "platform-pipeline-eks-cluster-prod",
}
# (key, label, seconds back, step seconds), the quick ranges of Grafana's time
# picker: up to 180 points per line. Never under a minute a step, about how
# often the clusters are scraped, so the short ranges have fewer points.
RANGES = (
    ("5m", "Last 5 minutes", 300, 60),
    ("15m", "Last 15 minutes", 900, 60),
    ("30m", "Last 30 minutes", 1800, 60),
    ("1h", "Last hour", 3600, 60),
    ("3h", "Last 3 hours", 3 * 3600, 60),
    ("6h", "Last 6 hours", 6 * 3600, 300),
    ("12h", "Last 12 hours", 12 * 3600, 600),
    ("24h", "Last 24 hours", 24 * 3600, 900),
    ("2d", "Last 2 days", 2 * 24 * 3600, 1800),
    ("7d", "Last 7 days", 7 * 24 * 3600, 3600),
)

# Grafana's own Kubernetes app, for looking deeper than the Metrics tab: a
# namespace's page there (overview, cpu, memory, network, ...), on the same
# cluster and time range.
GRAFANA_URL = "https://oktatdi.grafana.net"
DATASOURCE = "grafanacloud-oktatdi-prom"


def k8s_app_url(project: str, env: str, page: str, seconds: int, end: int | None = None) -> str:
    """The namespace's `page` in Grafana's Kubernetes app over the same window:
    the last `seconds` up to now, or up to `end` (unix seconds)."""
    if end is None:
        window = {"from": f"now-{seconds}s", "to": "now"}
    else:  # Grafana takes absolute times in milliseconds
        window = {"from": str((end - seconds) * 1000), "to": str(end * 1000)}
    return (f"{GRAFANA_URL}/a/grafana-k8s-app/navigation/namespace/{CLUSTERS[env]}/{NAMESPACES[project]}/{page}?"
            + urllib.parse.urlencode({"var-datasource": DATASOURCE, **window}))
MAX_LINES = 6  # one per colour in the Dashboard palette; the usage table lists every service
MIB = 1024 * 1024

_lock = threading.Lock()
_credentials: dict | None = None


class GrafanaError(Exception):
    pass


def is_configured() -> bool:
    return bool(os.environ.get("TDI_GRAFANA_SECRET_ARN"))


def _load_credentials() -> dict:
    global _credentials
    with _lock:
        if _credentials is None:
            # Client created per call, not at import (same reason as github_app).
            secret = boto3.client("secretsmanager", region_name=REGION).get_secret_value(
                SecretId=os.environ["TDI_GRAFANA_SECRET_ARN"])
            _credentials = json.loads(secret["SecretString"])
        return _credentials


def _get(path: str, params: dict) -> list[dict]:
    """GET a Prometheus API path and return its data.result list."""
    creds = _load_credentials()
    basic = base64.b64encode(f"{creds['user']}:{creds['token']}".encode()).decode()
    url = creds["prometheus_url"].rstrip("/") + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": f"Basic {basic}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        # Never include the Authorization header; the body is Prometheus' own error text.
        try:
            message = e.read().decode("utf-8", "ignore")[:300]
        except Exception:  # noqa: BLE001 - keep the status even if its body cannot be read
            message = ""
        raise GrafanaError(f"Grafana API {e.code}: {message}") from None
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise GrafanaError(f"Grafana request failed: {type(e).__name__}") from None
    if body.get("status") != "success":
        raise GrafanaError(f"Grafana query failed: {body.get('error', 'unknown error')}")
    return body["data"]["result"]


def _number(text) -> float | None:
    """A Prometheus sample value ("0.25", "NaN", "+Inf") as a float, or None if it isn't finite."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _selector(cluster: str, namespace: str) -> str:
    # container="" is the pod's own cgroup and POD the pause container: both would double count.
    return f'cluster="{cluster}",namespace="{namespace}",container!="",container!="POD"'


def _mesh(cluster: str, namespace: str) -> str:
    """Istio's request metrics for a namespace's services. reporter="destination" counts
    each request once, at the receiving sidecar (the caller's sidecar reports it too)."""
    return f'cluster="{cluster}",reporter="destination",destination_workload_namespace="{namespace}"'


def _running(cluster: str, namespace: str) -> str:
    """Multiplier that keeps only running pods' series (finished pods keep their requests in kube-state-metrics)."""
    return (f' * on (namespace, pod) group_left () max by (namespace, pod) '
            f'(kube_pod_status_phase{{cluster="{cluster}",namespace="{namespace}",phase="Running"}} == 1)')


# The label each query is summed by: containers (= services) for resources,
# Istio workloads for traffic, HorizontalPodAutoscalers for scaling.
BY = {
    "cpu": "container", "memory": "container", "throttling": "container", "cpu_request": "container",
    "memory_limit": "container", "restarts": "container", "oom_pods": "container",
    "requests": "destination_workload", "errors": "destination_workload", "latency": "destination_workload",
    "p50": "destination_workload", "p99": "destination_workload",
    "replicas": "horizontalpodautoscaler", "hpa_min": "horizontalpodautoscaler", "hpa_max": "horizontalpodautoscaler",
}
# Drawn over the range (query_range); the rest are read once, at its end (query).
RANGED = ("requests", "errors", "latency", "cpu", "memory", "throttling", "replicas")


def queries(cluster: str, namespace: str, step: int, seconds: int) -> dict[str, str]:
    """The PromQL behind the tab, keyed as in BY."""
    sel, mesh = _selector(cluster, namespace), _mesh(cluster, namespace)
    hpa = f'cluster="{cluster}",namespace="{namespace}"'  # HPA series have no container label
    window = f"{max(300, step)}s"  # at least 5 minutes so each rate has several scrapes
    by_workload = "sum by (destination_workload)"
    requests = f"rate(istio_requests_total{{{mesh}}}[{window}])"
    errors = f'rate(istio_requests_total{{{mesh},response_code=~"5.."}}[{window}])'

    def latency(quantile: float) -> str:
        return (f"histogram_quantile({quantile}, sum by (destination_workload, le) "
                f"(rate(istio_request_duration_milliseconds_bucket{{{mesh}}}[{window}])))")

    return {
        "cpu": f"sum by (container) (rate(container_cpu_usage_seconds_total{{{sel}}}[{window}]))",
        "memory": f"sum by (container) (container_memory_working_set_bytes{{{sel}}})",
        "cpu_request": (f'sum by (container) (kube_pod_container_resource_requests{{{sel},resource="cpu"}}'
                        f"{_running(cluster, namespace)})"),
        "memory_limit": (f'sum by (container) (kube_pod_container_resource_limits{{{sel},resource="memory"}}'
                         f"{_running(cluster, namespace)})"),
        # % of CPU periods in which the container hit its CPU limit; none for containers without one.
        "throttling": (f"100 * sum by (container) (rate(container_cpu_cfs_throttled_periods_total{{{sel}}}[{window}]))"
                       f" / sum by (container) (rate(container_cpu_cfs_periods_total{{{sel}}}[{window}]))"),
        "restarts": f"sum by (container) (increase(kube_pod_container_status_restarts_total{{{sel}}}[{seconds}s]))",
        # Pods whose container last stopped because it ran out of memory.
        "oom_pods": (f'count by (container) '
                     f'(kube_pod_container_status_last_terminated_reason{{{sel},reason="OOMKilled"}} == 1)'),
        "requests": f"{by_workload} ({requests})",
        # The "or ... * 0" gives a service without any 5xx a 0% line instead of no line.
        "errors": f"100 * ({by_workload} ({errors}) or {by_workload} ({requests}) * 0) / {by_workload} ({requests})",
        "latency": latency(0.95),
        "p50": latency(0.5),
        "p99": latency(0.99),
        "replicas": f"sum by (horizontalpodautoscaler) (kube_horizontalpodautoscaler_status_current_replicas{{{hpa}}})",
        "hpa_min": f"sum by (horizontalpodautoscaler) (kube_horizontalpodautoscaler_spec_min_replicas{{{hpa}}})",
        "hpa_max": f"sum by (horizontalpodautoscaler) (kube_horizontalpodautoscaler_spec_max_replicas{{{hpa}}})",
    }


def _time_label(ts: float, seconds: int) -> str:
    return time.strftime("%H:%M" if seconds <= 24 * 3600 else "%b %d %H:%M", time.gmtime(ts))


def chart(result: list[dict], seconds: int, scale: float = 1.0, by: str = "container") -> dict:
    """A query_range result as recharts data: one row per timestamp and one key
    per line ("s0", "s1", ...: service names stay out of the data keys).
    Only the MAX_LINES lines with the highest peak are drawn."""
    lines = []
    for item in result:
        points = [(float(ts), v * scale) for ts, raw in item.get("values", []) if (v := _number(raw)) is not None]
        if points:
            lines.append((item["metric"].get(by, "?"), points))
    lines.sort(key=lambda line: (-max(v for _, v in line[1]), line[0]))
    shown, hidden = lines[:MAX_LINES], len(lines) - MAX_LINES
    rows: dict[float, dict] = {}
    for i, (_, points) in enumerate(shown):
        for ts, value in points:
            rows.setdefault(ts, {"when": _time_label(ts, seconds)})[f"s{i}"] = round(value, 3)
    return {
        "rows": [rows[ts] for ts in sorted(rows)],
        "series": [{"key": f"s{i}", "name": name} for i, (name, _) in enumerate(shown)],
        "hidden": max(0, hidden),
    }


def _latest(result: list[dict], by: str = "container") -> dict[str, float]:
    """Each line's last finite value, from a query_range (values) or query (value) result."""
    latest = {}
    for item in result:
        samples = item.get("values") or ([item["value"]] if "value" in item else [])
        finite = [v for _, raw in samples if (v := _number(raw)) is not None]
        if finite:
            latest[item["metric"].get(by, "?")] = finite[-1]
    return latest


def project_metrics(project: str, env: str, range_key: str, end: int | None = None) -> dict:
    """A project's services in one environment over the range, up to now or to
    `end` (unix seconds, for a window moved back in time): traffic (requests/s,
    5xx %, p95 ms), resources (CPU cores, memory MiB, CPU throttled %) and scaling
    (replicas per autoscaler), each a chart(); plus the latest values per service
    in "traffic", "usage" and "scaling". Raises GrafanaError (or KeyError for an
    unknown project, env or range) on failure."""
    cluster, namespace = CLUSTERS[env], NAMESPACES[project]
    seconds, step = {key: (s, st) for key, _, s, st in RANGES}[range_key]
    # Aligned, so a refresh within one step returns the same points.
    end = (int(time.time()) if end is None else end) // step * step
    span = {"start": end - seconds, "end": end, "step": step}
    q = queries(cluster, namespace, step, seconds)
    # Independent queries: in parallel, so the tab waits for the slowest, not their sum.
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            name: pool.submit(_get, "/api/v1/query_range" if name in RANGED else "/api/v1/query",
                              {"query": query, **(span if name in RANGED else {"time": end})})
            for name, query in q.items()
        }
        results = {name: f.result() for name, f in futures.items()}  # re-raises the first failure
    now = {name: _latest(result, BY[name]) for name, result in results.items()}
    scales = {"memory": 1 / MIB}

    def mib(value: float | None) -> float | None:
        return None if value is None else value / MIB

    usage = [
        {
            "service": name,
            "cpu": now["cpu"].get(name),
            "cpu_request": now["cpu_request"].get(name),
            "memory": mib(now["memory"].get(name)),
            "memory_limit": mib(now["memory_limit"].get(name)),
            "throttled": now["throttling"].get(name),
            "restarts": now["restarts"].get(name),
            "oom_pods": now["oom_pods"].get(name, 0),
        }
        for name in sorted(set(now["cpu"]) | set(now["memory"]))
    ]
    traffic = [
        {"service": name, "rps": now["requests"].get(name), "errors": now["errors"].get(name),
         "p50": now["p50"].get(name), "p95": now["latency"].get(name), "p99": now["p99"].get(name)}
        for name in sorted(now["requests"])
    ]
    scaling = [
        {"name": name, "current": now["replicas"].get(name), "min": now["hpa_min"].get(name),
         "max": now["hpa_max"].get(name)}
        for name in sorted(set(now["replicas"]) | set(now["hpa_max"]))
    ]
    charts = {name: chart(results[name], seconds, scales.get(name, 1.0), BY[name]) for name in RANGED}
    return {**charts, "usage": usage, "traffic": traffic, "scaling": scaling}
