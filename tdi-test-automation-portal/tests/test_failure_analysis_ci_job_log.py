"""Tests for the GitHub Actions job log the AI failure analysis sends to Bedrock.

The report's S3 metadata, GitHub and Bedrock are replaced with fakes, so no
AWS access, GitHub call or model call is needed.
"""

import io
import json
import ssl

import httpx
import pytest

from tdi_portal import failure_analysis, github_actions, s3_reports

REPO = "atko-bt/tdi-regression-tests-ai-agents"


def job(job_id, name, start, end, conclusion="success"):
    return {"id": job_id, "name": name, "conclusion": conclusion,
            "started_at": f"2026-10-27T{start}Z", "completed_at": f"2026-10-27T{end}Z" if end else None}


# ---- which job uploaded the report ----


def test_a_run_with_one_job_is_that_job():
    only = job(1, "smoke", "02:00:00", "02:10:00")
    assert failure_analysis.report_job([only], "", "") == only


def test_the_job_running_at_upload_time():
    jobs = [job(1, "setup", "02:00:00", "02:01:00"), job(2, "ui-tests", "02:01:00", "02:20:00"),
            job(3, "notify", "02:20:00", "02:21:00")]
    assert failure_analysis.report_job(jobs, "2026-10-27T02:19:30+00:00", "")["id"] == 2


def test_side_by_side_jobs_are_told_apart_by_key_then_by_failing():
    jobs = [job(1, "Okta One UI / ui-suite (3)", "02:00:00", "02:30:00", "failure"),
            job(2, "Okta One UI / ui-suite (4)", "02:00:00", "02:30:00", "success"),
            job(3, "studio-smoke", "02:00:00", "02:30:00", "failure")]
    # The key keeps both ui-suite jobs; of those, only one failed.
    assert failure_analysis.report_job(jobs, "2026-10-27T02:15:00+00:00", "ui-suite")["id"] == 1


def test_a_key_that_matches_no_job_name_does_not_rule_jobs_out():
    jobs = [job(1, "UI suite 3", "02:00:00", "02:30:00", "failure"), job(2, "UI suite 4", "02:00:00", "02:30:00")]
    assert failure_analysis.report_job(jobs, "2026-10-27T02:15:00+00:00", "ui-suite")["id"] == 1


def test_still_ambiguous_or_no_match_is_none():
    jobs = [job(1, "a", "02:00:00", "02:30:00", "failure"), job(2, "b", "02:00:00", "02:30:00", "failure")]
    assert failure_analysis.report_job(jobs, "2026-10-27T02:15:00+00:00", "") is None
    assert failure_analysis.report_job(jobs, "2026-10-27T03:00:00+00:00", "") is None
    assert failure_analysis.report_job(jobs, "not a time", "") is None


def test_a_job_still_running_and_a_time_without_a_zone():
    jobs = [job(1, "done", "01:00:00", "01:10:00"), job(2, "running", "02:00:00", None)]
    assert failure_analysis.report_job(jobs, "2026-10-27T02:15:00", "")["id"] == 2


# ---- cutting the log down ----

PYTEST_JOB_LOG = """\
2026-10-27T02:10:00.1234567Z ##[group]Run pytest bot_tests/okta_one/ui_tests
2026-10-27T02:10:01.0000000Z export API_KEY="sk-live-abcdefghijklmnop"
2026-10-27T02:15:00.0000000Z \x1b[31m=================================== FAILURES ===================================\x1b[0m
2026-10-27T02:15:00.0000000Z ____________________________ test_login[guest] ____________________________
2026-10-27T02:15:00.0000000Z E   TimeoutError: chat button not visible
2026-10-27T02:15:00.0000000Z ____________________________ test_other ____________________________
2026-10-27T02:15:00.0000000Z E   unrelated failure
2026-10-27T02:16:00.0000000Z ##[error]Process completed with exit code 1.
"""


def test_job_log_keeps_the_cases_failure_without_timestamps_or_colours():
    text = failure_analysis.job_log_text(PYTEST_JOB_LOG, ["test_login[guest]"])
    assert text.startswith("____") and "E   TimeoutError: chat button not visible" in text
    assert "unrelated failure" not in text and "2026-10-27T" not in text and "\x1b[" not in text


def test_a_setup_failure_is_cut_at_githubs_first_error():
    log = ("2026-10-27T02:00:00.0Z Installing...\n"
           "2026-10-27T02:00:05.0Z ERROR: No matching distribution found for tdi-ai-testing\n"
           "2026-10-27T02:00:05.1Z ##[error]Process completed with exit code 1.\n"
           "2026-10-27T02:00:06.0Z Post job cleanup.\n")
    text = failure_analysis.job_log_text(log, ["test_x"])
    assert text.endswith("##[error]Process completed with exit code 1.")
    assert "No matching distribution" in text and "Post job cleanup" not in text


