"""
Unit tests for tdi_ai_testing.locust.report_html.generate_html_report.

Coverage
--------
- pass/fail badge follows the same success_rate_pct < failure_threshold math as slack.py
- failure breakdown sums err_503/err_504/err_other across stages
- duration is computed from the first stage's start_time and the last stage's end_time
- Grafana deep link appears only when an environment's host matches and has a grafana URL
- zero total_sent / no stages doesn't raise (no div-by-zero, no index errors)
- key summary fields (run_id, agent, environment, history link) show up in the output
"""
from tdi_ai_testing.locust import report_html


def _stage(stage=1, label="hold", type="hold", rps_target=5, actual_rps=5.0, requests=100, failures=5,
           err_503=2, err_504=2, err_other=1, success_rate=95.0, avg_ms=120, p95_ms=300, p99_ms=450,
           start_time="2026-01-01 00:00:00 UTC", end_time="2026-01-01 00:05:00 UTC"):
    return {
        "stage": stage, "label": label, "type": type, "rps_target": rps_target, "target_users": None,
        "duration_sec": 300, "start_time": start_time, "end_time": end_time, "status": "done",
        "requests": requests, "failures": failures, "err_503": err_503, "err_504": err_504,
        "err_other": err_other, "actual_rps": actual_rps, "success_rate": success_rate,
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


class TestFailureBreakdown:
    def test_sums_across_stages(self):
        results = [
            _stage(stage=1, err_503=2, err_504=1, err_other=0),
            _stage(stage=2, err_503=3, err_504=0, err_other=2),
        ]
        html = report_html.generate_html_report(_run_record(results=results))
        breakdown = report_html._failure_breakdown(results)
        assert breakdown == {"err_503": 5, "err_504": 1, "err_other": 2}
        assert ">5<" in html
        assert ">1<" in html
        assert ">2<" in html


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
        assert "grafana.example.com/d/abc" in html
        assert "orgId=1" in html
        assert "coming soon" not in html

    def test_absent_when_no_environments_given(self):
        html = report_html.generate_html_report(_run_record(), environments=None)
        assert "coming soon" in html

    def test_absent_when_no_host_match(self):
        environments = [{"name": "uat", "host": "okta-one.uat.agents.okta.com", "grafana": "https://grafana.example.com/d/abc"}]
        html = report_html.generate_html_report(_run_record(), environments=environments)
        assert "coming soon" in html

    def test_absent_when_environment_has_no_grafana_field(self):
        environments = [{"name": "dev", "host": "okta-one.dev.agents.okta.com"}]
        html = report_html.generate_html_report(_run_record(), environments=environments)
        assert "coming soon" in html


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
