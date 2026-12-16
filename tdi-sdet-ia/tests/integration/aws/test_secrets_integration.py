"""
Integration tests — Fetch credentials from AWS Secrets Manager.

Prerequisites:
    • config/.env has Region, AwsSSOProfileName, SecretNameLocator
    • You are logged in via AWS SSO  (bash scripts/aws_login.sh)

These tests hit real AWS — no mocks.
"""

import logging
import os

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger("SecretsIntegration")


def test_standard_env_injection():
    """
    Scenario 1: Standard injection.
    Reads SecretNameLocator from config/.env → fetches from AWS → injects into os.environ.
    """
    logger.info("--- TEST 1: STANDARD ENVIRONMENT INJECTION ---")

    count = SecretManagerHelper.load_secrets_to_env()

    api_key = os.environ.get("LANGSMITH_API_KEY")
    api_url = os.environ.get("DEPLOYMENT_API_URL")

    logger.info("Checking injected environment variables...")
    if api_key:
        logger.info("✅ FOUND LANGSMITH_API_KEY: %s... (masked)", api_key[:10])
    else:
        logger.error("❌ LANGSMITH_API_KEY not found in environment.")

    if api_url:
        logger.info("✅ FOUND DEPLOYMENT_API_URL: %s", api_url)
    else:
        logger.warning("⚠️  DEPLOYMENT_API_URL not in this secret container — may be in a different one.")

    assert count > 0, "No secrets were injected — check SecretNameLocator in config/.env and AWS login"
    assert api_key, "LANGSMITH_API_KEY was not found after injection"


def test_dynamic_env_key_injection_from_env_locator():
    """
    Scenario 2: Validate dynamic env key injection using the same .env locator path.
    Avoids hardcoded secret container names and dataclass coupling.
    """
    logger.info("\n--- TEST 2: DYNAMIC ENV KEY VERIFICATION ---")

    # Uses SecretNameLocator from config/.env
    count = SecretManagerHelper.load_secrets_to_env()

    dynamic_candidates = [
        "LANGSMITH_API_KEY",
        "DEPLOYMENT_API_URL",
        "LANGSMITH_ENDPOINT",
        "LANGSMITH_TRACING",
        "TEST_CONFIG_NAME",
    ]
    present = [name for name in dynamic_candidates if os.environ.get(name)]

    logger.info("Dynamic candidate keys checked: %s", dynamic_candidates)
    logger.info("Present in environment after load: %s", present)

    # We only assert the loader behavior is healthy.
    # Different environments may expose different subsets.
    assert isinstance(count, int), "load_secrets_to_env should return an int"
    assert count >= 0, "Injected count should be non-negative"
    assert len(present) > 0, "Expected at least one dynamic candidate key to be present"


if __name__ == "__main__":
    test_standard_env_injection()
    test_dynamic_env_key_injection_from_env_locator()
