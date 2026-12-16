"""TOTP helper — generates a 6-digit OTP from a Base32 seed.

Usage
-----
    # As a library:
    from tdi_ai_testing.utils.totp_helper import get_totp_code
    code = get_totp_code("MY-BASE-32-SEED-LIKE-QR-CODE")

    # From the CLI (exchange QR Code-Seed for 6 digits OTP):
    python tdi_ai_testing/utils/totp_helper.py --seed MY-BASE-32-SEED-LIKE-QR-CODE

Store seeds as SA_TEST_USER_TOTP_SEED / SA_TEST_USER_TOTP_SECRET_EXP_MFA in your AWS secret.
"""

from __future__ import annotations

import os
import sys
import time

import pyotp

_TOTP_INTERVAL = 30  # seconds — standard TOTP step (Okta/Auth0/Google Authenticator)


def get_totp_code(seed: str) -> str:
    """Return the current 6-digit TOTP code for the given Base32 *seed*."""
    return pyotp.TOTP(seed).now()


def seconds_until_next_window(interval: int = _TOTP_INTERVAL) -> float:
    """Seconds remaining in the current TOTP window before the code rotates."""
    return interval - (time.time() % interval)


def wait_for_fresh_totp_window(min_remaining: float = 8.0, interval: int = _TOTP_INTERVAL) -> None:
    """Block until the current TOTP window has at least *min_remaining* seconds of life.

    A code generated in the last few seconds of a window can rotate before the
    server validates it — the classic "code doesn't match our records" flake.
    If we're inside that danger zone, sleep into the next window so the code we
    generate next is valid for (nearly) its full lifetime.
    """
    remaining = seconds_until_next_window(interval)
    if remaining < min_remaining:
        time.sleep(remaining + 0.5)  # cross the boundary into the fresh window


if __name__ == "__main__":
    import argparse

    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

    parser = argparse.ArgumentParser(description="Print current TOTP codes from AWS secrets")
    parser.add_argument("--seed", help="Base32 seed to use directly (skips AWS lookup)")
    args = parser.parse_args()

    if args.seed:
        print(get_totp_code(args.seed))
 