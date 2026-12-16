"""Quick CLI to verify community portal credentials and get a live session token.

All config is loaded automatically from AWS Secrets Manager at runtime via
SECRET_NAME_LOCATOR (set in config/.env). No manual env var setup required.

Usage:
    # Just print the current TOTP code:
    python bot_tests/external_cs/smoke/check_auth.py --totp

    # Authenticate via the community portal (Okta SSO → Auth0 MFA → support.{COMMUNITY_DOMAIN}):
    python bot_tests/external_cs/smoke/check_auth.py --community

    # Combine flags:
    python bot_tests/external_cs/smoke/check_auth.py --totp --community
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper


def cmd_totp() -> None:
    seed = os.getenv("SA_TEST_USER_TOTP_SEED") or os.getenv("SA_TEST_USER_TOTP_SECRET_ID")
    if not seed:
        print("ERROR: SA_TEST_USER_TOTP_SEED not found in secret — skipping TOTP check")
        return
    from tdi_ai_testing.utils.totp_helper import get_totp_code
    code = get_totp_code(seed)
    print(f"TOTP code : {code}")

def cmd_totpmfa() -> None:
    seed = os.getenv("SA_TEST_USER_TOTP_SECRET_EXP_MFA")
    if not seed:
        print("ERROR: SA_TEST_USER_TOTP_SECRET_EXP_MFA not found in secret — skipping TOTP check")
        return
    from tdi_ai_testing.utils.totp_helper import get_totp_code
    code = get_totp_code(seed)
    print(f"TOTP code : {code}")


def cmd_community() -> None:
    import asyncio
    from bot_tests.external_cs.utils.idgw_auth_helper import IdgwAuthHelper
    print("Running community login flow (bypasses IDGW OAuth) …")
    ctx = asyncio.run(IdgwAuthHelper().run_community_login())
    print(f"final_url : {ctx.get('final_url', 'unknown')}")
    print(f"cookies   : {json.dumps(ctx['cookies'], indent=2)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify IDGW credentials")
    parser.add_argument("--totp",      action="store_true", help="Print current TOTP code")
    parser.add_argument("--totpmfa",   action="store_true", help="Print current TOTP code for Auth0 MFA")
    parser.add_argument("--community", action="store_true", help="Login via community portal (Okta SSO)")
    args = parser.parse_args()

    if not args.totp and not args.totpmfa and not args.community:
        parser.print_help()
        sys.exit(0)

    print("Loading secrets from AWS Secrets Manager …")
    SecretManagerHelper.load_secrets_to_env()

    if args.totp:
        cmd_totp()
    if args.totpmfa:
        cmd_totpmfa()
    if args.community:
        cmd_community()


if __name__ == "__main__":
    main()
