"""Fast ArgoCD post-deploy smoke gate for the Okta One UDP (Studio RAG) surface.

Invoked by the ArgoCD post-sync hook (a K8s Job manifest in the GitOps/deploy repo)
via the Docker image, the same way okta_one / external_cs run their gates:

    TEST_ENV=dev python bot_tests/okta_one_udp/run_argo_pipeline_tests.py

TEST_ENV is the only required knob. Everything else (which AWS secret, the Studio
BASE_URL, the S3 report path, report names) derives from it, so DEV and UAT run the
same code path.

SCOPE — deliberately narrow (the retrieval-path P0):

  1. Studio RAG smoke — smoke/smoke_udp_via_studio.py: one authenticated
     browserless NextAuth+Okta login (shared session cookie), then a single
     RAG search that must return a non-empty, well-formed result set.

Unlike the okta_one gate there is no separate unauthenticated API step, so this is a
single serial pytest run rather than a parallel fan-out. 3-5 min cap.

NOTE — the test module is named smoke_udp_via_studio.py (not test_*.py), so it is NOT
picked up by pytest.ini's `python_files = test_*.py` collection glob. We pass the file
path explicitly, which pytest always collects regardless of the glob.

Reports (the shared okta_one card report, written by the UDP conftest's
pytest_sessionfinish) are uploaded to S3/CloudFront; pass/fail + link go to Slack.
"""

import json
import logging
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Sys-path bootstrap
# ---------------------------------------------------------------------------
_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))                    # bot_tests/okta_one_udp/
sys.path.insert(0, str(_HERE.parent))             # bot_tests/
sys.path.insert(0, str(_HERE.parents[1]))         # repo root  (tdi_ai_testing)

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper  # noqa: E402
from tdi_ai_testing.aws.slack_helper import SlackHelper                    # noqa: E402
from tdi_ai_testing.tools.analyze_test_failure import analyze_test_failure  # noqa: E402
from tdi_ai_testing.utils.subprocess_utils import run_with_log_capture      # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
logger = logging.getLogger(__name__)

_REPO_ROOT = _HERE.parents[1]
_REPORTS_DIR = _REPO_ROOT / "reports"
_SMOKE_TIMEOUT_S = 300  # 5-min hard cap

# The RAG smoke module (named smoke_*, not test_*, so it must be passed explicitly).
_RAG_SMOKE_TARGET = _HERE / "smoke" / "smoke_udp_via_studio.py"
# Fixed-name card report written by okta_one_udp/conftest.py::pytest_sessionfinish.
_RAG_REPORT_HTML = "okta_one_udp_smoke_report.html"

# Studio base per environment (the NextAuth app lives on the studio host itself,
# not on one.<env>.atko.ai). Mirrors okta_one_udp/auth.py::_STUDIO_URL_BY_ENV.
_STUDIO_URL_BY_ENV = {
    "dev": "https://studio.one.dev.atko.ai",
    "uat": "https://studio.one.uat.atko.ai",
    "prod": "https://studio.one.atko.ai",
}

_UI_MAX_ATTEMPTS = 3   # total tries (initial + 2 retries)
_UI_RETRY_WAIT_S = 5   # seconds between retries (lets SSO/TOTP transients settle)


# ---------------------------------------------------------------------------
# Gate step — Studio RAG smoke (the one authenticated step)
# ---------------------------------------------------------------------------

def _run_rag_smoke(base_url: str, log_name: str) -> int:
    """Run the Studio RAG smoke via pytest. Returns pytest exit code.

    Retries up to _UI_MAX_ATTEMPTS on failure — the browserless NextAuth+Okta
    login and cookie handshake fail intermittently (TOTP timing, transient
    redirects); a single retry clears most without masking a real regression.
    The session-scoped client fixture logs in once per invocation.
    """
    import time

    cmd = [
        sys.executable, "-m", "pytest", str(_RAG_SMOKE_TARGET),
        "-m", "p0 and smoke", "-v", "-s",
    ]
    sub_env = {
        **os.environ,
        "CI": "true",
        "STUDIO_BASE_URL": base_url,
    }
    logger.info("[rag] %s", " ".join(cmd))
    log_path = _REPORTS_DIR / log_name

    last_rc = 1
    for attempt in range(1, _UI_MAX_ATTEMPTS + 1):
        # Each attempt overwrites log_path — only the last attempt's output is kept,
        # mirroring how the card report is overwritten per attempt too.
        last_rc = run_with_log_capture(cmd, str(_REPO_ROOT), _SMOKE_TIMEOUT_S, log_path, env=sub_env)
        if last_rc == 124:
            logger.error("[rag] attempt %d/%d exceeded %ds cap", attempt, _UI_MAX_ATTEMPTS, _SMOKE_TIMEOUT_S)
        if last_rc == 0:
            if attempt > 1:
                logger.info("[rag] passed on attempt %d/%d", attempt, _UI_MAX_ATTEMPTS)
            return 0
        if attempt < _UI_MAX_ATTEMPTS:
            logger.warning(
                "[rag] attempt %d/%d failed (exit=%d) — retrying in %ds…",
                attempt, _UI_MAX_ATTEMPTS, last_rc, _UI_RETRY_WAIT_S,
            )
            time.sleep(_UI_RETRY_WAIT_S)

    logger.error("[rag] all %d attempts failed", _UI_MAX_ATTEMPTS)
    return last_rc


