"""Fast ArgoCD post-deploy smoke gate for the okta_one bot (env-agnostic).

Invoked by the ArgoCD post-sync hook (a K8s Job manifest in the GitOps/deploy repo)
via the Docker image, the same way external_cs runs its gate:

    TEST_ENV=uat python bot_tests/okta_one/run_argo_pipeline_tests.py

TEST_ENV is the only required knob. Everything else (which AWS secret, BASE_URL, the
S3 report path, report names) derives from it, so DEV and UAT run the same code path.

SCOPE — deliberately narrower than external_cs (per the "Beta - Okta_one Test Plan",
Confluence §1/§2): the ArgoCD lane runs ONLY the per-PR smoke —

  1. P0 UI flows  — smoke/test_p0_smoke.py (the ONE authenticated step: a single Okta
                    SSO login, the session cookie shared across P0-1/2/3).
  2. Unauth API   — smoke/test_api_smoke.py (no login → no MFA collision).

Load, evals, and jailbreak are intentionally kept OUT of this lane — they live in the
GitHub Actions nightly/on-demand lane. The two steps above run IN PARALLEL (only step 1
logs in), exits non-zero if either fails — the signal a promotion can gate on. 3-5 min cap.

Reports (pytest-html, with screenshots/logs embedded by the smoke conftest) are uploaded
to S3/CloudFront; pass/fail + links go to Slack.
"""

import concurrent.futures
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
sys.path.insert(0, str(_HERE))                    # bot_tests/okta_one/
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
_SMOKE_TIMEOUT_S = 300  # 5-min hard cap (Confluence §2)


# ---------------------------------------------------------------------------
# Gate step 1 — P0 UI smoke (login + chat) — the one authenticated step
# ---------------------------------------------------------------------------

_UI_MAX_ATTEMPTS = 3   # total tries (initial + 2 retries)
_UI_RETRY_WAIT_S = 5   # seconds between retries (lets SSO/TOTP transients settle)


def _run_ui(base_url: str, log_name: str) -> int:
    """Run the P0 UI smoke (P0-1/2/3) via pytest. Returns pytest exit code.

    Retries up to _UI_MAX_ATTEMPTS on failure — Okta SSO login and the cookie
    handshake fail intermittently (TOTP timing, transient redirects); a single
    retry clears most without masking a real regression. The session-scoped login
    fixture logs in once per invocation and shares the cookie across P0-1/2/3.
    """
    import time

    ui_target = str(_HERE / "smoke" / "test_p0_smoke.py")
    # The 5-min cap is enforced at the subprocess level (timeout=) rather than via
    # pytest's --timeout, which needs the pytest-timeout plugin (not a dependency here).
    cmd = [
        sys.executable, "-m", "pytest", ui_target,
        "-m", "p0 and smoke", "-v", "-s",
    ]
    sub_env = {
        **os.environ,
        "PLAYWRIGHT_HEADLESS": "1",
        "CI": "true",
        "BASE_URL": base_url,
    }
    logger.info("[ui] %s", " ".join(cmd))
    log_path = _REPORTS_DIR / log_name

    last_rc = 1
    for attempt in range(1, _UI_MAX_ATTEMPTS + 1):
        # Each attempt overwrites log_path — only the last attempt's output is kept,
        # mirroring how the pytest --html report is overwritten per attempt too.
        last_rc = run_with_log_capture(cmd, str(_REPO_ROOT), _SMOKE_TIMEOUT_S, log_path, env=sub_env)
        if last_rc == 124:
            logger.error("[ui] attempt %d/%d exceeded %ds cap", attempt, _UI_MAX_ATTEMPTS, _SMOKE_TIMEOUT_S)
        if last_rc == 0:
            if attempt > 1:
                logger.info("[ui] passed on attempt %d/%d", attempt, _UI_MAX_ATTEMPTS)
            return 0
        if attempt < _UI_MAX_ATTEMPTS:
            logger.warning(
                "[ui] attempt %d/%d failed (exit=%d) — retrying in %ds…",
                attempt, _UI_MAX_ATTEMPTS, last_rc, _UI_RETRY_WAIT_S,
            )
            time.sleep(_UI_RETRY_WAIT_S)

    logger.error("[ui] all %d attempts failed", _UI_MAX_ATTEMPTS)
    return last_rc


