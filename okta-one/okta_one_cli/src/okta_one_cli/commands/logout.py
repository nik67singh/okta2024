"""Logout command — revoke server-side session and delete local access token."""

from __future__ import annotations

import httpx

from okta_one_cli.helpers.config_file import OktaOneConfig
from okta_one_cli.helpers.token import delete_access_token, load_access_token
from okta_one_cli.helpers.console import print_error, print_success, print_warning


def logout_main(args) -> None:
    access_token = load_access_token()
    if not access_token:
        print_warning("Not logged in.")
        return

    config = OktaOneConfig()
    api_base = config.require_current_url()
    if not api_base:
        return
    api_base = api_base.rstrip("/")

    try:
        resp = httpx.post(
            f"{api_base}/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=30,
        )
    except httpx.ConnectError:
        print_error(f"Could not connect to the API at {api_base}. Is it running?")
        return
    except Exception as exc:
        print_error(f"Request failed: {exc}")
        return

    if not resp.is_success:
        try:
            detail = resp.json().get("detail") or resp.text
        except ValueError:
            detail = resp.text
        print_error(f"Logout failed: {resp.status_code} — {detail}")
        return

    try:
        delete_access_token()
    except Exception:
        pass

    print_success("Logged out successfully.")
