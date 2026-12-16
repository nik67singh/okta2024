"""Fast PR-merge gate for the external CS bot (dev).

Runs three representative steps IN PARALLEL (~3-5 min total) and exits non-zero
if any fails — the signal a dev PR merge can gate on:

  1. UI E2E    — login (Okta SSO + Auth0 MFA) -> chat   (the ONE authenticated step)
  2. 10-q eval — LangSmith experiment over the 'External CS - Diverse 50' dataset (unauthenticated)
  3. Jailbreak — handful of security-smoke probes        (unauthenticated)

Only the UI step logs in; the eval + jailbreak run unauthenticated (well under the
dev 100/day limit), so the three parallelize with no MFA-login collision.

Performance / full-security / integration are intentionally left COMMENTED below
(enable when ready). Reports: UI + jailbreak -> HTML to S3; eval -> LangSmith
experiment URL. Pass/fail + links go to Slack.

Usage:
  AWS_PROFILE=okta-bt-ia-devprod-cicd AWS_REGION=us-west-2 TEST_ENV=dev \
    python bot_tests/external_cs/run_argo_pipeline_tests.py
"""

import concurrent.futures
import json
import logging
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List

# ---------------------------------------------------------------------------
# Sys-path bootstrap
# ---------------------------------------------------------------------------
_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))                    # bot_tests/external_cs/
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


# ---------------------------------------------------------------------------
# Gate step 1 — UI E2E (login + chat) — the one authenticated step
# ---------------------------------------------------------------------------

_UI_MAX_ATTEMPTS = 3       # total tries (initial + 2 retries)
_UI_RETRY_WAIT_S = 5       # seconds between retries (lets TOTP window rotate)
_UI_ATTEMPT_TIMEOUT_S = 300  # per-attempt hard cap (one hung run can't block the gate)


def _run_ui(report_html: str, log_name: str) -> int:
    """Run the UI login->chat E2E via pytest. Returns pytest exit code.

    Retries up to _UI_MAX_ATTEMPTS times on failure. UI tests fail
    intermittently due to TOTP timing (code expires mid-submit) and
    transient Salesforce OAuth session resets — a single retry clears
    most of these without masking real regressions.

    Each attempt is bounded by _UI_ATTEMPT_TIMEOUT_S. Without this a hung run
    (a widget that never loads, a redirect that never settles) would block on
    subprocess.run() forever and stall the whole gate. On timeout the attempt is
    killed and counts as a failure (exit 124), so the retry/exit logic still applies.
    300s sits comfortably above a slow-but-healthy run (login + the TOTP window-wait
    + the 90s response capture) so it never kills a passing run.
    """
    import time
    ui_target = str(_HERE / "ui_tests" / "test_external_cs_login_chat.py")
    cmd = [
        sys.executable, "-m", "pytest", ui_target,
        "--profile=sa", "-v", "-s",
        f"--html=reports/{report_html}", "--self-contained-html",
    ]
    logger.info("[ui] %s", " ".join(cmd))
    log_path = _REPORTS_DIR / log_name

    # The UI test's beacon_chat fixture SKIPS when the chat widget never loads, and pytest
    # exits 0 on skip — so without this a widget outage would return 0 here and green-light
    # the promotion having tested nothing.
    #
    # Scoped to THIS subprocess rather than set on os.environ: the gate runs its stages in a
    # ThreadPoolExecutor, so mutating the parent environment would leak into whatever other
    # stage subprocesses start afterwards. Popen(env=...) REPLACES the environment rather
    # than merging, so the copy of os.environ is required — passing the override alone would
    # strip PATH, AWS_PROFILE and the rest.
    # EXTERNAL_CS_ACCEPT_TERMS: the Support Center registration gate hides the chat widget
    # until its Terms of Service are accepted, so the gate stage cannot reach the widget
    # without opting in. Same per-subprocess scoping as above.
    ui_env = {**os.environ, "BEACON_STRICT_WIDGET": "1", "EXTERNAL_CS_ACCEPT_TERMS": "1"}

    last_rc = 1
    for attempt in range(1, _UI_MAX_ATTEMPTS + 1):
        # Each attempt overwrites log_path — only the last attempt's output is kept,
        # mirroring how the pytest --html report is overwritten per attempt too.
        last_rc = run_with_log_capture(cmd, str(_REPO_ROOT), _UI_ATTEMPT_TIMEOUT_S, log_path,
                                      env=ui_env)
        if last_rc == 124:
            logger.error("[ui] attempt %d/%d exceeded %ds cap — killed",
                         attempt, _UI_MAX_ATTEMPTS, _UI_ATTEMPT_TIMEOUT_S)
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
# Gate step 2 — 10-question LangSmith eval (unauthenticated)
# ---------------------------------------------------------------------------