def test_credentials_github_did_not_mask_are_redacted():
    log = ('2026-10-27T02:00:00.0Z export API_KEY="sk-live-abcdefghijklmnop"\n'
           "2026-10-27T02:00:00.0Z Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig\n"
           "2026-10-27T02:00:00.0Z token ghp_abcdefghijklmnopqrstuvwxyz0123\n")
    text = failure_analysis.job_log_text(log, [])
    assert "sk-live" not in text and "eyJhbGci" not in text and "ghp_abc" not in text
    assert text.count("[redacted]") == 3


@pytest.mark.parametrize("line", [
    "OPENAI_API_KEY: sk-proj-abcdefghijklmnop",
    "OKTA_CLIENT_SECRET=s3cr3t-value-123456",
    "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
    "export SLACK_BOT_TOKEN=xoxb-1234-5678-abcdefgh",
    "DB_PASSWORD = hunter2hunter2",
    'secret: "quoted value here"',
])
def test_prefixed_and_unquoted_credentials_are_redacted(line):
    value = line.split("=", 1)[-1] if "=" in line else line.split(":", 1)[1]
    text = failure_analysis.job_log_text(f"2026-10-27T02:00:00.0Z {line}\n", [])
    assert value.strip().strip('"') not in text and "[redacted]" in text


def test_ordinary_lines_are_not_redacted():
    log = "2026-10-27T02:00:00.0Z max_tokens: 16000\n2026-10-27T02:00:00.0Z tokens used 1200 of 4096\n"
    assert "[redacted]" not in failure_analysis.job_log_text(log, [])


# ---- the job log in the analysis ----

ANSWER = {"summary": "s", "confidence": "high", "triage": "product_bug", "triage_reason": "r",
          "evidence": ["e"], "likely_causes": ["c"], "next_steps": ["n"]}
META = {"github_repository": REPO, "github_run_id": "123", "github_run_attempt": "2",
        "github_job": "ui-tests", "generated_at_utc": "2026-10-27T02:16:30+00:00"}


class FakeBedrock:
    def __init__(self):
        self.requests = []

    def invoke_model(self, modelId, body):
        self.requests.append(json.loads(body))
        answer = {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(ANSWER)}]}
        return {"body": io.BytesIO(json.dumps(answer).encode())}


@pytest.fixture
def ci(monkeypatch):
    """A run whose report came from job 7 of run 123, attempt 2."""
    fake, calls, meta = FakeBedrock(), [], dict(META)
    monkeypatch.setattr(failure_analysis.boto3, "client", lambda *a, **k: fake)
    monkeypatch.setattr(s3_reports, "read_text", lambda key, max_bytes, tail=False: "<p>test_login[guest] failed</p>")
    monkeypatch.setattr(s3_reports, "run_files", lambda folder: [])
    monkeypatch.setattr(s3_reports, "metadata", lambda key: meta)
    monkeypatch.setattr(github_actions, "run_jobs", lambda repo, run_id, attempt: calls.append(("jobs", run_id, attempt)) or [
        job(6, "setup", "02:00:00", "02:01:00"), job(7, "Okta One / ui-tests (3)", "02:01:00", "02:17:00", "failure")])
    monkeypatch.setattr(github_actions, "job_log", lambda repo, job_id, max_bytes: calls.append(("log", job_id)) or PYTEST_JOB_LOG)
    failure_analysis._cache.clear()
    return fake, calls, meta


def test_the_reports_job_log_is_sent_and_named(ci):
    fake, calls, _ = ci
    result = failure_analysis.analyze_run("ctx", "okta_one/uat/ui_test/r1/report.html", ["test_login[guest]"])
    assert calls == [("jobs", 123, 2), ("log", 7)]
    user = fake.requests[0]["messages"][0]["content"]
    assert "--- GitHub job: Okta One / ui-tests (3) (r1) ---\n____" in user and "chat button not visible" in user
    assert "sk-live" not in user
    assert "CI log (GitHub job: Okta One / ui-tests (3) (r1))" in result["sources"]
    # A job log is a CI log: no "doesn't upload one" gap.
    assert not any(g.startswith("CI log") for g in result["gaps"])


def test_each_runs_job_log_is_named_with_its_run(ci):
    fake, _, _ = ci
    result = failure_analysis.analyze("test_login[guest]", "ctx", ["p/e/t/r2/a.html", "p/e/t/r1/a.html"])
    user = fake.requests[0]["messages"][0]["content"]
    assert "--- GitHub job: Okta One / ui-tests (3) (r2) ---" in user and "--- GitHub job: Okta One / ui-tests (3) (r1) ---" in user
    assert [s for s in result["sources"] if s.startswith("CI log")] == [
        "CI log (GitHub job: Okta One / ui-tests (3) (r2))", "CI log (GitHub job: Okta One / ui-tests (3) (r1))"]


