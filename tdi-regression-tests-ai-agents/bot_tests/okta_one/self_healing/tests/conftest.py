"""Local async Playwright `page` fixture for self_healing unit tests.

The rest of this repo drives Playwright manually via async_playwright() inside
each test/helper rather than through pytest-playwright's (sync-only) fixtures,
so these unit tests need their own minimal async page fixture.
"""

from __future__ import annotations

import os

import pytest_asyncio
from playwright.async_api import async_playwright


@pytest_asyncio.fixture
async def page():
    async with async_playwright() as p:
        headless = os.getenv("PLAYWRIGHT_HEADLESS", "1") != "0"
        browser = await p.chromium.launch(headless=headless, slow_mo=int(os.getenv("PLAYWRIGHT_SLOW_MO", "0") or 0))
        browser_page = await browser.new_page()
        try:
            yield browser_page
        finally:
            await browser.close()
