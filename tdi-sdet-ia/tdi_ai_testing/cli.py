#!/usr/bin/env python3
"""
Okta AI Test Framework CLI

Commands:
  okta-test init                        -- scaffold config/.env from template
  okta-test run --bot external_cs --env dev --suite security
  okta-test run --bot external_cs --env dev --suite integration
  okta-test run --bot external_cs --env dev --suite access-control
  okta-test run --bot external_cs --env dev --suite pii
  okta-test run --bot external_cs --env dev --suite performance
  okta-test run --bot ask_bt     --env dev --suite smoke
"""

import argparse
import subprocess
import sys
import os
import shutil
import warnings
import logging
from pathlib import Path

# Suppress noisy warnings
warnings.filterwarnings("ignore", category=UserWarning, module="langchain_core")
warnings.filterwarnings("ignore", category=UserWarning, message=".*Pydantic V1.*")
warnings.filterwarnings("ignore", message=".*SSL.*")
logging.getLogger("langsmith").setLevel(logging.ERROR)


# ── Paths ─────────────────────────────────────────────────────────────────────

PACKAGE_ROOT = Path(__file__).parent.parent
FRAMEWORK_DIR = Path(__file__).parent
CONFIG_DIR = PACKAGE_ROOT / "config"
ENV_EXAMPLE = CONFIG_DIR / ".env.example"
ENV_FILE = CONFIG_DIR / ".env"


# ── Suite → pytest path mapping ───────────────────────────────────────────────

SUITE_MAP = {
    "smoke":          "bot_tests/{bot}/smoke/",
    "regression":     "bot_tests/{bot}/regression/",
    "ui":             "bot_tests/{bot}/ui_tests/",
    "integration":    "bot_tests/{bot}/integration/",
    "security":       "tdi_ai_testing/integration/security/",
    "access-control": "tdi_ai_testing/integration/security/test_access_control.py",
    "pii":            "tdi_ai_testing/integration/security/test_pii_masking_comprehensive.py",
    "pii-boundary":   "tdi_ai_testing/integration/security/test_pii_external_boundary.py",
    "performance":    "tdi_ai_testing/performance/pytest_tests/",
    "all":            "tdi_ai_testing/ bot_tests/",
}


# ── Commands ──────────────────────────────────────────────────────────────────

def cmd_init(args):
    """Scaffold config/.env from the example template."""
    if not ENV_EXAMPLE.exists():
        print(f"ERROR: Template not found at {ENV_EXAMPLE}")
        print("Please re-install the package or check your installation.")
        return 1

    if ENV_FILE.exists() and not args.force:
        print(f"config/.env already exists. Use --force to overwrite.")
        return 0

    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy(ENV_EXAMPLE, ENV_FILE)
    print(f"Created config/.env from template.")
    print()
    print("Next steps:")
    print("  1. Edit config/.env and set your values")
    print("  2. export AWS_PROFILE=okta-bt-ia-devprod-cicd")
    print("  3. aws sso login --profile okta-bt-ia-devprod-cicd")
    print("  4. okta-test run --bot external_cs --env dev --suite smoke")
    return 0


def cmd_run(args):
    """Run a test suite via pytest."""
    bot = args.bot
    env = args.env
    suite = args.suite

    # Resolve test path
    raw_path = SUITE_MAP.get(suite)
    if not raw_path:
        print(f"ERROR: Unknown suite '{suite}'. Available suites:")
        for name in SUITE_MAP:
            print(f"  {name}")
        return 1

    # Replace {bot} placeholder (e.g. smoke path)
    test_path = raw_path.replace("{bot}", bot)

    # Validate AWS profile set
    if "AWS_PROFILE" not in os.environ:
        print("WARNING: AWS_PROFILE is not set.")
        print("  Run: export AWS_PROFILE=okta-bt-ia-devprod-cicd")

    # Create reports directory if it doesn't exist
    reports_dir = PACKAGE_ROOT / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    # Build HTML report path
    html_report_path = reports_dir / f"{suite}_report.html"

    # Build pytest command
    pytest_args = [
        sys.executable, "-m", "pytest",
    ] + test_path.split() + [
        f"--bot={bot}",
        f"--env={env}",
        "-v",
        "--tb=short",
        f"--html={html_report_path}",
        "--self-contained-html",
    ]

    if args.extra:
        pytest_args += args.extra

    print("=" * 60)
    print(f"  Okta AI Test Framework")
    print("=" * 60)
    print(f"  Bot   : {bot}")
    print(f"  Env   : {env}")
    print(f"  Suite : {suite}")
    print(f"  Path  : {test_path}")
    print(f"  Report: {html_report_path}")
    print("=" * 60)
    print()

    # Run from package root so pytest.ini is picked up
    result = subprocess.run(pytest_args, cwd=str(PACKAGE_ROOT))
    return result.returncode


def cmd_list(args):
    """List available bots and suites."""
    print("Available suites:")
    for name, path in SUITE_MAP.items():
        print(f"  {name:<20} → {path}")
    print()
    print("Available bots:")
    for bot_dir in sorted((PACKAGE_ROOT / "bot_tests").iterdir()):
        if bot_dir.is_dir() and not bot_dir.name.startswith(("_", ".")):
            print(f"  {bot_dir.name}")
    return 0


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        prog="okta-test",
        description="Okta AI Test Framework CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  okta-test init
  okta-test init --force

  okta-test run --bot external_cs --env dev --suite smoke
  okta-test run --bot external_cs --env dev --suite security
  okta-test run --bot external_cs --env dev --suite access-control
  okta-test run --bot external_cs --env dev --suite pii
  okta-test run --bot external_cs --env dev --suite integration
  okta-test run --bot external_cs --env dev --suite performance
  okta-test run --bot ask_bt     --env dev --suite smoke

  okta-test list
        """,
    )

    subparsers = parser.add_subparsers(dest="command")

    # init
    init_parser = subparsers.add_parser("init", help="Scaffold config/.env from template")
    init_parser.add_argument("--force", action="store_true", help="Overwrite existing config/.env")

    # run
    run_parser = subparsers.add_parser("run", help="Run a test suite")
    run_parser.add_argument("--bot", required=True, help="Bot to test (e.g. external_cs, ask_bt)")
    run_parser.add_argument("--env", required=True, choices=["dev", "uat", "prod"], help="Target environment")
    run_parser.add_argument(
        "--suite",
        required=True,
        choices=list(SUITE_MAP.keys()),
        help="Test suite to run",
    )
    run_parser.add_argument("extra", nargs="*", help="Extra pytest arguments passed through")

    # list
    subparsers.add_parser("list", help="List available bots and test suites")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    if args.command == "init":
        return cmd_init(args)
    elif args.command == "run":
        return cmd_run(args)
    elif args.command == "list":
        return cmd_list(args)

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
