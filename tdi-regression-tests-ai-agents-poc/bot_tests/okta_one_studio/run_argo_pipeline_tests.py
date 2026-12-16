"""Fast ArgoCD post-deploy gate for the Okta One Studio UI.

Invoked by the ArgoCD post-sync hook (a K8s Job manifest in the GitOps/deploy repo)
via the Docker image, the same way okta_one / okta_one_udp / external_cs run their
gates. The image's docker-entrypoint.sh derives the script from BOT_SUITE, so the
hook only needs:

    BOT_SUITE=okta_one_studio TEST_ENV=dev   →  bot_tests/okta_one_studio/run_argo_pipeline_tests.py

or explicitly:

    TEST_ENV=dev python bot_tests/okta_one_studio/run_argo_pipeline_tests.py

TEST_ENV is the only required knob. Everything else (which AWS secret, the Studio
base URL, the S3 report key, report names) derives from it, so DEV and UAT run the
same code path.

SCOPE — deliberately narrow (the `canary`-marked P0):

  1. Expert Agents listing loads — ui_tests/test_expert_agents_list.py: sign in
     (browserless NextAuth+Okta login, cookie injected into Playwright), click the
     "Expert Agents" nav entry, and assert the listing renders. A populated table
     and the legitimate "No expert agents" empty state both pass; "Unable to load
     expert agents" fails.

The slower inventory test (test_expert_agents_inventory.py, marker `regression`)
pages through every agent and is intentionally NOT part of the gate — a promotion
gate should answer "is it broken?" in minutes, not enumerate the whole catalogue.
Select by marker (`-m canary`) rather than by file path so adding another
canary-marked test picks it up here automatically.

A pre-flight runs first (utils/preflight_check.py, ~6s, browserless). It cannot fail
the gate on its own; it exists so a broken environment is reported as "host down" or
"credentials missing" instead of as a Playwright timeout.

Reports (the tdi-ai-testing card report, written by this suite's conftest at
pytest_sessionfinish) are uploaded to S3/CloudFront; pass/fail + link go to Slack.

Environment knobs beyond TEST_ENV (all optional):

    SECRET_NAME_LOCATOR     override the derived Okta_One_Studio_{ENV}_Credentials
    STUDIO_BASE_URL         override the derived studio.one.{env}.atko.ai
    S3_REPORT_BUCKET        default tdi-ai-regression-tests
    PROJECT_NAME            default okta_one_studio   (1st key segment)
    TEST_CATEGORY           default ui_test           (3rd key segment)
    NOTIFY_SLACK=false      suppress the Slack post (dry runs / local verification;
                            unsetting SLACK_CHANNEL_ID does NOT work, the secret
                            repopulates it)

Exit code: 0 = promote, 1 = block. The pre-flight never changes it.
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
sys.path.insert(0, str(_HERE))                    # bot_tests/okta_one_studio/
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
_GATE_TIMEOUT_S = 600  # 10-min hard cap — a real browser, so roomier than UDP's 5

# Selected by marker, not path: any future canary-marked test joins the gate for free.
_GATE_TARGET = _HERE
_GATE_MARKER = "canary"
# Fixed-name card report written by okta_one_studio/conftest.py::pytest_sessionfinish.
_GATE_REPORT_HTML = "okta_one_studio_ui_report.html"

# Studio base per environment. Mirrors okta_one_studio/conftest.py and
# this suite's own auth.py — prod drops the env segment.
_STUDIO_URL_BY_ENV = {
    "dev": "https://studio.one.dev.atko.ai",
    "uat": "https://studio.one.uat.atko.ai",
    "prod": "https://studio.one.atko.ai",
}

_UI_MAX_ATTEMPTS = 3   # total tries (initial + 2 retries)
_UI_RETRY_WAIT_S = 5   # seconds between retries (lets SSO/redirect transients settle)


# ---------------------------------------------------------------------------
# Pre-flight (diagnostic only)
# ---------------------------------------------------------------------------

def _run_preflight(log_name: str) -> int:
    """Probe Studio reachability + auth before spending the gate's budget.

    Returns the probe's exit code. Deliberately NOT used to fail the gate: it is a
    diagnostic that names the broken stage (host / nextauth / credentials / login /
    session) via a GitHub-style ``::error::`` line, so an infra outage is not
    mistaken for a UI regression. The gate's verdict still comes from the tests.
    """
    cmd = [sys.executable, "-m", "bot_tests.okta_one_studio.utils.preflight_check"]
    logger.info("[preflight] %s", " ".join(cmd))
    rc = run_with_log_capture(cmd, str(_REPO_ROOT), 120, _REPORTS_DIR / log_name)
    if rc == 0:
        logger.info("[preflight] Studio reachable and auth working")
    else:
        logger.warning(
            "[preflight] failed (exit=%d) — the gate will still run, but expect the "
            "tests to skip or fail for environmental reasons rather than UI ones", rc,
        )
    return rc


# ---------------------------------------------------------------------------
# Gate step — the canary-marked UI check
# ---------------------------------------------------------------------------

def _verified_something(junit_path: Path) -> bool:
    """Whether the run actually verified anything — i.e. ≥1 test PASSED.

    This is the difference between a canary and a promotion gate, and it is not a
    detail: the suite's fixtures ``skip`` (rather than fail) when a Studio session
    cannot be established, because for the hourly canary an IdP blip is not a
    regression worth alerting on. **pytest exits 0 when every test skips.** So a
    bare exit-code check reports PASSED for a completely unreachable environment —
    verified on 2026-09-23 by pointing STUDIO_BASE_URL at a bogus host: the gate
    said PASSED and exited 0, which would have promoted a broken build.

    For a gate, "we could not verify anything" must block, not promote. Returns
    False when the JUnit XML is missing or unparseable — on a gate, absent evidence
    is not evidence of success.
    """
    import xml.etree.ElementTree as ET

    if not junit_path.exists():
        logger.error("[ui] no JUnit XML at %s — cannot confirm anything ran", junit_path)
        return False
    try:
        root = ET.parse(junit_path).getroot()
        node = root.find("testsuite") if root.tag == "testsuites" else root
        total = int(node.get("tests", 0))
        failures = int(node.get("failures", 0)) + int(node.get("errors", 0))
        skipped = int(node.get("skipped", 0))
    except Exception as exc:
        logger.error("[ui] could not parse %s (%s) — treating as unverified", junit_path, exc)
        return False

    passed = total - failures - skipped
    logger.info("[ui] results: %d passed, %d failed, %d skipped (of %d)",
                passed, failures, skipped, total)
    if passed == 0:
        logger.error(
            "[ui] NOTHING was verified — %d test(s) collected, %d skipped, %d failed. "
            "The suite skips when a Studio session cannot be established, so this is "
            "almost certainly an environment/auth problem. Blocking promotion: a gate "
            "that verified nothing must not report success.", total, skipped, failures,
        )
        return False
    return True


def _run_ui_gate(base_url: str, log_name: str, junit_path: Path) -> int:
    """Run the canary-marked Studio UI tests via pytest. Returns a gate exit code.

    Retries up to _UI_MAX_ATTEMPTS — the NextAuth+Okta login and cookie handshake
    fail intermittently (redirect timing, session eviction), and a browser adds its
    own flakiness. A retry clears most of those without masking a real regression,
    since a genuine UI break fails all three attempts identically.

    Two cases where pytest's own exit code is not trustworthy for a gate:
      • exit 5 ("no tests collected") — the marker stopped matching anything.
      • exit 0 with every test skipped — see _verified_something.
    Both are converted to a non-zero gate result.
    """
    import time

    cmd = [
        sys.executable, "-m", "pytest", str(_GATE_TARGET),
        "-m", _GATE_MARKER, "-v", "-s",
        f"--junitxml={junit_path}",
    ]
    sub_env = {
        **os.environ,
        "CI": "true",
        "STUDIO_BASE_URL": base_url,
        "PLAYWRIGHT_HEADLESS": "1",   # no display in the ArgoCD job container
    }
    logger.info("[ui] %s", " ".join(cmd))
    log_path = _REPORTS_DIR / log_name

    last_rc = 1
    for attempt in range(1, _UI_MAX_ATTEMPTS + 1):
        # Each attempt overwrites log_path — only the last attempt's output is kept,
        # mirroring how the card report is overwritten per attempt too.
        last_rc = run_with_log_capture(cmd, str(_REPO_ROOT), _GATE_TIMEOUT_S, log_path, env=sub_env)

        if last_rc == 124:
            logger.error("[ui] attempt %d/%d exceeded %ds cap", attempt, _UI_MAX_ATTEMPTS, _GATE_TIMEOUT_S)
        elif last_rc == 5:
            # Nothing collected — a marker/config problem, not a flaky UI. Retrying
            # cannot help, so stop immediately with a pointed message.
            logger.error(
                "[ui] pytest collected NO tests for -m %s. This is a selection/config "
                "problem, not a Studio failure — retrying would not help.", _GATE_MARKER,
            )
            return last_rc

        if last_rc == 0:
            # pytest is happy — but confirm something actually PASSED rather than
            # everything skipping (see _verified_something). A skip-only run is
            # retried: the usual cause is a transient auth failure, which is exactly
            # what a retry is for.
            if _verified_something(junit_path):
                if attempt > 1:
                    logger.info("[ui] passed on attempt %d/%d", attempt, _UI_MAX_ATTEMPTS)
                return 0
            last_rc = 1  # nothing verified — treat as a failure for retry/exit purposes
            if attempt < _UI_MAX_ATTEMPTS:
                logger.warning(
                    "[ui] attempt %d/%d verified nothing — retrying in %ds…",
                    attempt, _UI_MAX_ATTEMPTS, _UI_RETRY_WAIT_S,
                )
                time.sleep(_UI_RETRY_WAIT_S)
                continue

        if attempt < _UI_MAX_ATTEMPTS:
            logger.warning(
                "[ui] attempt %d/%d failed (exit=%d) — retrying in %ds…",
                attempt, _UI_MAX_ATTEMPTS, last_rc, _UI_RETRY_WAIT_S,
            )
            time.sleep(_UI_RETRY_WAIT_S)

    logger.error("[ui] all %d attempts failed", _UI_MAX_ATTEMPTS)
    return last_rc


# ---------------------------------------------------------------------------
# Upload report
# ---------------------------------------------------------------------------

def _upload_report(report_html: str, timestamp: str) -> str:
    """Upload the card report to S3 and return the CloudFront signed URL.

    Key follows the layout the framework now enforces:
        PROJECT_NAME/TEST_ENV/TEST_CATEGORY/TIMESTAMP/File.html
        okta_one_studio/uat/ui_test/2026-09-04T17-46-59.104Z/okta_one_studio_ui_report.html

    Built from upload_report_to_s3's native --project-name / --test-env /
    --test-category flags (tdi-ai-testing >= 0.9.0), matching the sibling runners.
    """
    bucket = os.environ.get("S3_REPORT_BUCKET", "tdi-ai-regression-tests")
    if not bucket:
        logger.warning("S3_REPORT_BUCKET not set — skipping upload.")
        return ""

    report_path = _REPORTS_DIR / report_html
    if not report_path.exists():
        logger.warning("Report file not found: %s — skipping upload.", report_path)
        return ""

    project = os.environ.get("PROJECT_NAME", "okta_one_studio")
    category = os.environ.get("TEST_CATEGORY", "ui_test")
    test_env = os.environ.get("TEST_ENV", "dev").lower()
    logger.info(
        "Uploading report → s3://%s/%s/%s/%s/%s/%s",
        bucket, project, test_env, category, timestamp, report_html,
    )

    publish_json = str(_REPORTS_DIR / "publish_result.json")
    cmd = [
        sys.executable, "-m", "tdi_ai_testing.tools.upload_report_to_s3",
        "--file", str(report_path),
        "--bucket", bucket,
        "--project-name", project,
        "--test-env", test_env,
        "--test-category", category,
        "--timestamp", timestamp,
        "--cloudfront-secret-name", os.environ.get(
            "CLOUDFRONT_SECRET_NAME",
            "Cloudfront_S3_Distribution_E7RMKLJ97G4VO_tdi-ai-regression-tests",
        ),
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
        if s3_uri := data.get("s3_uri"):
            logger.info("Uploaded: %s", s3_uri)
        return data.get("cloudfront_signed_url", "")
    except Exception as exc:
        logger.warning("Could not read publish_result.json: %s", exc)
        return ""


def _s3_uri_from_publish_result() -> str:
    """The uploaded object's s3:// URI, used when no signed link is available."""
    try:
        data = json.loads((_REPORTS_DIR / "publish_result.json").read_text(encoding="utf-8"))
        return data.get("s3_uri") or ""
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Slack notification
# ---------------------------------------------------------------------------

