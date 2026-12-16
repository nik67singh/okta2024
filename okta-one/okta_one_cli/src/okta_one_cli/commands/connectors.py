"""Connectors command — list available connectors and link them."""

from __future__ import annotations

import readline  # noqa: F401  # enables arrow-key/line editing for console.input()
import webbrowser

import httpx

from okta_one_cli.helpers.config_file import OktaOneConfig
from okta_one_cli.helpers.token import load_access_token
from okta_one_cli.helpers.console import console, print_error, print_info, print_success, print_warning, prompt_text


def _get_context():
    access_token = load_access_token()
    if not access_token:
        print_warning("Not logged in. Please run 'okta-one login' first.")
        return None, None

    config = OktaOneConfig()
    api_base = config.require_current_url()
    if not api_base:
        return None, None

    return access_token, api_base.rstrip("/")


def connectors_main(args) -> None:
    if args.add:
        _add_connector(args.add)
    else:
        _list_connectors()


def _list_connectors() -> None:
    access_token, api_base = _get_context()
    if not access_token:
        return

    try:
        response = httpx.get(
            f"{api_base}/api/v1/connectors",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=30,
        )
        response.raise_for_status()
    except httpx.HTTPError as e:
        print_error(f"Failed to fetch connectors: {e}")
        return

    connectors = response.json()
    if not connectors:
        print_info("No connectors available.")
        return

    print_info("Available connectors:\n")
    for c in connectors:
        status = "connected" if c.get("connected") else "not connected"
        print_info(f"  {c['icon']}  {c['name']}  [{status}]")
        print_info(f"     ID:   {c['id']}")
        print_info(f"     {c['description']}")
        console.print()


def _add_connector(connector_id: str) -> None:
    access_token, api_base = _get_context()
    if not access_token:
        return

    headers = {"Authorization": f"Bearer {access_token}"}
    base_url = f"{api_base}/api/v1/connectors/{connector_id}"

    print_info(f"Connecting '{connector_id}'...")
    try:
        response = httpx.post(f"{base_url}/link", headers=headers, timeout=30)
        response.raise_for_status()
    except httpx.HTTPError as e:
        print_error(f"Failed to start linking: {e}")
        return

    data = response.json()

    if data.get("already_connected"):
        print_success(f"'{connector_id}' is already connected.")
        return

    interaction_uri = data.get("interaction_uri")
    if not interaction_uri:
        print_error("Unexpected response from server — no interaction URI returned.")
        return

    print_info(f"\nConsent required. Opening the following URL in your browser:\n\n  {interaction_uri}\n")
    if webbrowser.open(interaction_uri):
        print_info("(Browser opened automatically — grant consent, then return here.)\n")
    else:
        print_info("Could not open browser automatically. Please open the URL manually.\n")
    prompt_text("Press Enter after you have granted consent to continue...")

    try:
        response = httpx.post(f"{base_url}/link/complete", headers=headers, timeout=30)
        response.raise_for_status()
    except httpx.HTTPError as e:
        print_error(f"Failed to complete linking: {e}")
        return

    result = response.json()
    if result.get("ok"):
        print_success(f"'{connector_id}' connected successfully.")
    else:
        print_error(f"Linking failed: {result}")
