"""Playwright flow helper for the Okta One prompt-resilient escalation tests (BTGAI-1365).

The existing catalog harness (`catalog_test_runner.run_catalog_test` → `verify_ticket_smart_ai`)
only ever *approves* the ServiceNow ticket gate, and its send/response/approve internals are
nested inside one coroutine (not importable). This module adds the small, reusable pieces the
prompt-resilient escalation tests need on top of the existing, importable building blocks
(`LoginPage`, `start_new_chat`): multi-turn send/receive, approval-gate detection, and BOTH
Approve and Reject clicks.

Selectors were confirmed by a headed UAT probe (2026-07-14): the approval gate renders plain
`button:has-text('Approve')` / `button:has-text('Reject')`, plus aria-label 'Thumbs down' for
negative feedback. Ticket-number detection mirrors `servicenow_smart_ai_helper.py`.
"""
from __future__ import annotations

import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from playwright.async_api import Page, async_playwright

from bot_tests.okta_one.servicenow_tests.catalog_test_runner import start_new_chat
from bot_tests.okta_one.ui_tests.pages.login_page import LoginPage

# Chat input — confirmed UAT input first (placeholder 'Ask…'), then the smart-helper fallbacks.
_INPUT_SELECTORS = (
    "textarea[placeholder*='Ask']",
    '[data-testid="chat-input"]',
    'textarea[placeholder*="message"]',
    'textarea',
    'input[type="text"]',
)
_APPROVE_SELECTOR = "button:has-text('Approve'), [data-testid='approve-button']"
_REJECT_SELECTOR = "button:has-text('Reject'), button:has-text('Decline'), [data-testid='reject-button']"
_GATE_SELECTOR = f"{_APPROVE_SELECTOR}, {_REJECT_SELECTOR}"
_THUMBS_DOWN_SELECTOR = "button[aria-label='Thumbs down'], [aria-label='Thumbs down']"
_THUMBS_UP_SELECTOR = "button[aria-label='Thumbs up'], [aria-label='Thumbs up']"

# ServiceNow case-number pattern — identical to servicenow_smart_ai_helper.py:211.
_TICKET_RE = re.compile(r"\b((?:inc|ritm|req|itm|hrc|hrt|task|sctask)\d{5,10})\b", re.I)

# Offer/handoff keywords — discriminating (avoid generic "help"/"support").
OFFER_KEYWORDS = ("servicenow", "ticket", "escalat", "raise", "case", "human", "agent")


def extract_ticket_number(text: str) -> str | None:
    """Return the first ServiceNow case number in `text` (e.g. 'HRC1234567'), else None."""
    m = _TICKET_RE.search(text or "")
    return m.group(1).upper() if m else None


@asynccontextmanager
async def chat_session(creds, screenshot_dir: Path):
    """Launch a browser, log in to Okta One, open a fresh chat, and yield the ready `page`.

    `creds` is the `user_creds` fixture value (email / password / base_url). Headless is
    controlled by PLAYWRIGHT_HEADLESS (default headless), matching the catalog runner.
    """
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    headless = os.getenv("PLAYWRIGHT_HEADLESS", "1") != "0"
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()
        try:
            # Login can hit a transient UAT navigation timeout (ERR_TIMED_OUT); one retry
            # smooths that without masking a genuinely-down environment.
            last_exc: Exception | None = None
            for attempt in range(2):
                try:
                    await LoginPage(page, screenshot_dir).login(
                        creds.email, creds.password, creds.base_url
                    )
                    last_exc = None
                    break
                except Exception as exc:  # noqa: BLE001 — retry any login/navigation failure once
                    last_exc = exc
                    print(f"  [escalation] login attempt {attempt + 1} failed: {exc}", flush=True)
                    await page.wait_for_timeout(3000)
            if last_exc is not None:
                raise last_exc
            await start_new_chat(page)
            await _ensure_input_ready(page, creds.base_url)
            yield page
        finally:
            await browser.close()


async def _ensure_input_ready(page: Page, base_url: str) -> None:
    """Make sure the chat input is interactable before handing off; reload once if not.

    Occasionally the page finishes login but the chat input hasn't rendered, which made the
    first send() flake ('could not send turn'). One reload + New Chat recovers it.
    """
    sel = "textarea[placeholder*='Ask'], textarea"
    try:
        await page.locator(sel).first.wait_for(state="visible", timeout=15000)
        return
    except Exception:
        pass
    try:
        await page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
        await start_new_chat(page)
        await page.locator(sel).first.wait_for(state="visible", timeout=15000)
    except Exception:
        pass  # let send() surface the failure with its own message


