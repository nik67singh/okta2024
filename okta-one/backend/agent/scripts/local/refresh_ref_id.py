#!/usr/bin/env python3
"""
Refresh the IDGW ref_id and update .env.

The ref_id is created during the browser login flow on the API gateway.
This script opens the dev app in a browser, prompts you to copy the
okta1_session cookie after login, calls /auth/me with that cookie to
extract the token_ref_id, and writes it to TEST_REF_ID in .env.

The ref_id has a ~15-minute TTL. Run this before each local test session
that exercises okta_bearer MCP tools (e.g. ServiceNow).

Usage (from backend/agent/):
    python3 scripts/refresh_ref_id.py

    # Skip browser — paste cookie directly:
    python3 scripts/refresh_ref_id.py --cookie "eyJ..."

Prerequisites:
    - backend/agent/.env with IDGW_BASE_URL
    - Network access to the API gateway (VPN if required)
"""
import argparse
import os
import re
import sys
import webbrowser
from pathlib import Path

import httpx

# ── Setup ─────────────────────────────────────────────────────────────────────
_agent_dir = Path(__file__).resolve().parents[2]
_env_path = _agent_dir / ".env"

if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

# ── Config ────────────────────────────────────────────────────────────────────
API_BASE_URL = os.getenv("IDGW_BASE_URL", "").rstrip("/")
COOKIE_NAME = "okta1_session"

# Frontend URL — used to open the login page in the browser.
# Derive from API URL: https://api.okta-one-dev.atko.ai → https://okta-one-dev.atko.ai
_api_host = API_BASE_URL.split("://", 1)[-1]
_frontend_host = _api_host.replace("api.", "", 1) if _api_host.startswith("api.") else _api_host
FRONTEND_URL = f"https://{_frontend_host}"


def fetch_ref_id(session_cookie: str) -> str:
    """Call /auth/me with the session cookie and return token_ref_id."""
    resp = httpx.get(
        f"{API_BASE_URL}/api/v1/auth/me",
        cookies={COOKIE_NAME: session_cookie},
        timeout=10.0,
    )
    if resp.status_code != 200:
        print(f"  ERROR: /auth/me returned {resp.status_code}: {resp.text}")
        sys.exit(1)

    body = resp.json()
    ref_id = body.get("token_ref_id")
    if not ref_id:
        print(f"  ERROR: Response missing token_ref_id. Keys: {list(body.keys())}")
        sys.exit(1)
    return ref_id


def update_env_file(env_path: Path, ref_id: str) -> None:
    """Update TEST_REF_ID= in the .env file."""
    if not env_path.exists():
        print(f"  ERROR: {env_path} not found. Copy env.sample first.")
        sys.exit(1)

    content = env_path.read_text()
    pattern = r"^TEST_REF_ID=.*$"

    if re.search(pattern, content, re.MULTILINE):
        updated = re.sub(pattern, f"TEST_REF_ID={ref_id}", content, flags=re.MULTILINE)
    else:
        updated = content.rstrip("\n") + f"\nTEST_REF_ID={ref_id}\n"

    env_path.write_text(updated)


def main():
    parser = argparse.ArgumentParser(description="Refresh IDGW ref_id in .env")
    parser.add_argument(
        "--cookie", "-c",
        default=None,
        help=f"Paste the {COOKIE_NAME} cookie value directly (skip browser step)",
    )
    args = parser.parse_args()

    print("=" * 60)
    print("Refresh IDGW Ref ID")
    print("=" * 60)

    # 1. Get session cookie
    if args.cookie:
        session_cookie = args.cookie
        print(f"\n[1/3] Using provided cookie (last 8: ...{session_cookie[-8:]})")
    else:
        print(f"\n[1/3] Opening {FRONTEND_URL} in browser...")
        print(f"  ⚠  IMPORTANT: Log OUT first, then log back in to get a fresh session.")
        print(f"     The ref_id is created during login — reusing an old session returns")
        print(f"     the same (possibly expired) ref_id.")
        print(f"  After logging in, copy the '{COOKIE_NAME}' cookie:")
        print(f"    Chrome:  DevTools → Application → Cookies → {COOKIE_NAME}")
        print(f"    Firefox: DevTools → Storage → Cookies → {COOKIE_NAME}")
        webbrowser.open(FRONTEND_URL)
        print()
        session_cookie = input(f"  Paste {COOKIE_NAME} value: ").strip()
        if not session_cookie:
            print("  ERROR: No cookie provided.")
            sys.exit(1)

    # 2. Get ref_id from /auth/me
    print(f"\n[2/3] Calling /auth/me...")
    ref_id = fetch_ref_id(session_cookie)
    print(f"  OK — ref_id: {ref_id}")

    # 3. Write to .env
    print(f"\n[3/3] Updating {_env_path}...")
    update_env_file(_env_path, ref_id)
    print(f"  OK — TEST_REF_ID={ref_id}")

    print(f"\n{'='*60}")
    print("Done! ref_id valid for ~15 minutes.")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