# ---------------------------------------------------------------------------
# Gate step 2 — unauth API smoke (no login required)
# ---------------------------------------------------------------------------

def _run_api_smoke(base_url: str, log_name: str) -> int:
    """Run the unauthenticated API smoke via pytest. Returns exit code.

    Needs no credentials, so it parallelizes with the authed UI step with no
    MFA collision. Validates session protection at the API layer (Confluence §2).
    """
    api_target = str(_HERE / "smoke" / "test_api_smoke.py")
    cmd = [
        sys.executable, "-m", "pytest", api_target,
        "-v", "-s",
    ]
    sub_env = {**os.environ, "BASE_URL": base_url}
    logger.info("[api] %s", " ".join(cmd))
    rc = run_with_log_capture(cmd, str(_REPO_ROOT), _SMOKE_TIMEOUT_S, _REPORTS_DIR / log_name, env=sub_env)
    if rc == 124:
        logger.error("[api] exceeded %ds cap", _SMOKE_TIMEOUT_S)
    return rc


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
        "--project-name", os.environ.get("PROJECT_NAME", "okta_one"),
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

def _send_slack_notification(passed: bool, timestamp: str, ui_url: str = "",
                             api_url: str = "", ui_report_path: str = "",
                             api_report_path: str = "", ui_log_path: str = "",
                             api_log_path: str = "") -> None:
    """Post a pass/fail summary to Slack via SlackHelper."""
    channel_id = os.environ.get("SLACK_CHANNEL_ID")
    if not channel_id:
        logger.warning("SLACK_CHANNEL_ID not set — skipping Slack notification.")
        return

    test_report_name = "Okta One PR Gate"
    test_env = os.environ.get("TEST_ENV", "dev").lower()
    import urllib.request
    try:
        host = urllib.request.urlopen("https://api.ipify.org", timeout=3).read().decode()
    except Exception:
        host = "unknown"
    _default_run_note = f"Run by {os.environ.get('USER', 'unknown')} from {host}"
    run_detail = os.environ.get("TEST_RUN_COMMENT", _default_run_note)
    test_config_comment = os.environ.get("TEST_CONFIG_COMMENT", "")

    ui_link = f"<{ui_url}|P0 UI Report>" if ui_url else "(no UI report)"
    api_link = f"<{api_url}|Unauth API Report>" if api_url else "(no API report)"
    status_icon = ":greentick:" if passed else ":red_circle:"
    status_text = "PR Gate Passed — safe to promote" if passed else "PR Gate Failed — DO NOT promote"

    oncall_mention = SlackHelper.oncall_mention_suffix(passed)

    analysis_message = ""
    if not passed:
        reports = [p for p in (ui_report_path, api_report_path) if p and Path(p).is_file()]
        logs = [p for p in (ui_log_path, api_log_path) if p and Path(p).is_file()]
        test_files = [
            str(_HERE / "smoke" / "test_p0_smoke.py"),
            str(_HERE / "smoke" / "test_api_smoke.py"),
        ]
        analysis = analyze_test_failure(
            reports=reports,
            logs=logs,
            test_files=test_files,
            context=(
                "This is the okta_one ArgoCD post-deploy PR gate: a P0 UI smoke "
                "(single Okta SSO login + chat flows) and an unauthenticated API "
                "smoke test, run in parallel with a 5-minute cap."
            ),
        )
        analysis_message = f"*Possible cause:* {analysis['message']}"

    analysis_note = "\n*LLM failure analysis available in thread* 🧵" if analysis_message else ""

    message = (
        f"{status_icon} {timestamp} {status_text}.{oncall_mention}\n"
        f"{ui_link} | {api_link}{analysis_note}\n"
        f"```TestName: {test_report_name} \nTestEnv: {test_env} \nRun Details: {run_detail} \nTest Config Note: {test_config_comment} \nScript: python bot_tests/okta_one/run_argo_pipeline_tests.py \nTest Code Repo: https://github.com/atko-bt/tdi-regression-tests-ai-agents```"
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


def _derive_base_url(env: str) -> str:
    """okta_one URL convention: https://one.{env}.atko.ai/ (prod drops the env segment)."""
    env = env.lower()
    if env == "prod":
        return "https://one.atko.ai/"
    return f"https://one.{env}.atko.ai/"


def main() -> None:
    # 1. Resolve the correct secret from TEST_ENV so DEV and UAT always load the right
    #    per-env account credentials, regardless of whether SECRET_NAME_LOCATOR was set
    #    by the caller (ArgoCD post-sync hook / local dev).
    #
    #    Resolution order:
    #      a) SECRET_NAME_LOCATOR already set in env → respect it
    #      b) otherwise derive: Okta_One_{ENV}_Credentials
    env_lower = os.environ.get("TEST_ENV", "dev").lower()
    env_upper = env_lower.upper()
    derived_secret = f"Okta_One_{env_upper}_Credentials"
    # Honor a caller-set SECRET_NAME_LOCATOR; otherwise derive it from TEST_ENV. Load the
    # RESOLVED name (not always the derived one) so an explicit override is not ignored.
    secret_name = os.environ.get("SECRET_NAME_LOCATOR") or derived_secret
    os.environ["SECRET_NAME_LOCATOR"] = secret_name
    logger.info(
        "SECRET_NAME_LOCATOR: %s%s", secret_name,
        " (derived from TEST_ENV)" if secret_name == derived_secret else " (caller-set)",
    )

    SecretManagerHelper.load_secrets_to_env([secret_name])

    # BASE_URL: prefer what the secret/env provides, else derive from TEST_ENV.
    base_url = os.environ.get("BASE_URL") or _derive_base_url(env_lower)
    os.environ["BASE_URL"] = base_url
    logger.info("TEST_ENV: %s   BASE_URL: %s", env_lower, base_url)

    missing = [k for k in _S3_REQUIRED_KEYS if not os.environ.get(k)]
    if missing:
        logger.warning(
            "S3 upload keys not found in AWS secret (uploads will be skipped): %s",
            ", ".join(missing),
        )

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    _REPORTS_DIR.mkdir(exist_ok=True)
    ui_log = f"okta_one_p0_ui_{env_lower}_{timestamp}.log"
    api_log = f"okta_one_api_smoke_{env_lower}_{timestamp}.log"

    # 2. Run the 2 gate steps IN PARALLEL.
    #    Only the UI step logs in (one Okta SSO + shared cookie); the API smoke is
    #    unauthenticated, so there is no concurrent-MFA collision.
    logger.info("Running okta_one ArgoCD gate (P0 UI + unauth API) in parallel…")
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        fut_ui = ex.submit(_run_ui, base_url, ui_log)
        fut_api = ex.submit(_run_api_smoke, base_url, api_log)
        ui_exit = fut_ui.result()
        api_exit = fut_api.result()

    overall_exit = 0 if (ui_exit == 0 and api_exit == 0) else 1

    # 3. Upload the enhanced HTML reports written by smoke/conftest.py::pytest_sessionfinish.
    #    The conftest writes fixed-name files (same pattern as external_cs gate):
    #      P0 UI   → reports/okta_one_p0_ui_report.html
    #      API     → reports/okta_one_api_smoke_report.html
    ui_enhanced = "okta_one_p0_ui_report.html"
    api_enhanced = "okta_one_api_smoke_report.html"
    ui_url = _upload_report(ui_enhanced, timestamp)
    api_url = _upload_report(api_enhanced, timestamp)

    # 4. Slack notification.
    _send_slack_notification(
        passed=(overall_exit == 0),
        timestamp=timestamp,
        ui_url=ui_url,
        api_url=api_url,
        ui_report_path=str(_REPORTS_DIR / ui_enhanced),
        api_report_path=str(_REPORTS_DIR / api_enhanced),
        ui_log_path=str(_REPORTS_DIR / ui_log),
        api_log_path=str(_REPORTS_DIR / api_log),
    )

    # 5. Summary
    print("\n--- Okta One ArgoCD Gate Summary ---")
    print(f"Env:        {env_lower}   BASE_URL={base_url}")
    print(f"P0 UI:      exit={ui_exit}   report=reports/{ui_enhanced}")
    print(f"Unauth API: exit={api_exit}   report=reports/{api_enhanced}")
    print(f"UI URL:     {ui_url or '(not generated)'}")
    print(f"API URL:    {api_url or '(not generated)'}")
    print(f"Result:     {'PASSED' if overall_exit == 0 else 'FAILED'}")

    sys.exit(overall_exit)


if __name__ == "__main__":
    main()