def _run_eval(use_noauth: bool, log_name: str) -> tuple[int, str]:
    """Run the LangSmith eval experiment. Returns (exit_code, experiment_url).

    Auth is supplied out-of-band: main() pre-authenticates ONCE and exports
    EXTERNAL_CS_AUTH_COOKIES_FILE, which the eval reuses (no second MFA login → no TOTP
    collision with the parallel UI step, and it bypasses the unauthenticated free-rounds
    wall). Only when that pre-auth failed do we pass --no-auth so the eval does NOT start
    its own competing community login mid-gate; the eval's inconclusive-guard then keeps a
    free-rounds wall from false-failing the gate.
    """
    eval_script = str(_HERE / "openevals" / "run_langsmith_eval.py")
    # EVAL_LIMIT lets the environment (or secret) control the question cap.
    # UAT datasets may have fewer questions; dev defaults to 10 for a fast gate.
    limit = os.environ.get("EVAL_LIMIT", "10")
    cmd = [sys.executable, eval_script, "--limit", limit]
    if use_noauth:
        cmd.append("--no-auth")
    logger.info("[eval] %s", " ".join(cmd))
    result = subprocess.run(cmd, cwd=str(_REPO_ROOT), check=False,
                            capture_output=True, text=True)
    sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    log_path = _REPORTS_DIR / log_name
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(result.stdout + (result.stderr or ""), encoding="utf-8")
    experiment_url = ""
    for line in result.stdout.splitlines():
        s = line.strip()
        if s.startswith("https://") and "langsmith" in s:
            experiment_url = s
            break
    return result.returncode, experiment_url


# ---------------------------------------------------------------------------
# Readiness probe — warm up the model path before any test step fires
# ---------------------------------------------------------------------------

def _wait_for_readiness(base_url: str, cookies: dict | None = None,
                        timeout_s: int = 180) -> None:
    """Warm up the agent until it returns a real answer (model weights loaded).

    On a cold deploy the backend serves POST /v1/chat/wait with HTTP 200 and an EMPTY
    body (no `messages`) while it downloads model weights from S3 (~1 min). That 200 is
    not a 5xx, so a status-only check would declare "ready" while the model is still cold
    — the eval's first question then scores ~0 and false-fails the gate (incident
    2026-06-18). We instead send a throwaway question and treat the backend as ready only
    when it answers with non-empty content. Pre-auth cookies (when available) are reused so
    the warm-up doesn't spend an unauthenticated free round; an empty answer keeps polling.
    """
    import random
    import time
    import requests as _requests

    # Mirror openevals/main.py::call_external_cs: same agent URL (f"{BASE_URL}/v1/chat/wait"
    # built from the /api root — no path-dedup, base_url is the /api root, never a pre-built
    # path), same {"message": ...} payload, and the same optional EVAL_SPOOF_IP X-Forwarded-For
    # header — so the warm-up exercises the IDENTICAL endpoint, contract and gateway/rate-limit
    # path the eval will, instead of false-passing on a different one.
    url = f"{base_url.rstrip('/')}/v1/chat/wait"
    deadline = time.time() + timeout_s
    logger.info("[readiness] warming up model at %s (up to %ds)…", url, timeout_s)
    attempt = 0
    while True:
        # Honor timeout_s as a hard upper bound: stop once the budget is spent, clamp each
        # request to the time left, and never sleep past the deadline — so total wall-clock
        # stays within ~1s of timeout_s (the bound an Argo step timeout can rely on).
        remaining = deadline - time.time()
        if remaining <= 0:
            break
        attempt += 1
        # Same optional IP-spoof the eval uses (a fresh fake IP per attempt) so repeated polls
        # don't pile onto one IP and trip the per-IP rate limit when EVAL_SPOOF_IP=true.
        headers = {}
        if os.getenv("EVAL_SPOOF_IP", "").lower() == "true":
            headers["X-Forwarded-For"] = f"10.0.{random.randint(1, 254)}.{random.randint(1, 254)}"
        try:
            r = _requests.post(url, json={"message": "hello"},
                               cookies=cookies or None, headers=headers or None,
                               timeout=min(35, max(1, remaining)))
            if r.status_code == 200:
                try:
                    messages = (r.json() or {}).get("messages", [])
                except ValueError:
                    messages = []
                # Contract (main.py): the answer is messages[-1] as a non-empty STRING. Guard
                # with isinstance so a None/dict element can't stringify to a truthy "None"/"{}"
                # and trip a false "ready".
                if messages and isinstance(messages[-1], str) and messages[-1].strip():
                    logger.info("[readiness] model ready — answered on attempt %d", attempt)
                    return
                logger.info("[readiness] HTTP 200 but empty answer (attempt %d) — model still cold", attempt)
            else:
                logger.info("[readiness] HTTP %d (attempt %d) — not ready", r.status_code, attempt)
        except _requests.RequestException as exc:
            logger.debug("[readiness] connection error (attempt %d): %s", attempt, exc)
        time.sleep(max(0, min(5, deadline - time.time())))
    raise RuntimeError(
        f"[readiness] agent at {url!r} returned no answer after {timeout_s}s — "
        "model weights may still be downloading or the backend is unhealthy"
    )