def test_an_http_failure_shows_its_type_not_its_url(ci, monkeypatch):
    def fail(*a):
        raise httpx.ConnectError("failed to reach https://blob.example/log?sig=SECRET")

    monkeypatch.setattr(github_actions, "job_log", fail)
    result = failure_analysis.analyze_run("ctx", "p/e/t/r1/report.html", ["test_login[guest]"])
    assert "CI job log (r1): couldn't be read from GitHub (ConnectError)" in result["gaps"]
    assert not any("sig=" in g for g in result["gaps"])


def test_each_runs_job_log_is_read_once(ci):
    _, calls, _ = ci
    failure_analysis.analyze("test_login[guest]", "ctx", ["p/e/t/r2/a.html", "p/e/t/r2/b.html", "p/e/t/r1/a.html"])
    assert [c for c in calls if c[0] == "jobs"] == [("jobs", 123, 2)] * 2


def test_a_report_without_a_github_run_is_analysed_as_before(ci):
    _, calls, meta = ci
    meta.clear()
    result = failure_analysis.analyze_run("ctx", "p/e/t/r1/report.html", ["test_login[guest]"])
    assert calls == []
    assert result["gaps"] == ["CI log: this suite doesn't upload one", "Test code: this suite doesn't upload it yet"]


def test_github_failing_is_a_gap_not_a_failure(ci, monkeypatch):
    def fail(*a):
        raise github_actions.RateLimited("GitHub rate limit reached.")

    monkeypatch.setattr(github_actions, "run_jobs", fail)
    result = failure_analysis.analyze_run("ctx", "p/e/t/r1/report.html", ["test_login[guest]"])
    assert result["summary"] == "s"
    assert "CI job log (r1): couldn't be read from GitHub (GitHub rate limit reached.)" in result["gaps"]


def test_an_ambiguous_job_is_a_gap(ci, monkeypatch):
    monkeypatch.setattr(github_actions, "run_jobs", lambda *a: [
        job(1, "a", "02:00:00", "02:30:00", "failure"), job(2, "b", "02:00:00", "02:30:00", "failure")])
    result = failure_analysis.analyze_run("ctx", "p/e/t/r1/report.html", ["test_login[guest]"])
    assert "CI job log (r1): couldn't tell which of the run's 2 jobs uploaded the report" in result["gaps"]


# ---- github_actions.job_log ----


def test_job_log_follows_the_redirect_without_the_token_and_keeps_the_end(monkeypatch):
    def api(request):
        assert request.url.path == f"/repos/{REPO}/actions/jobs/7/logs"
        return httpx.Response(302, headers={"location": "https://blob.example/log?sig=x"})

    downloads = []

    def blob(request):
        downloads.append(request)
        return httpx.Response(200, content=b"x" * 50 + b"the end")

    monkeypatch.setattr(github_actions, "_client", lambda: httpx.Client(
        base_url=github_actions.API, headers={"Authorization": "Bearer secret"}, transport=httpx.MockTransport(api)))
    trust = []

    def stream(method, url, verify=None, **kw):
        # The download goes to a client with no Authorization header of its own.
        trust.append(verify)
        return httpx.Client(transport=httpx.MockTransport(blob)).stream(method, url, **kw)

    monkeypatch.setattr(github_actions.httpx, "stream", stream)
    assert github_actions.job_log(REPO, 7, 10) == "xxxthe end"
    assert "authorization" not in downloads[0].headers
    # The Okta CA bundle is trusted, as for the Logs viewer's downloads.
    assert isinstance(trust[0], ssl.SSLContext)


def test_a_failed_download_does_not_reveal_the_signed_url(monkeypatch):
    monkeypatch.setattr(github_actions, "_client", lambda: httpx.Client(
        base_url=github_actions.API, transport=httpx.MockTransport(
            lambda r: httpx.Response(302, headers={"location": "https://blob.example/log?sig=SECRET"}))))
    monkeypatch.setattr(github_actions.httpx, "stream", lambda method, url, verify=None, **kw: httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(403))).stream(method, url, **kw))
    with pytest.raises(github_actions.GitHubError) as raised:
        github_actions.job_log(REPO, 7, 10)
    # The status, never the URL: worded by job_log, or by _download itself once it reports by status (#49).
    assert "(403)" in str(raised.value) and "sig=" not in str(raised.value)
    assert raised.value.__cause__ is None


def test_job_log_past_retention_is_an_error(monkeypatch):
    monkeypatch.setattr(github_actions, "_client", lambda: httpx.Client(
        base_url=github_actions.API, transport=httpx.MockTransport(lambda r: httpx.Response(410))))
    with pytest.raises(github_actions.GitHubError, match="410"):
        github_actions.job_log(REPO, 7, 10)


def test_job_log_only_for_tracked_repos():
    with pytest.raises(github_actions.GitHubError):
        github_actions.job_log("someone/else", 7, 10)
    with pytest.raises(github_actions.GitHubError):
        github_actions.run_jobs("someone/else", 1, 1)
