"""Orchestrator: run LangSmith eval against a local CSV, upload report, notify Slack.

Usage:
    AWS_PROFILE=okta-bt-ia-devprod-cicd AWS_REGION=us-west-2 TEST_ENV=dev \\
        python bot_tests/external_cs/run_local_csv_eval.py \\
        --dataset-file bot_tests/external_cs/openevals/testdata/dataset_f955685b-ea01-401a-9dec-c9a84ec43b77.csv \\
        --limit 10
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

_HERE = Path(__file__).parent
_REPO_ROOT = _HERE.parent.parent
sys.path.insert(0, str(_REPO_ROOT))

_REPORTS_DIR = _REPO_ROOT / "reports"
_EVAL_SCRIPT = _HERE / "openevals" / "run_langsmith_eval.py"
_REPORT_HTML = "eval_report_external_cs.html"


def _load_secrets() -> None:
    test_env = os.environ.get("TEST_ENV", "dev")
    secret = f"External_CS_{test_env.upper()}_Credentials"
    from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
    SecretManagerHelper.load_secrets_to_env([secret])
    os.environ["TEST_ENV"] = test_env  # secret may contain TEST_ENV=dev; keep the caller's value


def _run_eval(dataset_file: str, limit: int | None) -> tuple[int, str]:
    """Run eval subprocess. Returns (exit_code, experiment_url)."""
    cmd = [sys.executable, str(_EVAL_SCRIPT), "--dataset-file", dataset_file, "--no-auth"]
    if limit:
        cmd += ["--limit", str(limit)]
    result = subprocess.run(cmd, cwd=str(_REPO_ROOT), check=False, capture_output=True, text=True)
    sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    experiment_url = ""
    for line in result.stdout.splitlines():
        s = line.strip()
        if s.startswith("https://") and "langsmith" in s:
            experiment_url = s
            break
    return result.returncode, experiment_url


def _upload_report(timestamp: str) -> str:
    """Upload HTML report to S3/CloudFront. Returns CloudFront URL or empty string."""
    report_path = _REPORTS_DIR / _REPORT_HTML
    if not report_path.exists():
        print(f"  [warn] Report not found at {report_path} — skipping upload.")
        return ""
    bucket = os.environ.get("S3_REPORT_BUCKET", "tdi-ai-regression-tests")
    test_env = os.environ.get("TEST_ENV", "dev").lower()
    publish_json = str(_REPORTS_DIR / "publish_result.json")
    cmd = [
        sys.executable, "-m", "tdi_ai_testing.tools.upload_report_to_s3",
        "--file", str(report_path),
        "--bucket", bucket,
        "--project-name", os.environ.get("PROJECT_NAME", "external_cs"),
        "--test-env", test_env,
        "--test-category", os.environ.get("TEST_CATEGORY", "local_csv_eval"),
        "--timestamp", timestamp,
        "--cloudfront-secret-name", os.environ.get("CLOUDFRONT_SECRET_NAME", "Cloudfront_S3_Distribution_E7RMKLJ97G4VO_tdi-ai-regression-tests"),
        "--region", os.environ.get("AWS_REGION", "us-west-2"),
        "--output-json", publish_json,
    ]
    upload_result = subprocess.run(cmd, cwd=str(_REPO_ROOT), check=False, capture_output=True, text=True)
    sys.stdout.write(upload_result.stdout)
    if upload_result.stderr:
        sys.stderr.write(upload_result.stderr)
    try:
        data = json.loads(Path(publish_json).read_text(encoding="utf-8"))
        return data.get("cloudfront_signed_url", "")
    except Exception as exc:
        print(f"  [warn] Could not read publish result: {exc}")
        return ""


def _send_slack_notification(passed: bool, timestamp: str, eval_url: str = "",
                             eval_report_url: str = "") -> None:
    from tdi_ai_testing.aws.slack_helper import SlackHelper
    channel_id = os.environ.get("SLACK_CHANNEL_ID")
    if not channel_id:
        print("  [warn] SLACK_CHANNEL_ID not set — skipping Slack notification.")
        return
    test_env = os.environ.get("TEST_ENV", "dev").lower()
    status_icon = ":greentick:" if passed else ":red_circle:"
    status_text = "Local CSV Eval Passed" if passed else "Local CSV Eval Failed"
    eval_link = f"<{eval_url}|Eval (LangSmith)>" if eval_url else "(no eval experiment)"
    report_link = f"<{eval_report_url}|Eval Report>" if eval_report_url else "(no report URL)"
    oncall_mention = SlackHelper.oncall_mention_suffix(passed)
    message = (
        f"{status_icon} {timestamp} {status_text}.{oncall_mention}\n"
        f"{eval_link} • {report_link}\n"
        f"```TestName: External CS Local CSV Eval \nTestEnv: {test_env} "
        f"\nScript: python bot_tests/external_cs/run_local_csv_eval.py "
        f"\nTest Code Repo: https://github.com/atko-bt/tdi-sdet-ia```"
    )
    SlackHelper.send_message(channel_id=channel_id, message=message)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-file", required=True,
                    help="path to local CSV file with a 'question' column")
    ap.add_argument("--limit", type=int, default=None,
                    help="max examples to evaluate (smoke run)")
    args = ap.parse_args()

    now = datetime.now(timezone.utc)
    timestamp = now.strftime("%Y-%m-%dT%H-%M-%S") + f".{int(now.microsecond / 1000):03d}Z"

    print(f"\n{'='*70}")
    print(f"  External CS — Local CSV Eval")
    print(f"  Dataset: {args.dataset_file}")
    print(f"  Limit:   {args.limit or 'all'}")
    print(f"  Env:     {os.environ.get('TEST_ENV', 'dev')}")
    print(f"  Time:    {timestamp}")
    print(f"{'='*70}\n")

    _load_secrets()
    _REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    eval_rc, experiment_url = _run_eval(args.dataset_file, args.limit)

    eval_report_url = ""
    try:
        eval_report_url = _upload_report(timestamp)
        if eval_report_url:
            print(f"\n  Report URL: {eval_report_url}")
        else:
            print("\n  [warn] Report upload returned no URL.")
    except Exception as exc:
        print(f"\n  [warn] Report upload failed: {exc}")

    passed = eval_rc == 0
    try:
        _send_slack_notification(passed, timestamp, experiment_url, eval_report_url)
        print("  Slack notification sent.")
    except Exception as exc:
        print(f"  [warn] Slack notification failed: {exc}")

    sys.exit(eval_rc)


if __name__ == "__main__":
    main()