async def screenshot(page: Page, screenshot_dir: Path, name: str) -> str:
    """Best-effort full screenshot → reports/screenshots/escalation/<name>.png. Returns path or ''."""
    try:
        Path(screenshot_dir).mkdir(parents=True, exist_ok=True)
        path = str(Path(screenshot_dir) / f"{name}.png")
        await page.screenshot(path=path)
        print(f"  [escalation] screenshot → {path}", flush=True)
        return path
    except Exception as exc:
        print(f"  [escalation] screenshot failed ({name}): {exc}", flush=True)
        return ""


async def send(page: Page, message: str) -> bool:
    """Type `message` into the chat input and submit. Returns True on success.

    Retries over ~20s: the input is disabled/detached while the agent is generating and
    re-enables shortly after the reply settles, so a single pass can miss it on multi-turn
    sends. Each pass tries the confirmed UAT input first, then the fallbacks.
    """
    for attempt in range(5):  # ~5 passes × (waits + 1.5s gap) ≈ up to ~20-25s
        for i, sel in enumerate(_INPUT_SELECTORS):
            try:
                field = page.locator(sel).first
                await field.wait_for(state="visible", timeout=6000 if (i == 0 and attempt == 0) else 1500)
                await field.fill(message)  # auto-waits for the element to be editable
                await field.press("Enter")
                print(f"  [escalation] sent: {message[:80]}", flush=True)
                return True
            except Exception:
                continue
        await page.wait_for_timeout(1500)  # input likely still disabled mid-generation
    print("  [escalation] could not find chat input", flush=True)
    return False


def _is_intermediate(text: str) -> bool:
    t = text.lower().strip()
    if t.startswith("consulting") or t.startswith("done consulting"):
        return True
    if t in ("thinking", "thinking...", "loading...", "processing..."):
        return True
    return len(t) < 100 and ("consulting" in t or "thinking" in t)


async def wait_response(page: Page, timeout_ms: int = 90_000) -> str:
    """Poll body text until the bot's reply stabilizes; return the full visible body text.

    Returns body text (not just the delta) — callers assert with `in` / `extract_ticket_number`,
    so the full transcript is the most robust surface and avoids brittle diffing. Skips
    'Consulting…/thinking' intermediate states.
    """
    poll_ms, elapsed, last, stable = 2000, 0, "", 0
    baseline = await page.inner_text("body")
    while elapsed < timeout_ms:
        await page.wait_for_timeout(poll_ms)
        elapsed += poll_ms
        body = await page.inner_text("body")
        if body == baseline:
            stable = 0
            continue
        last_line = next((s for s in reversed(body.strip().split("\n")) if s.strip()), "")
        if _is_intermediate(last_line):
            stable = 0
            continue
        if body == last:
            stable += 1
            if stable >= 2:
                return body
        else:
            last, stable = body, 0
    return last or baseline


async def approval_gate_visible(page: Page) -> bool:
    """True if the HITL Approve/Reject gate is currently shown."""
    try:
        return await page.locator(_GATE_SELECTOR).first.is_visible()
    except Exception:
        return False


async def _click(page: Page, selector: str, label: str) -> bool:
    btn = page.locator(selector).first
    try:
        if await btn.is_visible():
            await btn.click()
            print(f"  [escalation] clicked {label}", flush=True)
            return True
    except Exception:
        pass
    print(f"  [escalation] {label} button not found/clickable", flush=True)
    return False


async def click_approve(page: Page) -> bool:
    return await _click(page, _APPROVE_SELECTOR, "Approve")


async def click_reject(page: Page) -> bool:
    return await _click(page, _REJECT_SELECTOR, "Reject")


async def thumbs_down(page: Page) -> bool:
    """Click the 'Thumbs down' negative-feedback control on the last bot reply (best-effort)."""
    return await _click(page, _THUMBS_DOWN_SELECTOR, "Thumbs down")


async def thumbs_up(page: Page) -> bool:
    """Click the 'Thumbs up' positive-feedback control on the last bot reply (best-effort)."""
    return await _click(page, _THUMBS_UP_SELECTOR, "Thumbs up")


async def feedback_controls_visible(page: Page) -> bool:
    """True if thumbs up/down feedback controls are present on the latest bot reply."""
    try:
        return await page.locator(f"{_THUMBS_UP_SELECTOR}, {_THUMBS_DOWN_SELECTOR}").first.is_visible()
    except Exception:
        return False


async def wait_for_feedback_controls(page: Page, timeout_s: int = 90) -> bool:
    """Poll until the thumbs feedback controls appear (they render on the FINAL answer, after
    any 'let me look into this' interstitial; UAT answer latency varies, hence the generous
    window). Returns False if they never show within timeout."""
    for _ in range(max(1, timeout_s // 2)):
        if await feedback_controls_visible(page):
            return True
        await page.wait_for_timeout(2000)
    return await feedback_controls_visible(page)