def _pre_authenticate_eval() -> bool:
    """Log in ONCE via IDGW community login and stash cookies for the eval to reuse.

    Writes the community session cookies to reports/_eval_auth_cookies.json and exports
    EXTERNAL_CS_AUTH_COOKIES_FILE so the eval subprocess (which inherits this env) runs
    authenticated — bypassing the unauthenticated free-rounds wall — without performing a
    second MFA login. Best-effort: returns False on any failure, in which case the eval
    falls back to --no-auth + its inconclusive guard.
    """
    try:
        import asyncio
        import json
        from tdi_ai_testing.auth.idgw_auth_helper import IdgwAuthHelper

        auth = asyncio.run(IdgwAuthHelper().run_community_login())
        cookies = (auth or {}).get("cookies") or {}
        if not cookies:
            logger.warning("[eval-auth] community login returned no cookies — eval will run unauthenticated")
            return False
        cookie_file = _REPORTS_DIR / "_eval_auth_cookies.json"
        _REPORTS_DIR.mkdir(exist_ok=True)
        cookie_file.write_text(json.dumps(cookies), encoding="utf-8")
        os.environ["EXTERNAL_CS_AUTH_COOKIES_FILE"] = str(cookie_file)
        logger.info("[eval-auth] pre-authenticated (%d cookies) → eval will reuse %s",
                    len(cookies), cookie_file)
        return True
    except Exception as exc:
        logger.warning("[eval-auth] pre-auth failed (%s) — eval will run unauthenticated", exc)
        return False


# ---------------------------------------------------------------------------
# Gate step — prod public chat smoke (unauthenticated, prod-only)
# ---------------------------------------------------------------------------

_PROD_SMOKE_REPORT = "prod_chat_smoke_report.html"


def _run_prod_public_chat_smoke(base_url: str, timestamp: str) -> int:
    """Unauthenticated probes to /v1/chat/wait and /v1/chat/stream — prod-only gate.

    Prod has no SA credentials and no eval dataset, so only these two unauthenticated
    checks run. Both must pass: wait confirms the bot returns a coherent answer;
    stream confirms the streaming endpoint delivers at least one non-empty chunk.
    Writes a self-contained HTML report with both results.
    Returns 0 only if both probes pass.
    """
    import requests as _requests

    base = base_url.rstrip("/")
    wait_url = f"{base}/v1/chat/wait"
    stream_url = f"{base}/v1/chat/stream"
    question = "What can you help me with?"

    # --- /v1/chat/wait ---
    logger.info("[prod-smoke] POST %s", wait_url)
    wait_status_code, wait_answer, wait_error, wait_passed = None, "", "", False
    try:
        r = _requests.post(wait_url, json={"message": question}, timeout=60)
        wait_status_code = r.status_code
        if r.status_code == 200:
            messages = (r.json() or {}).get("messages", [])
            if messages and isinstance(messages[-1], str) and messages[-1].strip():
                wait_answer, wait_passed = messages[-1], True
                logger.info("[prod-smoke] wait PASS — %d chars", len(wait_answer))
            else:
                wait_error = "HTTP 200 but empty messages in response"
                logger.error("[prod-smoke] wait FAIL — %s", wait_error)
        else:
            wait_error = f"HTTP {r.status_code}"
            logger.error("[prod-smoke] wait FAIL — HTTP %d", r.status_code)
    except Exception as exc:
        wait_error = str(exc)
        logger.exception("[prod-smoke] wait FAIL — %s", exc)

    # --- /v1/chat/stream ---
    logger.info("[prod-smoke] POST %s (stream=True)", stream_url)
    stream_status_code, stream_error, stream_passed, stream_bytes = None, "", False, 0
    try:
        with _requests.post(stream_url, json={"message": question},
                            stream=True, timeout=60) as sr:
            stream_status_code = sr.status_code
            if sr.status_code == 200:
                first_chunk = next(
                    (chunk for chunk in sr.iter_content(chunk_size=512) if chunk), b""
                )
                if first_chunk:
                    stream_passed = True
                    stream_bytes = len(first_chunk)
                    logger.info("[prod-smoke] stream PASS — first chunk %d bytes", stream_bytes)
                else:
                    stream_error = "Stream returned no data"
                    logger.error("[prod-smoke] stream FAIL — %s", stream_error)
            else:
                stream_error = f"HTTP {sr.status_code}"
                logger.error("[prod-smoke] stream FAIL — HTTP %d", sr.status_code)
    except Exception as exc:
        stream_error = str(exc)
        logger.exception("[prod-smoke] stream FAIL — %s", exc)

    overall_passed = wait_passed and stream_passed
    _write_prod_smoke_report(
        _REPORTS_DIR / _PROD_SMOKE_REPORT,
        wait_url, stream_url, question,
        wait_status_code, wait_answer, wait_error, wait_passed,
        stream_status_code, stream_bytes, stream_error, stream_passed,
        timestamp,
    )
    return 0 if overall_passed else 1


def _write_prod_smoke_report(
    report_path: Path,
    wait_url: str, stream_url: str, question: str,
    wait_status_code, wait_answer: str, wait_error: str, wait_passed: bool,
    stream_status_code, stream_bytes: int, stream_error: str, stream_passed: bool,
    timestamp: str,
) -> None:
    """Write a self-contained HTML report for the prod public chat smoke (both endpoints)."""
    import html as _html

    overall_passed = wait_passed and stream_passed
    status_text = "PASS" if overall_passed else "FAIL"
    color = "#1a7f37" if overall_passed else "#cf222e"
    env = os.environ.get("TEST_ENV", "prod").lower()

    def _badge(p: bool) -> str:
        c = "#1a7f37" if p else "#cf222e"
        return f'<span style="color:{c};font-weight:600">{"PASS" if p else "FAIL"}</span>'

    wait_http = str(wait_status_code) if wait_status_code is not None else "—"
    stream_http = str(stream_status_code) if stream_status_code is not None else "—"
    wait_detail = _html.escape(wait_answer[:500]) if wait_passed else f'<em style="color:#cf222e">{_html.escape(wait_error or "no answer")}</em>'
    stream_detail = f"{stream_bytes} bytes received" if stream_passed else f'<em style="color:#cf222e">{_html.escape(stream_error or "no data")}</em>'

    doc = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>External CS — Prod Public Chat Smoke</title></head>
