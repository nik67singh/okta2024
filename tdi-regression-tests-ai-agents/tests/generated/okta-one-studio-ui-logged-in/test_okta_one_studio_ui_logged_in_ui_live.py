"""Logged-in, read-only UI tests for Okta One Studio: REQ-01 to REQ-09.

Expected values are "characterization: current behaviour": they were read from the
Studio source and confirmed by the user (see intake.json). A mismatch on a string
may be version drift, since uat can run an older release than main.

The shared test user's Studio role is not known. Each gated page therefore accepts either
its content or the "access required" card, and records which one it saw as the
`access_state` property. The "Unable to check your access" error always fails.

These tests never click Sign Out, a quick action, or a create or upload button.
"""
import re

import pytest
from playwright.async_api import expect

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def _open_gated_page(page, app_url, path, content_marker, record_property) -> bool:
    """Open a page and report whether its content (True) or the access-required card (False) loaded."""
    await page.goto(f"{app_url}{path}")
    access_card = page.get_by_test_id("studio-access-required")
    access_error = page.get_by_test_id("studio-access-error")
    await expect(content_marker.or_(access_card).or_(access_error)).to_be_visible(timeout=60_000)
    if await access_error.is_visible():
        pytest.fail("Studio showed 'Unable to check your access' for the shared test user")
    if await access_card.is_visible():
        # The card's heading repeats the page title, so check the card before the content.
        await expect(access_card.get_by_text("Contact Platform team")).to_be_visible()
        record_property("access_state", "access_required")
        return False
    record_property("access_state", "content")
    return True


async def test_req01_sidebar_entries(page, app_url):
    await page.goto(f"{app_url}/")
    rail = page.get_by_label("Main navigation").first
    await expect(rail).to_be_visible()
    for label in (
        "Dashboard",
        "Digital coworkers",
        "Coworker Skills",
        "Toolkit",
        "Tools",
        "Unstructured Data",
        "Chat and evals",
        "Observability",
    ):
        await expect(rail.get_by_text(label, exact=True)).to_be_visible()
    # The two items under "Chat and evals" may be collapsed: expand the group once if so.
    for child in ("Chat with coworker skills", "Dataset & experiments"):
        item = rail.get_by_text(child, exact=True)
        if not await item.is_visible():
            await rail.get_by_text("Chat and evals", exact=True).click()
        await expect(item).to_be_visible()


async def test_req02_dashboard(page, app_url, record_property):
    marker = page.get_by_role("region", name="Dashboard")
    if not await _open_gated_page(page, app_url, "/", marker, record_property):
        return
    await expect(page.get_by_role("heading", name="Quick actions")).to_be_visible()
    await expect(page.get_by_role("heading", name="My status")).to_be_visible()
    for title in (
        "Create coworker skill",
        "Manage data collections",
        "Create data source",
        "Test your coworker skill",
    ):
        await expect(page.get_by_text(title, exact=True).first).to_be_visible()


async def test_req03_digital_coworkers(page, app_url, record_property):
    marker = page.get_by_role("heading", name=re.compile(r"^Coworkers( \(\d+\))?$"))
    if not await _open_gated_page(page, app_url, "/digital-coworkers", marker, record_property):
        return
    await expect(
        page.get_by_text("Meet your digital coworkers and explore their roles and skills.", exact=True)
    ).to_be_visible()
    cards = page.get_by_text(re.compile(r"\d+ skills?")).first
    empty = page.get_by_text("No coworkers yet", exact=True)
    await expect(cards.or_(empty)).to_be_visible(timeout=60_000)


async def test_req04_coworker_skills(page, app_url, record_property):
    marker = page.get_by_role("heading", name=re.compile(r"^Coworker Skills \(\d+\)$"))
    if not await _open_gated_page(page, app_url, "/coworker-skills", marker, record_property):
        return
    await expect(
        page.get_by_text("Build, generate, and manage coworker skill capabilities", exact=True)
    ).to_be_visible()
    await expect(page.get_by_label("Search coworker skills")).to_be_visible()
    await expect(page.get_by_role("button", name="Create coworker skill")).to_be_visible()
    columns = ("Coworker skill name", "Coworker", "Description", "Owner", "Status", "Last edit time")
    empty = page.get_by_text("No coworker skills", exact=True)
    first_column = page.get_by_role("columnheader", name=columns[0], exact=True)
    await expect(first_column.or_(empty)).to_be_visible(timeout=60_000)
    if not await empty.is_visible():
        for column in columns:
            await expect(page.get_by_role("columnheader", name=column, exact=True)).to_be_visible()


async def test_req05_tools(page, app_url, record_property):
    marker = page.get_by_role("heading", name="MCP Servers", exact=True)
    if not await _open_gated_page(page, app_url, "/tools", marker, record_property):
        return
    await expect(
        page.get_by_text("Manage Model Context Protocol tool servers", exact=True)
    ).to_be_visible()
    await expect(page.get_by_label("Search MCP servers")).to_be_visible()
    columns = ("Server name", "Tools", "Owner", "Status", "Last updated")
    empty = page.get_by_text("No MCP servers", exact=True)
    first_column = page.get_by_role("columnheader", name=columns[0], exact=True)
    await expect(first_column.or_(empty)).to_be_visible(timeout=60_000)
    if not await empty.is_visible():
        for column in columns:
            await expect(page.get_by_role("columnheader", name=column, exact=True)).to_be_visible()


async def test_req06_unstructured_data_tabs(page, app_url, record_property):
    marker = page.get_by_role("heading", name="Unstructured Data", exact=True)
    if not await _open_gated_page(page, app_url, "/udp-rag", marker, record_property):
        return
    await expect(
        page.get_by_text("Manage data sources, collections, and RAG indexing pipeline", exact=True)
    ).to_be_visible()
    await expect(page.get_by_role("tab", name="Data Sources", exact=True)).to_be_visible()
    collections_tab = page.get_by_role("tab", name="Collections", exact=True)
    await expect(collections_tab).to_be_visible()
    await collections_tab.click()  # switches the tab only; nothing is created
    await expect(collections_tab).to_have_attribute("aria-selected", "true")
    await expect(page.get_by_label("Search collections")).to_be_visible()


async def test_req07_datasets(page, app_url, record_property):
    marker = page.get_by_role("heading", name="Dataset and experiments", exact=True)
    if not await _open_gated_page(page, app_url, "/datasets", marker, record_property):
        return
    await expect(
        page.get_by_text(
            "Chat with coworker skills in a routing environment or run eval "
            "to improve coworker skill quality",
            exact=True,
        )
    ).to_be_visible()


async def test_req08_observability_tabs(page, app_url, record_property):
    marker = page.get_by_role("heading", name="Observability", exact=True)
    if not await _open_gated_page(page, app_url, "/observability", marker, record_property):
        return
    await expect(
        page.get_by_text("Review conversations and feedback for your coworker skills.", exact=True)
    ).to_be_visible()
    await expect(page.get_by_role("tab", name="User feedback", exact=True)).to_be_enabled()
    await expect(page.get_by_role("tab", name="Eval chat history", exact=True)).to_be_disabled()


async def test_req09_user_menu_shows_sign_out(page, app_url):
    await page.goto(f"{app_url}/")
    footer = page.get_by_test_id("studio-side-nav-footer")
    await expect(footer).to_be_visible()
    await footer.get_by_role("button", name=re.compile(r"account menu$")).click()
    menu = page.get_by_role("menu", name="Account actions")
    await expect(menu).to_be_visible()
    await expect(menu.get_by_role("menuitem", name="Sign Out", exact=True)).to_be_visible()
