"""Logged-in, read-only UI tests for the Okta One chat web app: REQ-01 to REQ-14.

Expected values are "characterization: current behaviour": they were read from the
frontend source and confirmed by the user (see intake.json). A mismatch on a string
may be version drift, since uat can run an older release than main.

These tests never log out, send a message, or click a connector or menu action.
"""
import re
from urllib.parse import urlparse

import pytest
from playwright.async_api import expect

pytestmark = pytest.mark.asyncio(loop_scope="session")

GREETING = re.compile(r"^Good (morning|afternoon|evening), .+")
CHIPS = (
    "What are my options for live IT support?",
    "What is the Okta Voice survey?",
    "Help with 2027 Open Enrollment",
)
SIDEBAR_ITEMS = ("New Chat", "Connect Tools", "My Tickets", "Recents")
COLLAPSED_LABELS = ("Expand sidebar", "New Chat", "Connect Tools", "My Tickets", "Log Out")


async def _open_landing(page, app_url):
    await page.goto(f"{app_url}/")
    await expect(page.get_by_role("heading", name=GREETING)).to_be_visible()


async def test_req01_landing_greeting(page, app_url):
    await _open_landing(page, app_url)


async def test_req02_landing_suggestion_chips(page, app_url):
    await _open_landing(page, app_url)
    for chip in CHIPS:
        await expect(page.get_by_text(chip, exact=True)).to_be_visible()


async def test_req03_landing_legal_footer(page, app_url):
    await _open_landing(page, app_url)
    await expect(page.get_by_text("Okta One is AI-powered.")).to_be_visible()
    learn_more = page.get_by_role("link", name="Learn more")
    await expect(learn_more).to_be_visible()
    await expect(learn_more).to_have_attribute("target", "_blank")


async def test_req04_sidebar_items(page, app_url):
    await _open_landing(page, app_url)
    await expect(page.locator('[aria-label="Okta One logo"]').first).to_be_visible()
    for label in SIDEBAR_ITEMS:
        await expect(page.get_by_text(label, exact=True).first).to_be_visible()


async def test_req05_contact_menu_items_and_outside_click(page, app_url):
    await _open_landing(page, app_url)
    await page.get_by_label("Contact options", exact=True).first.click()
    report_issue = page.get_by_role("menuitem", name="Report an Issue", exact=True)
    await expect(report_issue).to_be_visible()
    await expect(page.get_by_role("menuitem", name="Feedback & Ideas", exact=True)).to_be_visible()
    # The menu closes on a mouse click outside it (a document-level mousedown listener).
    await page.get_by_role("heading", name=GREETING).click()
    await expect(report_issue).to_be_hidden()


async def test_req06_account_menu_shows_log_out(page, app_url):
    await _open_landing(page, app_url)
    await page.get_by_label("Account options", exact=True).first.click()
    await expect(page.get_by_role("menuitem", name="Log out", exact=True)).to_be_visible()


async def test_req07_sidebar_collapses_and_expands(page, app_url):
    await _open_landing(page, app_url)
    await page.locator("[data-sidenav-toggle]").first.click()
    for label in COLLAPSED_LABELS:
        await expect(page.get_by_label(label, exact=True).first).to_be_visible()
    await page.get_by_label("Expand sidebar", exact=True).first.click()
    await expect(page.get_by_text("Recents", exact=True).first).to_be_visible()


async def test_req08_connect_tools_opens_connectors_page(page, app_url):
    await _open_landing(page, app_url)
    await page.get_by_text("Connect Tools", exact=True).first.click()
    await expect(page).to_have_url(re.compile(r"/connectors/?(\?.*)?$"))
    await expect(page.get_by_role("heading", name="Connect apps", exact=True).first).to_be_visible()
    await expect(
        page.get_by_text(
            "Connect your work apps to get answers based on your information "
            "and take action in Okta One.",
            exact=True,
        )
    ).to_be_visible()
    await expect(page.get_by_role("heading", name=re.compile(r"^Your apps \(\d+\)$"))).to_be_visible()


async def test_req09_connectors_lists_servicenow_and_workday(page, app_url):
    await page.goto(f"{app_url}/connectors")
    await expect(page.get_by_text("ServiceNow", exact=True)).to_be_visible()
    await expect(
        page.get_by_text("Create support tickets and check their status.", exact=True)
    ).to_be_visible()
    # The Workday heading also holds a "New" badge, so its name is "Workday New".
    await expect(page.get_by_role("heading", name=re.compile(r"^Workday"))).to_be_visible()
    await expect(
        page.get_by_text(
            "Get answers about your time off, benefits, and employee information.",
            exact=True,
        )
    ).to_be_visible()
    buttons = page.get_by_role("button", name=re.compile(r"^Connect(ed)?$"))
    assert await buttons.count() >= 2, "expected at least two Connect/Connected buttons"


async def test_req10_my_tickets_opens_tickets_page(page, app_url):
    await _open_landing(page, app_url)
    await page.get_by_text("My Tickets", exact=True).first.click()
    await expect(page).to_have_url(re.compile(r"/tickets/?(\?.*)?$"))
    await expect(page.get_by_role("heading", name="My Tickets", exact=True).first).to_be_visible()


async def test_req11_tickets_page_settles(page, app_url):
    await page.goto(f"{app_url}/tickets")
    table_ready = page.get_by_role("columnheader", name="Ticket", exact=True)
    not_connected = page.get_by_text(re.compile(r"We can.t find your tickets"))
    await expect(table_ready.or_(not_connected)).to_be_visible(timeout=60_000)
    if await not_connected.is_visible():
        link = page.get_by_role("link", name="Connect your tools")
        await expect(link).to_be_visible()
        assert urlparse(await link.get_attribute("href")).path == "/connectors"
    else:
        for column in ("Title", "Status", "Domain", "Opened"):
            await expect(page.get_by_role("columnheader", name=column, exact=True)).to_be_visible()


async def test_req12_welcome_modal_without_flags(new_page, app_url):
    page = await new_page(None)  # session cookie only: no modal flags
    await page.goto(f"{app_url}/")
    dialog = page.get_by_role("dialog")
    await expect(dialog.get_by_text(re.compile(r"^.+, I am Dex$"))).to_be_visible()
    await expect(dialog.get_by_role("button", name="Next", exact=True)).to_be_visible()
    await expect(dialog.get_by_role("button", name="Close", exact=True)).to_be_visible()


async def test_req13_dex_on_slack_modal_with_first_login_flag_only(new_page, app_url):
    page = await new_page({"isFirstTimeLoggingIn": "false"})
    await page.goto(f"{app_url}/")
    dialog = page.get_by_role("dialog")
    await expect(dialog.get_by_text("Dex now in Slack", exact=True)).to_be_visible()
    await expect(dialog.get_by_role("button", name="Try Dex on Slack", exact=True)).to_be_visible()


async def test_req14_no_modal_when_both_flags_set(page, app_url):
    await _open_landing(page, app_url)
    # Checking that something never appears needs a short settle time for the client-side check.
    await page.wait_for_timeout(2_000)
    await expect(page.get_by_role("dialog")).to_have_count(0)