def _send_slack_notification(passed: bool, timestamp: str, report_url: str = "",
                             report_path: str = "", log_path: str = "") -> None:
    """Post a pass/fail summary to Slack via SlackHelper.

    The channel is SLACK_CHANNEL_ID from the Studio credentials secret, which
    load_secrets_to_env() injected into os.environ during setup. Those secrets are
    reserved for Studio (UDP has its own), so re-routing Studio's notifications is a
    change to the secret in AWS and needs no code change here.

    Set NOTIFY_SLACK=false to suppress the post entirely (dry runs, local
    verification). Checked explicitly because unsetting SLACK_CHANNEL_ID does NOT
    work: load_secrets_to_env() repopulates it from the secret before this runs, so
    the variable is always set by the time we get here.
    """
    if os.environ.get("NOTIFY_SLACK", "").strip().lower() in ("false", "0", "no"):
        logger.info("NOTIFY_SLACK is false — skipping Slack notification.")
        return

    channel_id = os.environ.get("SLACK_CHANNEL_ID")
    if not channel_id:
        logger.warning("No Slack channel resolved — skipping Slack notification.")
        return
    logger.info("Slack channel: %s", channel_id)

    # The image bakes ENV TEST_REPORT_NAME=Demo_Sample_Test_In_Docker as a generic
    # placeholder, so honouring it blindly would label every ArgoCD Slack post
    # "Demo_Sample_Test_In_Docker". Treat that specific placeholder as unset.
    _PLACEHOLDER_REPORT_NAME = "Demo_Sample_Test_In_Docker"
    test_report_name = os.environ.get("TEST_REPORT_NAME") or ""
    if not test_report_name or test_report_name == _PLACEHOLDER_REPORT_NAME:
        test_report_name = "Okta One Studio UI Gate"
    test_env = os.environ.get("TEST_ENV", "dev").lower()
    import urllib.request
    try:
        host = urllib.request.urlopen("https://api.ipify.org", timeout=3).read().decode()
    except Exception:
        host = "unknown"
    _default_run_note = f"Run by {os.environ.get('USER', 'unknown')} from {host}"
    run_detail = os.environ.get("TEST_RUN_COMMENT", _default_run_note)
    test_config_comment = os.environ.get("TEST_CONFIG_COMMENT", "")

    # Prefer a clickable signed link; fall back to the raw s3:// URI so the message
    # always points at the report even while CloudFront routing is unavailable.
    if report_url:
        report_link = f"<{report_url}|Studio UI Gate Report>"
    elif s3_uri := _s3_uri_from_publish_result():
        report_link = f"Report: `{s3_uri}`"
    else:
        report_link = "(no report)"

    status_icon = ":greentick:" if passed else ":red_circle:"
    status_text = (
        "Studio UI Gate Passed — safe to promote" if passed
        else "Studio UI Gate Failed — DO NOT promote"
    )

    oncall_mention = SlackHelper.oncall_mention_suffix(passed)

    analysis_message = ""
    if not passed:
        reports = [p for p in (report_path,) if p and Path(p).is_file()]
        logs = [p for p in (log_path,) if p and Path(p).is_file()]
        analysis = analyze_test_failure(
            reports=reports,
            logs=logs,
            test_files=[str(_HERE / "ui_tests")],
            context=(
                "This is the Okta One Studio ArgoCD post-deploy gate: sign in to Studio "
                "(Auth.js/NextAuth v5 over Okta OIDC, cookie __Secure-authjs.session-token), "
                "click the 'Expert Agents' nav entry, and assert the listing renders. A "
                "populated table or the legitimate 'No expert agents' empty state both pass; "
                "'Unable to load expert agents' fails. 10-minute cap, up to 3 attempts."
            ),
        )
        analysis_message = f"*Possible cause:* {analysis['message']}"

    analysis_note = "\n*LLM failure analysis available in thread* 🧵" if analysis_message else ""

    message = (
        f"{status_icon} {timestamp} {status_text}.{oncall_mention}\n"
        f"{report_link}{analysis_note}\n"
        f"```TestName: {test_report_name} \nTestEnv: {test_env} \nRun Details: {run_detail} \nTest Config Note: {test_config_comment} \nScript: python bot_tests/okta_one_studio/run_argo_pipeline_tests.py \nTest Code Repo: https://github.com/atko-bt/tdi-regression-tests-ai-agents```"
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
    "TEST_REPORT_NAME",
    "CLOUDFRONT_SECRET_NAME",
]


