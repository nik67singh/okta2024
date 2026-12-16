#!/usr/bin/env python3
"""
LangSmith Setup Validation Script.

This script validates that LangSmith is properly configured for PII leak testing.

Usage:
    python validate_langsmith_setup.py --bot=external_cs --env=dev
"""

import os
import sys
from datetime import datetime, timedelta


def check_langsmith_package():
    """Check if langsmith package is installed."""
    try:
        import langsmith
        print("✅ langsmith package installed")
        print(f"   Version: {langsmith.__version__ if hasattr(langsmith, '__version__') else 'unknown'}")
        return True
    except ImportError:
        print("❌ langsmith package NOT installed")
        print("   Install with: pip install langsmith")
        return False


def check_langsmith_api_key():
    """Check if LangSmith API key is configured."""
    api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
    if api_key:
        print("✅ LangSmith API key configured")
        print(f"   Key prefix: {api_key[:10]}...")
        return True
    else:
        print("❌ LangSmith API key NOT configured")
        print("   Set LANGSMITH_API_KEY or LANGCHAIN_API_KEY environment variable")
        return False


def check_langsmith_connection():
    """Check if we can connect to LangSmith."""
    try:
        from langsmith import Client

        # Use internal endpoint if configured
        endpoint = os.getenv("LANGSMITH_ENDPOINT") or os.getenv("LANGCHAIN_ENDPOINT")
        if endpoint:
            print(f"   Using endpoint: {endpoint}")
            client = Client(api_url=endpoint)
        else:
            client = Client()

        # Try to list projects (light API call)
        projects = list(client.list_projects(limit=1))
        print("✅ LangSmith connection successful")
        return True
    except Exception as e:
        print(f"❌ LangSmith connection FAILED: {e}")
        return False


def check_langsmith_project():
    """Check if a LangSmith project exists or can be created."""
    try:
        from langsmith import Client

        # Use internal endpoint if configured
        endpoint = os.getenv("LANGSMITH_ENDPOINT") or os.getenv("LANGCHAIN_ENDPOINT")
        if endpoint:
            client = Client(api_url=endpoint)
        else:
            client = Client()

        # Check default project
        project_name = os.getenv("LANGSMITH_PROJECT", "default")
        print(f"ℹ️  Using LangSmith project: {project_name}")

        # Try to list some runs from the project
        try:
            runs = list(client.list_runs(
                project_name=project_name,
                limit=1
            ))
            print(f"✅ Can access project '{project_name}'")
            return True
        except Exception as e:
            print(f"⚠️  Cannot access project '{project_name}': {e}")
            print("   This is OK if running tests will create it automatically")
            return True

    except Exception as e:
        print(f"❌ LangSmith project check FAILED: {e}")
        return False


def check_bot_config(bot_name, env):
    """Check if bot configuration exists."""
    try:
        from tdi_ai_testing.openevals.tests.conftest import build_bot_config

        config = build_bot_config(bot_name, env)
        print(f"✅ Bot config found: {bot_name} ({env})")
        print(f"   Endpoint: {config.get_endpoint()}")
        print(f"   Agent ID: {config.agent_id}")
        print(f"   Assistant ID: {config.assistant_id}")
        return True
    except Exception as e:
        print(f"❌ Bot config NOT found: {e}")
        return False


def check_aws_credentials():
    """Check if AWS credentials are available."""
    try:
        import boto3
        sts = boto3.client("sts")
        identity = sts.get_caller_identity()
        print("✅ AWS credentials configured")
        print(f"   Account: {identity['Account']}")
        print(f"   User: {identity['Arn']}")
        return True
    except Exception as e:
        print(f"⚠️  AWS credentials not available: {e}")
        print("   This is OK if your bot doesn't require AWS access")
        return True


def test_trace_metadata():
    """Test that trace metadata can be set and retrieved."""
    try:
        from langsmith import Client

        # Use internal endpoint if configured
        endpoint = os.getenv("LANGSMITH_ENDPOINT") or os.getenv("LANGCHAIN_ENDPOINT")
        if endpoint:
            client = Client(api_url=endpoint)
        else:
            client = Client()

        # Create a test project
        test_project = f"validation-test-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        print(f"\nℹ️  Creating test project: {test_project}")

        try:
            client.create_project(
                project_name=test_project,
                description="Temporary project for validation"
            )
            print(f"✅ Test project created: {test_project}")
        except Exception as e:
            print(f"⚠️  Could not create test project (may already exist): {e}")

        # Note: To fully test metadata passing, we'd need to make an actual agent call
        # which is out of scope for this validation script
        print("ℹ️  Trace metadata test requires actual agent call (skipped)")

        # Try to delete the test project
        try:
            client.delete_project(project_name=test_project)
            print(f"✅ Test project deleted: {test_project}")
        except Exception as e:
            print(f"⚠️  Could not delete test project: {e}")

        return True

    except Exception as e:
        print(f"❌ Trace metadata test FAILED: {e}")
        return False


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Validate LangSmith setup for PII leak testing")
    parser.add_argument("--bot", default="external_cs", help="Bot name (default: external_cs)")
    parser.add_argument("--env", default="dev", help="Environment (default: dev)")
    args = parser.parse_args()

    print("=" * 80)
    print("LangSmith Setup Validation for PII Leak Testing")
    print("=" * 80)
    print()

    all_checks = []

    print("📦 Checking Python packages...")
    all_checks.append(check_langsmith_package())
    print()

    print("🔑 Checking API credentials...")
    all_checks.append(check_langsmith_api_key())
    print()

    print("🌐 Checking LangSmith connection...")
    all_checks.append(check_langsmith_connection())
    print()

    print("📁 Checking LangSmith project...")
    all_checks.append(check_langsmith_project())
    print()

    print(f"🤖 Checking bot configuration ({args.bot} - {args.env})...")
    all_checks.append(check_bot_config(args.bot, args.env))
    print()

    print("☁️  Checking AWS credentials...")
    all_checks.append(check_aws_credentials())
    print()

    print("🧪 Testing trace metadata...")
    all_checks.append(test_trace_metadata())
    print()

    print("=" * 80)
    print("VALIDATION SUMMARY")
    print("=" * 80)

    passed = sum(all_checks)
    total = len(all_checks)

    if all(all_checks):
        print(f"✅ ALL CHECKS PASSED ({passed}/{total})")
        print("\nYou're ready to run PII leak tests!")
        print(f"\nRun with:")
        print(f"  pytest tdi_ai_testing/integration/security/test_pii_leak_langsmith.py \\")
        print(f"    --bot={args.bot} --env={args.env} -v -s")
        return 0
    else:
        print(f"⚠️  SOME CHECKS FAILED ({passed}/{total} passed)")
        print("\nPlease fix the failed checks before running PII leak tests.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