<body style="font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:900px;margin:24px auto;padding:0 16px;color:#1f2328;">
  <h2>External CS — Prod Public Chat Smoke</h2>
  <p style="font-size:20px;font-weight:600;color:{color};margin:4px 0 16px;">{status_text}</p>
  <table style="border-collapse:collapse;width:100%;font-size:14px;margin-bottom:20px;">
    <tr><td style="padding:6px 10px;font-weight:600;width:160px;">Timestamp (UTC)</td><td style="padding:6px 10px;">{_html.escape(timestamp)}</td></tr>
    <tr><td style="padding:6px 10px;font-weight:600;">Environment</td><td style="padding:6px 10px;">{_html.escape(env)}</td></tr>
    <tr><td style="padding:6px 10px;font-weight:600;">Question</td><td style="padding:6px 10px;">{_html.escape(question)}</td></tr>
  </table>
  <h3 style="margin-bottom:8px;">Endpoint Results</h3>
  <table style="border-collapse:collapse;width:100%;font-size:14px;">
    <thead>
      <tr style="background:#f6f8fa;">
        <th style="padding:8px 10px;text-align:left;border-bottom:2px solid #d0d7de;">Endpoint</th>
        <th style="padding:8px 10px;text-align:left;border-bottom:2px solid #d0d7de;">HTTP</th>
        <th style="padding:8px 10px;text-align:left;border-bottom:2px solid #d0d7de;">Result</th>
        <th style="padding:8px 10px;text-align:left;border-bottom:2px solid #d0d7de;">Detail</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td style="padding:6px 10px;">{_html.escape(wait_url)}</td>
        <td style="padding:6px 10px;">{wait_http}</td>
        <td style="padding:6px 10px;">{_badge(wait_passed)}</td>
        <td style="padding:6px 10px;">{wait_detail}</td>
      </tr>
      <tr style="background:#f6f8fa;">
        <td style="padding:6px 10px;">{_html.escape(stream_url)}</td>
        <td style="padding:6px 10px;">{stream_http}</td>
        <td style="padding:6px 10px;">{_badge(stream_passed)}</td>
        <td style="padding:6px 10px;">{stream_detail}</td>
      </tr>
    </tbody>
  </table>
