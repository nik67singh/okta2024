"""
Unit tests for tdi_ai_testing.locust.report_html.generate_html_report.

Coverage
--------
- pass/fail badge follows the same success_rate_pct < failure_threshold math as slack.py
- HTTP status counts aggregate across stages, with totals, percentages and endpoint rows
- duration is computed from the first stage's start_time and the last stage's end_time
- Grafana deep link appears only when an environment's host matches and has a grafana URL
- zero total_sent / no stages doesn't raise (no div-by-zero, no index errors)
- key summary fields (run_id, agent, environment, history link) show up in the output
"""
import re
from html import unescape

from tdi_ai_testing.locust import report_html
from tdi_ai_testing.locust.http_status import summarize, summarize_by_endpoint


def _stage(stage=1, label="hold", type="hold", rps_target=5, actual_rps=5.0, requests=100, failures=5,
           success_rate=95.0, avg_ms=120, p95_ms=300, p99_ms=450,
           start_time="2026-01-01 00:00:00 UTC", end_time="2026-01-01 00:05:00 UTC", status_counts=None):
    return {
        "stage": stage, "label": label, "type": type, "rps_target": rps_target, "target_users": None,
        "duration_sec": 300, "start_time": start_time, "end_time": end_time, "status": "done",
        "requests": requests, "failures": failures,
        "status_counts": status_counts if status_counts is not None else {
            "/v1/chat/wait": {"200": requests - failures, "503": failures},
        },
        "actual_rps": actual_rps, "success_rate": success_rate,
        "avg_ms": avg_ms, "p95_ms": p95_ms, "p99_ms": p99_ms,
        "all_avg_ms": avg_ms, "all_p95_ms": p95_ms, "all_p99_ms": p99_ms,
        "adj_avg_ms": avg_ms, "adj_p95_ms": p95_ms, "adj_p99_ms": p99_ms,
        "active": False,
        "chartable": type == "hold" and (requests > 0 or failures > 0),
    }


def _run_record(total_sent=200, total_ok=190, total_failures=10, results=None, **overrides):
    record = {
        "run_id": "okta-one-20260101-000000-abcdef",
        "timestamp": "2026-01-01T00:00:00+00:00",
        "host": "https://okta-one.dev.agents.okta.com/api",
        "endpoints": {"chat": "/v1/chat/wait"},
        "mode": "rps",
        "results": results if results is not None else [
            _stage(stage=1, start_time="2026-01-01 00:00:00 UTC", end_time="2026-01-01 00:05:00 UTC"),
            _stage(stage=2, start_time="2026-01-01 00:05:00 UTC", end_time="2026-01-01 00:15:00 UTC"),
        ],
        "total_sent": total_sent,
        "total_ok": total_ok,
        "total_failures": total_failures,
        "agent": "okta-one",
        "environment": "dev",
        "history_url": "https://locust.invalid/history/okta-one-20260101-000000-abcdef",
    }
    record.update(overrides)
    return record


def _stat_value(html, label):
    match = re.search(
        rf'<div class="stat-label">{re.escape(label)}</div><div class="stat-value">(.*?)</div>',
        html,
        re.DOTALL,
    )
    assert match is not None, f"Missing stat tile: {label}"
    return match.group(1)


class TestPassFailBadge:
    def test_passing_run_shows_passed(self):
        html = report_html.generate_html_report(_run_record(total_sent=100, total_ok=90, total_failures=10), failure_threshold=20)
        assert "PASSED" in html
        assert "FAILED" not in html

    def test_failing_run_shows_failed(self):
        html = report_html.generate_html_report(_run_record(total_sent=100, total_ok=10, total_failures=90), failure_threshold=20)
        assert "FAILED" in html

    def test_zero_total_sent_is_treated_as_failed_without_dividing_by_zero(self):
        html = report_html.generate_html_report(_run_record(total_sent=0, total_ok=0, total_failures=0), failure_threshold=20)
        assert "FAILED" in html
        assert "0.0%" in html


