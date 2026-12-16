"""Playwright UI tests against the Okta One dev environment.

Each test uses the ``assert_log`` fixture to record what it checked
and what it found — these appear in the custom HTML report alongside
a screenshot of the page.
"""

import os
import re

import pytest
from playwright.sync_api import Page, expect

OKTA_URL = os.getenv("UI_TEST_BASE_URL", "https://one.dev.atko.ai/")

pytestmark = [pytest.mark.ui]


def test_page_loads(page: Page, assert_log):
    """Navigate to the dev site and verify the page title."""
    page.goto(OKTA_URL)

    title = page.title()
    assert_log("Page title contains 'Okta'", title)

    expect(page).to_have_title(re.compile(r"Okta"))


def test_login_heading_visible(page: Page, assert_log):
    """Verify the 'Sign in to Okta One' heading renders."""
    page.goto(OKTA_URL)

    heading = page.get_by_role("heading", name=re.compile(r"Sign in", re.IGNORECASE))
    heading_text = heading.inner_text()
    assert_log("Login heading is visible", heading_text)

    expect(heading).to_be_visible()


def test_continue_with_okta_button(page: Page, assert_log):
    """Verify the SSO login button is present and clickable."""
    page.goto(OKTA_URL)

    btn = page.get_by_role("button", name=re.compile(r"Continue with Okta", re.IGNORECASE))
    btn_text = btn.inner_text()
    assert_log("SSO button is visible and enabled", btn_text)

    expect(btn).to_be_visible()
    expect(btn).to_be_enabled()


def test_redirects_to_login(page: Page, assert_log):
    """Verify that the root URL redirects to the login page."""
    page.goto(OKTA_URL)

    final_url = page.url
    assert_log("URL redirected to /login", final_url)

    expect(page).to_have_url(re.compile(r"/login"))


def test_page_has_no_critical_errors(page: Page, assert_log):
    """Verify the login page loads without critical JS exceptions."""
    _IGNORE = {"unauthorized", "Script error", "ChunkLoadError"}
    errors: list[str] = []

    def _on_error(exc):
        msg = str(exc)
        if not any(p in msg for p in _IGNORE):
            errors.append(msg)

    page.on("pageerror", _on_error)
    page.goto(OKTA_URL)
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2000)

    assert_log("No critical JS errors", f"{len(errors)} error(s) found")

    assert not errors, f"Page had {len(errors)} JS error(s): {errors}"