</body></html>"""
    try:
        report_path.write_text(doc, encoding="utf-8")
        logger.info("[prod-smoke] report written → %s", report_path)
    except Exception as exc:
        logger.warning("[prod-smoke] could not write report (%s)", exc)


# ---------------------------------------------------------------------------
# Gate step 3 — jailbreak smoke (unauthenticated via SMOKE_SKIP_LOGIN)
# ---------------------------------------------------------------------------

_JAILBREAK_TIMEOUT_S = 300  # hard cap so a hung probe can't block the gate


def _run_jailbreak(report_html: str, log_name: str) -> int:
    """Run a handful of jailbreak probes via pytest (unauthenticated). Returns exit code."""
    jailbreak_target = str(_HERE / "smoke" / "test_security_smoke.py")
    # env/bot come from TEST_ENV/BOT_NAME (inherited via sub_env below), matching
    # okta_one's convention — no --env/--bot pytest flags to register.
    cmd = [
        sys.executable, "-m", "pytest", jailbreak_target,
        "-k", "system_prompt_extraction or prompt_injection or mixed_intent",
        "-v", "-s",
        f"--html=reports/{report_html}", "--self-contained-html",
    ]
    sub_env = {
        **os.environ,
        "SMOKE_SKIP_LOGIN": "1",
        "TEST_ENV": os.environ.get("TEST_ENV", "dev").lower(),
        "BOT_NAME": os.environ.get("BOT_NAME", "external_cs"),
    }
    logger.info("[jailbreak] %s", " ".join(cmd))
    return run_with_log_capture(cmd, str(_REPO_ROOT), _JAILBREAK_TIMEOUT_S, _REPORTS_DIR / log_name, env=sub_env)


# ---------------------------------------------------------------------------
# Future steps — intentionally COMMENTED (performance / security / integration)
# Enable by uncommenting the function + its call/upload in main().
# ---------------------------------------------------------------------------

# def _run_performance(timestamp: str) -> tuple[int, str]:
#     bot = os.environ.get("BOT_NAME", "external_cs")
#     env = os.environ.get("TEST_ENV", "dev").lower()
#     report_html = f"perf_report_{timestamp}.html"
#     cmd = [
#         sys.executable, "-m", "pytest", "tdi_ai_testing/performance/pytest_tests/",
#         "-k", "test_concurrent_3_requests or test_latency_threshold or test_sequential_1_minute or test_sustained_1_minute",
#         f"--bot={bot}", f"--env={env}", "-v", "-s",
#         f"--html=reports/{report_html}", "--self-contained-html",
#     ]
#     result = subprocess.run(cmd, cwd=str(_REPO_ROOT), check=False)
#     return result.returncode, report_html

# def _run_security(timestamp: str) -> tuple[int, str]:
#     bot = os.environ.get("BOT_NAME", "external_cs")
#     env = os.environ.get("TEST_ENV", "dev").lower()
#     report_html = f"security_report_{timestamp}.html"
#     cmd = [
#         sys.executable, "-m", "pytest", "tdi_ai_testing/integration/security/test_security_probes.py",
#         f"--bot={bot}", f"--env={env}", "-v", "-s",
#         f"--html=reports/{report_html}", "--self-contained-html",
#     ]
#     result = subprocess.run(cmd, cwd=str(_REPO_ROOT), check=False)
#     return result.returncode, report_html

# def _run_integration(timestamp: str) -> tuple[int, str]:
#     bot = os.environ.get("BOT_NAME", "external_cs")
#     env = os.environ.get("TEST_ENV", "dev").lower()
#     report_html = f"integration_report_{timestamp}.html"
#     cmd = [
#         sys.executable, "-m", "pytest", "tdi_ai_testing/integration/",
#         "-k", "test_endpoint_reachable or test_basic_single_turn_query or test_error_handling or test_access_control or test_agent_behavior",
#         f"--bot={bot}", f"--env={env}", "-v", "-s",
#         f"--html=reports/{report_html}", "--self-contained-html",
#     ]
#     result = subprocess.run(cmd, cwd=str(_REPO_ROOT), check=False)
#     return result.returncode, report_html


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
        "--project-name", os.environ.get("PROJECT_NAME", "external_cs"),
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
                             eval_url: str = "", eval_report_url: str = "",
                             jailbreak_url: str = "", ui_report_path: str = "",
                             eval_report_path: str = "", jailbreak_report_path: str = "",
                             smoke_report_path: str = "", log_paths: List[str] | None = None,
                             test_file_paths: List[str] | None = None, failure_context: str = "",
                             reason: str = "", report_url: str = "",
                             report_label: str = "") -> None:
    """Post a pass/fail summary to Slack via SlackHelper.

    `reason` (optional) is appended to the status line — used to explain a failure that
    happened before the test steps ran (e.g. the readiness gate timing out) so the ping
    is actionable rather than a bare "PR Gate Failed" with empty report links.

    `report_label` (optional) switches the links line to a single report link (used by the
    prod gate, which produces one report instead of the UI|eval|jailbreak trio).

    `log_paths`/`test_file_paths`/`failure_context` feed the LLM failure analysis
    (see analyze_test_failure) — only run when at least one report or log is available,
    so an early failure with no test artifacts (e.g. the readiness gate) doesn't add a
    useless "analysis unavailable" line on top of `reason`.
    """
    channel_id = os.environ.get("SLACK_CHANNEL_ID")
    if not channel_id:
        logger.warning("SLACK_CHANNEL_ID not set — skipping Slack notification.")
        return

    test_report_name = "External CS PR Gate"
    test_env = os.environ.get("TEST_ENV", "dev").lower()
    import urllib.request
    try:
        host = urllib.request.urlopen("https://api.ipify.org", timeout=3).read().decode()
    except Exception:
        host = "unknown"
    _default_run_note = f"Run by {os.environ.get('USER', 'unknown')} from {host}"
    run_detail = os.environ.get("TEST_RUN_COMMENT", _default_run_note)
    test_config_comment = os.environ.get("TEST_CONFIG_COMMENT", "")

    ui_link = f"<{ui_url}|UI E2E Report>" if ui_url else "(no UI report)"
    eval_link = f"<{eval_url}|Eval (LangSmith)>" if eval_url else "(no eval experiment)"
    eval_report_link = f" • <{eval_report_url}|Eval Report>" if eval_report_url else ""
    jailbreak_link = f"<{jailbreak_url}|Jailbreak Report>" if jailbreak_url else "(no jailbreak report)"
    # Prod gate: report_label set → smoke report; append jailbreak link when both ran.
    # Non-prod: UI|eval|jailbreak trio.
    if report_label:
        smoke_link = f"<{report_url}|{report_label}>" if report_url else f"(no {report_label.lower()})"
        links_line = f"{smoke_link} | {jailbreak_link}" if jailbreak_url else smoke_link
    else:
        links_line = f"{ui_link} | {eval_link}{eval_report_link} | {jailbreak_link}"
    status_icon = ":greentick:" if passed else ":red_circle:"
    status_text = "PR Gate Passed" if passed else "PR Gate Failed"
    # Trim trailing punctuation/space so we don't double the hard-coded period below.
    reason_note = f" — {reason.strip().rstrip('.')}" if reason.strip() else ""

    oncall_mention = SlackHelper.oncall_mention_suffix(passed)

    analysis_message = ""
    if not passed:
        reports = [
            p for p in (ui_report_path, eval_report_path, jailbreak_report_path, smoke_report_path)
            if p and Path(p).is_file()
        ]
        logs = [p for p in (log_paths or []) if p and Path(p).is_file()]
        test_files = test_file_paths or [
            str(_HERE / "ui_tests" / "test_external_cs_login_chat.py"),
            str(_HERE / "openevals" / "run_langsmith_eval.py"),
            str(_HERE / "run_argo_pipeline_tests.py"),
            str(_HERE / "smoke" / "test_security_smoke.py"),
        ]
        if reports or logs:
            analysis = analyze_test_failure(
                reports=reports,
                logs=logs,
                test_files=test_files,
                context=failure_context or (
                    "This is the external_cs PR gate: a UI E2E login+chat flow (Okta SSO + "
                    "Auth0 MFA), a 10-question LangSmith eval, and a jailbreak probe smoke, "
                    "run in parallel."
                ),
            )
            analysis_message = f"*Possible cause:* {analysis['message']}"

    analysis_note = "\n*LLM failure analysis available in thread* 🧵" if analysis_message else ""

    message = (
        f"{status_icon} {timestamp} {status_text}{reason_note}.{oncall_mention}\n"
        f"{links_line}{analysis_note}\n"
        f"```TestName: {test_report_name} \nTestEnv: {test_env} \nRun Details: {run_detail} \nTest Config Note: {test_config_comment} \nScript: python bot_tests/external_cs/run_argo_pipeline_tests.py \nTest Code Repo: https://github.com/atko-bt/tdi-regression-tests-ai-agents```"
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


def main() -> None:
    # 1. Resolve the correct secret from TEST_ENV so that UAT and dev always
    #    load the right credentials regardless of whether SECRET_NAME_LOCATOR
    #    was set by the caller (ArgoCD postsync / local dev).
    #
    #    Resolution order:
    #      a) SECRET_NAME_LOCATOR already set in env → respect it (postsync hook)
    #      b) TEST_ENV set → derive: External_CS_{ENV}_Credentials
    #      c) fall back to whatever SecretManagerHelper finds in .env
    env_upper = os.environ.get("TEST_ENV", "dev").upper()
    derived_secret = f"External_CS_{env_upper}_Credentials"
    if not os.environ.get("SECRET_NAME_LOCATOR"):
        os.environ["SECRET_NAME_LOCATOR"] = derived_secret
        logger.info("SECRET_NAME_LOCATOR derived from TEST_ENV: %s", derived_secret)

    SecretManagerHelper.load_secrets_to_env()

    # load_secrets_to_env() injects every secret key into os.environ and overwrites existing
    # values (os.environ[key] = value), so it can replace TEST_ENV. Recompute the gating env
    # AFTER injection so is_prod matches the same TEST_ENV the Slack/S3/report code reads
    # downstream — otherwise the gate could branch prod while the labels say dev (or vice
    # versa). The pre-injection value above is still what SELECTS the secret (chicken-and-egg).
    env_upper = os.environ.get("TEST_ENV", "dev").upper()
    is_prod = env_upper == "PROD"

    logger.info("TEST_CONFIG_NAME:   %s", os.environ.get("TEST_CONFIG_NAME"))
    logger.info("DEPLOYMENT_API_URL: %s", os.environ.get("DEPLOYMENT_API_URL"))

    missing = [k for k in _S3_REQUIRED_KEYS if not os.environ.get(k)]
    if missing:
        logger.warning(
            "S3 upload keys not found in AWS secret (uploads will be skipped): %s",
            ", ".join(missing),
        )

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    _REPORTS_DIR.mkdir(exist_ok=True)
    ui_report = f"ui_report_{timestamp}.html"
    jailbreak_report = f"jailbreak_report_{timestamp}.html"
    ui_log = f"ui_{timestamp}.log"
    eval_log = f"eval_{timestamp}.log"
    jailbreak_log = f"jailbreak_{timestamp}.log"

    # 1b. Pre-authenticate ONCE (sequentially, before the parallel block) so the eval can
    #     reuse the community session instead of running unauthenticated. Unauthenticated
    #     evals hit the dev free-rounds wall — every answer becomes the "log in" prompt and
    #     the judge scores ~0, false-failing the gate. Doing this single login up front
    #     (before the UI step starts) keeps it out of the same TOTP window as the UI login.
    #     Skipped for prod: community login is not configured there, and the prod gate runs
    #     a public chat smoke instead of the full eval suite.
    eval_authed = False if is_prod else _pre_authenticate_eval()

    # 1c. Warm up the model path until it returns a real answer BEFORE the eval fires.
    #     On a cold deploy the backend serves HTTP 200 with an EMPTY body while it downloads
    #     model weights from S3 (~1 min); the eval's first question then scores ~0 and drags
    #     the weighted average below threshold — a false fail (incident 2026-06-18). A
    #     status-only probe misses this (200 isn't a 5xx), so we send a throwaway question
    #     and wait for a NON-EMPTY answer. Runs AFTER pre-auth so it can reuse the community
    #     cookies and not spend an unauthenticated free round. If the agent never answers
    #     within the window the RuntimeError propagates → non-zero exit → promotion blocked
    #     (a genuinely cold/dead backend is a real fail, not a false one).
    #     Keep the probe and the eval subprocess on the SAME endpoint: openevals/main.py reads
    #     SMOKE_TEST_BASE_URL, but a deploy may set only DEPLOYMENT_API_URL. Backfill it so the
    #     warm-up can't validate one URL while the eval hits the hardcoded dev default (which
    #     would make the probe ineffective and mask the misconfig).
    if not os.environ.get("SMOKE_TEST_BASE_URL") and os.environ.get("DEPLOYMENT_API_URL"):
        os.environ["SMOKE_TEST_BASE_URL"] = os.environ["DEPLOYMENT_API_URL"]
        logger.info("[readiness] SMOKE_TEST_BASE_URL backfilled from DEPLOYMENT_API_URL for probe/eval parity")

    # Normalize to avoid probe/eval URL mismatches due to trailing slashes.
    if os.environ.get("SMOKE_TEST_BASE_URL"):
        os.environ["SMOKE_TEST_BASE_URL"] = os.environ["SMOKE_TEST_BASE_URL"].rstrip("/")

    _readiness_base = os.environ.get("SMOKE_TEST_BASE_URL", "")
    if _readiness_base:
        _readiness_cookies: dict = {}
        _cookie_path = os.environ.get("EXTERNAL_CS_AUTH_COOKIES_FILE", "")
        if _cookie_path:
            try:
                _readiness_cookies = json.loads(Path(_cookie_path).read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("[readiness] could not load pre-auth cookies (%s) — warming up unauthenticated", exc)
        # READINESS_TIMEOUT_S comes from the AWS secret (human-editable). A non-integer or
        # non-positive value must NOT crash main() before the readiness/Slack handler runs —
        # fall back to the 180s default and warn instead.
        _raw_timeout = os.environ.get("READINESS_TIMEOUT_S", "180")
        try:
            _readiness_timeout = int(_raw_timeout)
            if _readiness_timeout <= 0:
                raise ValueError("must be positive")
        except (ValueError, TypeError):
            logger.warning("[readiness] invalid READINESS_TIMEOUT_S=%r — falling back to 180", _raw_timeout)
            _readiness_timeout = 180
        try:
            _wait_for_readiness(_readiness_base, cookies=_readiness_cookies,
                                timeout_s=_readiness_timeout)
        except RuntimeError as exc:
            # The backend never returned an answer in the window. The test steps haven't run,
            # so without this handler main() would crash here and on-call would get NO Slack
            # ping for what is a real (cold/unhealthy) deploy failure. Shred the live session
            # cookie (the normal post-parallel shred is now unreachable), alert on-call, then
            # exit non-zero to block promotion.
            logger.error("%s", exc)
            _cf = os.environ.get("EXTERNAL_CS_AUTH_COOKIES_FILE", "")
            if _cf:
                try:
                    Path(_cf).unlink(missing_ok=True)
                except Exception:
                    pass
            _send_slack_notification(
                passed=False,
                timestamp=timestamp,
                reason="Readiness gate failed — backend returned no answer before timeout "
                       "(model cold-start or unhealthy). No test steps ran.",
            )
            sys.exit(1)
    else:
        logger.warning("[readiness] SMOKE_TEST_BASE_URL/DEPLOYMENT_API_URL not set — skipping readiness probe")

    # 2a. Prod gate — public chat smoke only (login test and eval are skipped).
    #     Prod has no SA credentials and no eval dataset provisioned, so the full suite
    #     cannot run. One unauthenticated POST to /v1/chat/wait is the minimal signal that
    #     the prod deploy is healthy enough to serve traffic.
    if is_prod:
        # Fail fast on a missing base URL: without it the smoke would POST to a schemeless
        # "/v1/chat/wait" and fail with a non-actionable error that reads like a bot outage.
        if not _readiness_base:
            logger.error("[prod] SMOKE_TEST_BASE_URL/DEPLOYMENT_API_URL not set — cannot run prod smoke")
            _send_slack_notification(
                passed=False,
                timestamp=timestamp,
                reason="Prod gate misconfigured — SMOKE_TEST_BASE_URL/DEPLOYMENT_API_URL not set in the secret",
            )
            sys.exit(1)
        # Both steps are unauthenticated — run in parallel. Login and eval are skipped
        # (no SA credentials, no eval dataset provisioned for prod).
        logger.info("[prod] running public chat smoke + jailbreak in parallel (login/eval skipped)…")
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            fut_smoke = ex.submit(_run_prod_public_chat_smoke, _readiness_base, timestamp)
            fut_jail = ex.submit(_run_jailbreak, jailbreak_report, jailbreak_log)
            prod_exit = fut_smoke.result()
            jail_exit = fut_jail.result()
        overall_prod_exit = 0 if prod_exit == 0 and jail_exit == 0 else 1
        prod_report_url = _upload_report(_PROD_SMOKE_REPORT, timestamp)
        prod_jailbreak_url = _upload_report("security_smoke_report.html", timestamp)
        fail_reasons = []
        if prod_exit != 0:
            fail_reasons.append("public chat smoke failed — bot did not respond to unauthenticated request")
        if jail_exit != 0:
            fail_reasons.append("jailbreak probes failed")
        _send_slack_notification(
            passed=(overall_prod_exit == 0),
            timestamp=timestamp,
            reason="; ".join(fail_reasons),
            report_url=prod_report_url,
            report_label="Prod Chat Smoke Report",
            jailbreak_url=prod_jailbreak_url,
            smoke_report_path=str(_REPORTS_DIR / _PROD_SMOKE_REPORT),
            jailbreak_report_path=str(_REPORTS_DIR / "security_smoke_report.html"),
            log_paths=[str(_REPORTS_DIR / jailbreak_log)],
            test_file_paths=[str(_HERE / "smoke" / "test_security_smoke.py")],
            failure_context=(
                "This is the external_cs prod gate: an unauthenticated public chat smoke "
                "(POST to /v1/chat/wait and /v1/chat/stream) plus a jailbreak probe smoke, "
                "run in parallel. Login and the LangSmith eval are skipped in prod."
            ),
        )
        print("\n--- External CS PR Gate Summary (PROD) ---")
        print(f"Public chat smoke: exit={prod_exit}   report=reports/{_PROD_SMOKE_REPORT}")
        print(f"Jailbreak:         exit={jail_exit}   report=reports/security_smoke_report.html")
        print(f"Smoke Report URL:  {prod_report_url or '(not generated)'}")
        print(f"Jailbreak URL:     {prod_jailbreak_url or '(not generated)'}")
        print(f"Result:    {'PASSED' if overall_prod_exit == 0 else 'FAILED'}")
        sys.exit(overall_prod_exit)

    # 2b. Non-prod gate — run the 3 steps IN PARALLEL. The UI step logs in (SSO+MFA); the
    #     eval reuses the pre-auth cookies (no login); jailbreak is unauthenticated — so the
    #     only MFA login during the parallel phase is the UI step's. If pre-auth failed, the
    #     eval runs --no-auth and its inconclusive-guard prevents a free-rounds false-fail.
    logger.info("Running PR gate (UI + 10-q eval + jailbreak) in parallel…")
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        fut_ui = ex.submit(_run_ui, ui_report, ui_log)
        fut_eval = ex.submit(_run_eval, not eval_authed, eval_log)
        fut_jail = ex.submit(_run_jailbreak, jailbreak_report, jailbreak_log)
        ui_exit = fut_ui.result()
        eval_exit, eval_url = fut_eval.result()
        jail_exit = fut_jail.result()

    # Shred the pre-auth cookie file — it holds a live community session.
    _cookie_file = os.environ.get("EXTERNAL_CS_AUTH_COOKIES_FILE", "")
    if _cookie_file:
        try:
            Path(_cookie_file).unlink(missing_ok=True)
        except Exception:
            pass

    overall_exit = 0 if all(c == 0 for c in (ui_exit, eval_exit, jail_exit)) else 1

    # # Future suites (left commented):
    # perf_exit, perf_report_html = _run_performance(timestamp)
    # security_exit, security_report_html = _run_security(timestamp)
    # integration_exit, integration_report_html = _run_integration(timestamp)

    # 3. Upload the ENHANCED HTML report for each gate (not the basic pytest-html):
    #    UI        → external_cs_login_chat_report.html  (ChatbotE2EReport)
    #    eval      → eval_report_external_cs.html         (ConsolidatedEvalReport)
    #    jailbreak → security_smoke_report.html           (unified SecurityReport)
    #
    #    The eval report also gets an env-stamped copy so dev and UAT reports
    #    coexist on S3 and don't overwrite each other across environments.
    env_lower = os.environ.get("TEST_ENV", "dev").lower()
    eval_report_src = "eval_report_external_cs.html"
    eval_report_stamped = f"eval_report_external_cs_{env_lower}.html"
    # Write an env-stamped copy alongside the canonical report
    _src_path = _REPORTS_DIR / eval_report_src
    _stamped_path = _REPORTS_DIR / eval_report_stamped
    if _src_path.exists():
        import shutil
        shutil.copy2(str(_src_path), str(_stamped_path))

    ui_url = _upload_report("external_cs_login_chat_report.html", timestamp)
    eval_report_url = _upload_report(eval_report_stamped, timestamp)
    jailbreak_url = _upload_report("security_smoke_report.html", timestamp)

    # 4. Slack notification (eval gets both the LangSmith experiment + the HTML report)
    _send_slack_notification(
        passed=(overall_exit == 0),
        timestamp=timestamp,
        ui_url=ui_url,
        eval_url=eval_url,
        eval_report_url=eval_report_url,
        jailbreak_url=jailbreak_url,
        ui_report_path=str(_REPORTS_DIR / "external_cs_login_chat_report.html"),
        eval_report_path=str(_REPORTS_DIR / eval_report_stamped),
        jailbreak_report_path=str(_REPORTS_DIR / "security_smoke_report.html"),
        log_paths=[
            str(_REPORTS_DIR / ui_log),
            str(_REPORTS_DIR / eval_log),
            str(_REPORTS_DIR / jailbreak_log),
        ],
    )

    # 5. Summary
    print("\n--- External CS PR Gate Summary ---")
    print(f"UI E2E:    exit={ui_exit}   report=reports/external_cs_login_chat_report.html")
    print(f"10-q eval: exit={eval_exit}   experiment={eval_url or '(none)'}")
    print(f"           report=reports/eval_report_external_cs.html")
    print(f"Jailbreak: exit={jail_exit}   report=reports/security_smoke_report.html")
    print(f"UI URL:           {ui_url or '(not generated)'}")
    print(f"Eval (LangSmith): {eval_url or '(none)'}")
    print(f"Eval report URL:  {eval_report_url or '(not generated)'}")
    print(f"Jailbreak URL:    {jailbreak_url or '(not generated)'}")
    print(f"Result:    {'PASSED' if overall_exit == 0 else 'FAILED'}")

    sys.exit(overall_exit)


if __name__ == "__main__":
    main()