# ---------------------------------------------------------------------------
# Upload report
# ---------------------------------------------------------------------------

def _upload_report(report_html: str, timestamp: str) -> str:
    """Upload a single HTML report to S3 and return the CloudFront signed URL."""
    bucket = os.environ.get("S3_REPORT_BUCKET", "tdi-ai-regression-tests")
    if not bucket:
        logger.warning("S3_REPORT_BUCKET not set — skipping upload.")
        return ""

    report_path = _REPORTS_DIR / report_html
    if not report_path.exists():
        logger.warning("Report file not found: %s — skipping upload.", report_path)
        return ""

    test_env = os.environ.get("TEST_ENV", "dev").lower()

    publish_json = str(_REPORTS_DIR / "publish_result.json")
    cmd = [
        sys.executable, "-m", "tdi_ai_testing.tools.upload_report_to_s3",
        "--file", str(report_path),
        "--bucket", bucket,
        "--project-name", os.environ.get("PROJECT_NAME", "okta_one_udp"),
        "--test-env", test_env,
        "--test-category", os.environ.get("TEST_CATEGORY", "pr_gate_test"),
        "--timestamp", timestamp,
        "--cloudfront-secret-name", os.environ.get("CLOUDFRONT_SECRET_NAME", "Cloudfront_S3_Distribution_E7RMKLJ97G4VO_tdi-ai-regression-tests"),
        "--region", os.environ.get("AWS_REGION", "us-west-2"),
        "--output-json", publish_json,
    ]
    upload_result = subprocess.run(cmd, cwd=str(_REPO_ROOT), check=False,
                                   capture_output=True, text=True)
    if upload_result.returncode != 0:
        logger.warning("Upload failed (exit %d):\n%s\n%s",
                       upload_result.returncode, upload_result.stdout, upload_result.stderr)
        return ""

    try:
        data = json.loads(Path(publish_json).read_text(encoding="utf-8"))
        if not data.get("success"):
            logger.warning("Upload tool reported failure: %s", data)
        return data.get("cloudfront_signed_url", "")
    except Exception as exc:
        logger.warning("Could not read publish_result.json: %s", exc)
        return ""


# ---------------------------------------------------------------------------
# Slack notification
# ---------------------------------------------------------------------------

def _send_slack_notification(passed: bool, timestamp: str, report_url: str = "",
                             report_path: str = "", log_path: str = "") -> None:
    """Post a pass/fail summary to Slack via SlackHelper."""
    channel_id = os.environ.get("SLACK_CHANNEL_ID")
    if not channel_id:
        logger.warning("SLACK_CHANNEL_ID not set — skipping Slack notification.")
        return

    test_report_name = "Okta One UDP RAG Gate"
    test_env = os.environ.get("TEST_ENV", "dev").lower()
    import urllib.request
    try:
        host = urllib.request.urlopen("https://api.ipify.org", timeout=3).read().decode()
    except Exception:
        host = "unknown"
    _default_run_note = f"Run by {os.environ.get('USER', 'unknown')} from {host}"
    run_detail = os.environ.get("TEST_RUN_COMMENT", _default_run_note)
    test_config_comment = os.environ.get("TEST_CONFIG_COMMENT", "")

    report_link = f"<{report_url}|Studio RAG Smoke Report>" if report_url else "(no report)"
    status_icon = ":greentick:" if passed else ":red_circle:"
    status_text = "UDP Gate Passed — safe to promote" if passed else "UDP Gate Failed — DO NOT promote"

    oncall_mention = SlackHelper.oncall_mention_suffix(passed)

    analysis_message = ""
    if not passed:
        reports = [p for p in (report_path,) if p and Path(p).is_file()]
        logs = [p for p in (log_path,) if p and Path(p).is_file()]
        analysis = analyze_test_failure(
            reports=reports,
            logs=logs,
            test_files=[str(_RAG_SMOKE_TARGET)],
            context=(
                "This is the Okta One UDP ArgoCD post-deploy gate: a single "
                "authenticated Studio RAG search (browserless NextAuth+Okta login, "
                "shared session cookie) with a 5-minute cap."
            ),
        )
        analysis_message = f"*Possible cause:* {analysis['message']}"

    analysis_note = "\n*LLM failure analysis available in thread* 🧵" if analysis_message else ""

    message = (
        f"{status_icon} {timestamp} {status_text}.{oncall_mention}\n"
        f"{report_link}{analysis_note}\n"
        f"```TestName: {test_report_name} \nTestEnv: {test_env} \nRun Details: {run_detail} \nTest Config Note: {test_config_comment} \nScript: python bot_tests/okta_one_udp/run_argo_pipeline_tests.py \nTest Code Repo: https://github.com/atko-bt/tdi-regression-tests-ai-agents```"
    )

    message_ts = SlackHelper.send_message_with_ts(channel_id=channel_id, message=message)
    if analysis_message and message_ts:
        SlackHelper.send_message_with_ts(
            channel_id=channel_id, message=analysis_message, thread_ts=message_ts,
        )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