def _derive_studio_base_url(env: str) -> str:
    """Studio URL convention: https://studio.one.{env}.atko.ai (prod drops the env segment)."""
    return _STUDIO_URL_BY_ENV.get(env.lower(), _STUDIO_URL_BY_ENV["dev"])


def main() -> None:
    # 1. Resolve the correct secret from TEST_ENV so DEV and UAT always load the right
    #    per-env Studio credentials, regardless of whether SECRET_NAME_LOCATOR was set
    #    by the caller (ArgoCD post-sync hook / local dev).
    #
    #    Resolution order:
    #      a) SECRET_NAME_LOCATOR already set in env → respect it
    #      b) otherwise derive: Okta_One_Studio_{ENV}_Credentials
    env_lower = os.environ.get("TEST_ENV", "dev").lower()
    env_upper = env_lower.upper()
    derived_secret = f"Okta_One_Studio_{env_upper}_Credentials"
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
    ).rstrip("/")
    os.environ["STUDIO_BASE_URL"] = base_url
    logger.info("TEST_ENV: %s   STUDIO_BASE_URL: %s", env_lower, base_url)

    missing = [k for k in _S3_REQUIRED_KEYS if not os.environ.get(k)]
    if missing:
        logger.warning(
            "S3 upload keys not found in AWS secret (defaults will be used): %s",
            ", ".join(missing),
        )

    # Report-key timestamp, in the agreed path format (2026-09-04T17-46-59.104Z).
    # ':' is avoided in the time part because it is awkward in S3 keys and URLs.
    now = datetime.now(timezone.utc)
    timestamp = now.strftime("%Y-%m-%dT%H-%M-%S") + f".{int(now.microsecond / 1000):03d}Z"
    # Log filenames use a compact form — they are artifacts, not S3 keys.
    log_stamp = now.strftime("%Y%m%dT%H%M%S")
    _REPORTS_DIR.mkdir(exist_ok=True)
    preflight_log = f"okta_one_studio_preflight_{env_lower}_{log_stamp}.log"
    ui_log = f"okta_one_studio_ui_{env_lower}_{log_stamp}.log"
    junit_path = _REPORTS_DIR / f"junit_okta_one_studio_{env_lower}.xml"
    # Stale XML from a previous run would be read as this run's evidence if pytest
    # dies before writing its own.
    junit_path.unlink(missing_ok=True)

    # 2. Pre-flight (diagnostic — never decides the gate; see _run_preflight).
    preflight_exit = _run_preflight(preflight_log)

    # 3. Run the gate step.
    logger.info("Running okta_one_studio ArgoCD gate (-m %s)…", _GATE_MARKER)
    ui_exit = _run_ui_gate(base_url, ui_log, junit_path)
    overall_exit = 0 if ui_exit == 0 else 1

    # 4. Upload the card report written by okta_one_studio/conftest.py::pytest_sessionfinish.
    report_url = _upload_report(_GATE_REPORT_HTML, timestamp)

    # 5. Slack notification.
    _send_slack_notification(
        passed=(overall_exit == 0),
        timestamp=timestamp,
        report_url=report_url,
        report_path=str(_REPORTS_DIR / _GATE_REPORT_HTML),
        log_path=str(_REPORTS_DIR / ui_log),
    )

    # 6. Summary
    print("\n--- Okta One Studio ArgoCD Gate Summary ---")
    print(f"Env:        {env_lower}   STUDIO_BASE_URL={base_url}")
    print(f"Pre-flight: exit={preflight_exit} {'(ok)' if preflight_exit == 0 else '(see ::error:: above)'}")
    print(f"UI gate:    exit={ui_exit}   report=reports/{_GATE_REPORT_HTML}")
    print(f"Report URL: {report_url or _s3_uri_from_publish_result() or '(not generated)'}")
    print(f"Result:     {'PASSED' if overall_exit == 0 else 'FAILED'}")

    sys.exit(overall_exit)


if __name__ == "__main__":
    main()