class TestStatusBreakdown:
    def test_sums_across_stages_and_renders_endpoint_rows(self):
        results = [
            _stage(stage=1, requests=40, failures=5, success_rate=87.5, status_counts={
                "/v1/chat/wait": {"200": 20, "503": 2, "504": 1},
                "/v1/chat/stream": {"200": 15, "429": 2},
            }),
            _stage(stage=2, requests=60, failures=8, success_rate=86.7, status_counts={
                "/v1/chat/wait": {"200": 22, "503": 3, "429": 2},
                "/v1/chat/stream": {"200": 30, "504": 3},
            }),
        ]
        breakdown = summarize(results)
        assert [(row["code"], row["count"], row["pct"], row["pass"]) for row in breakdown] == [
            ("200", 87, 87.0, True),
            ("429", 4, 4.0, False),
            ("503", 5, 5.0, False),
            ("504", 4, 4.0, False),
        ]
        by_endpoint = summarize_by_endpoint(results)
        assert {
            entry["endpoint"]: [(row["code"], row["count"], row["pct"]) for row in entry["breakdown"]]
            for entry in by_endpoint
        } == {
            "/v1/chat/wait": [("200", 42, 84.0), ("429", 2, 4.0), ("503", 5, 10.0), ("504", 1, 2.0)],
            "/v1/chat/stream": [("200", 45, 90.0), ("429", 2, 4.0), ("504", 3, 6.0)],
        }

        html = report_html.generate_html_report(_run_record(
            total_sent=100, total_ok=87, total_failures=13, results=results,
            endpoints={"chat": "/v1/chat/wait", "stream": "/v1/chat/stream"},
        ))
        assert _stat_value(html, "Total Requests") == "100"
        assert _stat_value(html, "Successes") == "87"
        assert _stat_value(html, "Failures") == "13"
        assert _stat_value(html, "Passing Requests (2xx/3xx)") == "87 (87.0%)"
        assert _stat_value(html, "Failing Requests (4xx/5xx)") == "13 (13.0%)"

        endpoint_tables = re.findall(
            r'<h3>(.*?)</h3><table class="status-breakdown-table">.*?<tbody>(.*?)</tbody>',
            html, re.DOTALL,
        )
        rendered_rows = {}
        for endpoint, body in endpoint_tables:
            rows = []
            for row in re.findall(r"<tr>(.*?)</tr>", body):
                cells = re.findall(r"<td>(.*?)</td>", row)
                rows.append([unescape(re.sub(r"<[^>]+>", "", cell)) for cell in cells])
            rendered_rows[endpoint] = rows
        assert rendered_rows == {
            "chat": [
                ["200", "OK — request succeeded", "PASS", "42", "84.0%"],
                ["429", "Too Many Requests — rate limited", "FAIL", "2", "4.0%"],
                ["503", "Service Unavailable", "FAIL", "5", "10.0%"],
                ["504", "Gateway Timeout", "FAIL", "1", "2.0%"],
            ],
            "stream": [
                ["200", "OK — request succeeded", "PASS", "45", "90.0%"],
                ["429", "Too Many Requests — rate limited", "FAIL", "2", "4.0%"],
                ["504", "Gateway Timeout", "FAIL", "3", "6.0%"],
            ],
        }


class TestDuration:
    def test_computed_from_first_start_and_last_end(self):
        results = [
            _stage(stage=1, start_time="2026-01-01 00:00:00 UTC", end_time="2026-01-01 00:05:00 UTC"),
            _stage(stage=2, start_time="2026-01-01 00:05:00 UTC", end_time="2026-01-01 00:20:00 UTC"),
        ]
        assert report_html._format_duration(results) == "20m 0s"

    def test_no_results_is_a_dash(self):
        assert report_html._format_duration([]) == "—"

    def test_unparseable_timestamps_are_a_dash(self):
        results = [_stage(start_time="pending", end_time="pending")]
        assert report_html._format_duration(results) == "—"

    def test_generate_html_report_with_no_results_does_not_raise(self):
        html = report_html.generate_html_report(_run_record(results=[]))
        assert "—" in html


class TestGrafanaLink:
    def test_link_present_when_environment_matches(self):
        environments = [{"name": "dev", "host": "okta-one.dev.agents.okta.com", "grafana": "https://grafana.example.com/d/abc"}]
        html = report_html.generate_html_report(_run_record(), environments=environments)
        grafana = _stat_value(html, "Grafana")
        assert (
            'href="https://grafana.example.com/d/abc?orgId=1'
            '&amp;from=2026-01-01T00:00:00.000Z&amp;to=2026-01-01T00:15:00.000Z&amp;timezone=utc"'
        ) in grafana
        assert 'target="_blank" rel="noopener noreferrer"' in grafana
        assert "View Grafana Dashboard ↗</a>" in grafana
        assert "N/A" not in grafana

    def test_absent_when_no_environments_given(self):
        html = report_html.generate_html_report(_run_record(), environments=None)
        grafana = _stat_value(html, "Grafana")
        assert re.sub(r"<[^>]+>", "", grafana) == "N/A"
        assert "<a " not in grafana

    def test_absent_when_no_host_match(self):
        environments = [{"name": "uat", "host": "okta-one.uat.agents.okta.com", "grafana": "https://grafana.example.com/d/abc"}]
        html = report_html.generate_html_report(_run_record(), environments=environments)
        grafana = _stat_value(html, "Grafana")
        assert re.sub(r"<[^>]+>", "", grafana) == "N/A"
        assert "<a " not in grafana
        assert "https://grafana.example.com/d/abc" not in html

    def test_absent_when_environment_has_no_grafana_field(self):
        environments = [{"name": "dev", "host": "okta-one.dev.agents.okta.com"}]
        html = report_html.generate_html_report(_run_record(), environments=environments)
        grafana = _stat_value(html, "Grafana")
        assert re.sub(r"<[^>]+>", "", grafana) == "N/A"
        assert "<a " not in grafana


class TestSummaryFields:
    def test_key_fields_present(self):
        html = report_html.generate_html_report(_run_record())
        assert "okta-one-20260101-000000-abcdef" in html
        assert "okta-one" in html
        assert "dev" in html
        assert "https://locust.invalid/history/okta-one-20260101-000000-abcdef" in html
        assert "Why this test matters" in html

    def test_charts_rendered_as_base64_pngs_when_results_present(self):
        html = report_html.generate_html_report(_run_record())
        assert "data:image/png;base64," in html

    def test_no_charts_section_when_no_results(self):
        html = report_html.generate_html_report(_run_record(results=[]))
        assert "data:image/png;base64," not in html