_S3_REQUIRED_KEYS = [
    "S3_REPORT_BUCKET",
    "TEST_ENV",
    "CLOUDFRONT_SECRET_NAME",
]


def _derive_studio_base_url(env: str) -> str:
    """Studio URL convention: https://studio.one.{env}.atko.ai (prod drops the env segment)."""
    env = env.lower()
    return _STUDIO_URL_BY_ENV.get(env, _STUDIO_URL_BY_ENV["dev"])


def main() -> None:
    # 1. Resolve the correct secret from TEST_ENV so DEV and UAT always load the right
    #    per-env Studio credentials, regardless of whether SECRET_NAME_LOCATOR was set
    #    by the caller (ArgoCD post-sync hook / local dev).
    #
    #    Resolution order:
    #      a) SECRET_NAME_LOCATOR already set in env → respect it
    #      b) otherwise derive: Okta_One_UDP_{ENV}_Credentials
    env_lower = os.environ.get("TEST_ENV", "dev").lower()
    env_upper = env_lower.upper()
    derived_secret = f"Okta_One_UDP_{env_upper}_Credentials"
    secret_name = os.environ.get("SECRET_NAME_LOCATOR") or derived_secret
    os.environ["SECRET_NAME_LOCATOR"] = secret_name
    logger.info(
        "SECRET_NAME_LOCATOR: %s%s", secret_name,
        " (derived from TEST_ENV)" if secret_name == derived_secret else " (caller-set)",
    )

    SecretManagerHelper.load_secrets_to_env([secret_name])

    # STUDIO_BASE_URL: prefer what the secret/env provides, else derive from TEST_ENV.
    base_url = (
        os.environ.get("STUDIO_BASE_URL")
        or os.environ.get("BASE_URL")
        or _derive_studio_base_url(env_lower)
    )
    os.environ["STUDIO_BASE_URL"] = base_url
    logger.info("TEST_ENV: %s   STUDIO_BASE_URL: %s", env_lower, base_url)

    missing = [k for k in _S3_REQUIRED_KEYS if not os.environ.get(k)]
    if missing:
        logger.warning(
            "S3 upload keys not found in AWS secret (uploads will be skipped): %s",
            ", ".join(missing),
        )

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    _REPORTS_DIR.mkdir(exist_ok=True)
    rag_log = f"okta_one_udp_smoke_{env_lower}_{timestamp}.log"

    # 2. Run the single gate step (authenticated Studio RAG search).
    logger.info("Running okta_one_udp ArgoCD gate (Studio RAG smoke)…")
    rag_exit = _run_rag_smoke(base_url, rag_log)
    overall_exit = 0 if rag_exit == 0 else 1

    # 3. Upload the card report written by okta_one_udp/conftest.py::pytest_sessionfinish.
    report_url = _upload_report(_RAG_REPORT_HTML, timestamp)

    # 4. Slack notification.
    _send_slack_notification(
        passed=(overall_exit == 0),
        timestamp=timestamp,
        report_url=report_url,
        report_path=str(_REPORTS_DIR / _RAG_REPORT_HTML),
        log_path=str(_REPORTS_DIR / rag_log),
    )

    # 5. Summary
    print("\n--- Okta One UDP ArgoCD Gate Summary ---")
    print(f"Env:        {env_lower}   STUDIO_BASE_URL={base_url}")
    print(f"RAG smoke:  exit={rag_exit}   report=reports/{_RAG_REPORT_HTML}")
    print(f"Report URL: {report_url or '(not generated)'}")
    print(f"Result:     {'PASSED' if overall_exit == 0 else 'FAILED'}")

    sys.exit(overall_exit)


if __name__ == "__main__":
    main()
