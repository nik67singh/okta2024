"""Shared helpers for capturing and diffing the bot's chat page text.

Used by both the Workday and ServiceNow test helpers, since both poll the
same chat UI shell (same sidebar, same streaming/placeholder states) for the
bot's next reply.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional

from playwright.async_api import Page

from bot_tests.okta_one.self_healing import LocatorResolutionError, resolve_locator

logger = logging.getLogger(__name__)

# MUI generates a random per-build hash prefix (seen so far: "ejmbfszhv-mdmlig",
# "pfts-mdmlig") but the "-mdmlig" suffix is stable across deploys — match on
# that instead of a pinned hash so this doesn't go stale on every rebuild.
_LOADING_INDICATOR_CANDIDATES = [
    '[class*="MuiBox-root"][class*="-mdmlig"]',
    '[class*="-mdmlig"]',
]


async def wait_for_loading_cycle(
    page: Page,
    screenshot_dir: Optional[Path] = None,
    healed_selectors: Optional[List[Dict]] = None,
    hidden_timeout_ms: int = 90_000,
    not_found_wait_ms: int = 5_000,
) -> None:
    """Wait for the loading/thinking indicator to appear then disappear.

    An event-driven signal that the bot has actually finished processing,
    rather than blindly polling the page's text for N consecutive stable
    reads regardless of how fast the bot really responded.

    In practice the indicator selector has been consistently failing to
    resolve at all (every turn, every suite — "Loading element not found
    with any selector"), so the fixed fallback below is the common case, not
    a rare miss. It used to be 30s, a blind wait that added nothing: the
    caller's own stability-polling loop already re-verifies the response is
    actually done afterward (that's the real safety net, not this wait), so
    30s here was pure dead time on every single turn. Trimmed to a small
    grace period for the page to start rendering, not a guess at how long a
    full reply takes.
    """
    try:
        loading = await resolve_locator(
            page,
            key="chat.loading_indicator",
            candidates=_LOADING_INDICATOR_CANDIDATES,
            description="the loading/thinking indicator shown while the bot is processing",
            screenshot_dir=screenshot_dir,
            healed_selectors=healed_selectors,
            timeout_ms=3000,
            heal=False,  # legitimately absent on fast replies — don't pay Bedrock latency for that
        )
        logger.info("✓ Loading element appeared")
        logger.info("⏳ Waiting for loading element to disappear...")
        await loading.wait_for(state="hidden", timeout=hidden_timeout_ms)
        logger.info("✓ Loading element disappeared")
    except LocatorResolutionError:
        logger.warning("⚠️ Loading element not found with any selector, using fixed wait...")
        await page.wait_for_timeout(not_found_wait_ms)
    except Exception as e:
        logger.warning(f"⚠️ Error waiting for loading: {e}")
        await page.wait_for_timeout(not_found_wait_ms)

# A trailing colon/lead-in with nothing after it strongly suggests the rest of
# a streaming, multi-part reply (e.g. a bulleted list of what it still needs)
# hadn't rendered/been captured yet — see looks_truncated().
_TRUNCATION_MARKERS = (":", "i need:", "i need", "here's how", "here is how", "the following:")


def looks_truncated(text: str) -> bool:
    """Heuristic: does this look like the intro of a bulleted/multi-part reply
    whose actual content (a list of needed details, steps, etc.) hasn't
    rendered yet, rather than a genuinely complete message?
    """
    stripped = text.strip()
    if not stripped:
        return True
    return stripped.lower().endswith(_TRUNCATION_MARKERS)


_PLACEHOLDER_TEXTS = {"thinking", "thinking...", "loading", "loading...", ""}


def looks_like_placeholder(text: str) -> bool:
    """Is this just a transient "still working" indicator rather than real
    content? Distinct from looks_truncated(): a real message can be
    incomplete, but "Thinking" isn't the start of anything — waiting longer
    replaces it entirely rather than extending it.
    """
    return text.strip().lower() in _PLACEHOLDER_TEXTS


# The sidebar's auto-generated conversation title (e.g. "Preferred Name
# Change") changes per test/run, so it can't be filtered by exact string like
# the rest of the static chrome each helper's own clean_bot_text() strips.
# Hiding the sidebar's DOM subtree in the LIVE document (not a detached clone
# — innerText needs real layout to know what's actually rendered, and a
# detached clone has none, which let hidden <script>/hydration-payload text
# leak through as if it were visible) removes it from body.innerText
# regardless of what it says, then restores the original inline display value.
#
# A hover tooltip showing another sidebar item's title (e.g. a leftover
# mouse position from a prior action landing on a "Recent" row) renders via
# a portal attached directly to <body>, NOT inside the sidebar subtree
# above — hiding the sidebar alone doesn't hide it. Confirmed live: a
# completely unrelated thread's title ("YubiKey Lost Ticket") leaked into a
# different test's captured response this way, corrupting it into
# unparseable text. Tooltip libraries render via role="tooltip" (the ARIA
# standard for this widget) regardless of which one is in use here, so hide
# every element matching that role too, the same hide/capture/restore way.
_MAIN_CONTENT_TEXT_JS = """() => {
    const newChatCandidates = Array.from(document.querySelectorAll('button, a, div[role="button"]'))
        .filter(el => (el.innerText || '').trim() === 'New Chat');
    let sidebar = null;
    for (const btn of newChatCandidates) {
        let node = btn;
        for (let i = 0; i < 8 && node; i++) {
            if ((node.innerText || '').includes('RECENT')) {
                sidebar = node;
                break;
            }
            node = node.parentElement;
        }
        if (sidebar) break;
    }
    const tooltips = Array.from(document.querySelectorAll('[role="tooltip"]'));
    const restore = [];
    if (sidebar) {
        restore.push([sidebar, sidebar.style.display]);
        sidebar.style.display = 'none';
    }
    for (const tip of tooltips) {
        restore.push([tip, tip.style.display]);
        tip.style.display = 'none';
    }
    const text = document.body.innerText;
    for (const [el, previousDisplay] of restore) {
        el.style.display = previousDisplay;
    }
    return text;
}"""


async def capture_main_content_text(page: Page) -> str:
    """document.body.innerText, minus the sidebar's DOM subtree.

    Falls back to the plain body text if the sidebar can't be located (e.g.
    layout changes) so a selector miss here degrades to the old behavior
    rather than breaking capture entirely.
    """
    try:
        return await page.evaluate(_MAIN_CONTENT_TEXT_JS)
    except Exception:
        logger.warning("Sidebar-exclusion capture failed, falling back to full body text")
        return await page.inner_text('body')


async def send_chat_message(
    page: Page,
    message: str,
    screenshot_dir: Optional[Path] = None,
    healed_selectors: Optional[List[Dict]] = None,
) -> bool:
    """Send a raw message to the bot's chat input.

    Mirrors the send_message() closure already proven inside
    servicenow_smart_ai_helper.py's verify_ticket_smart_ai — hoisted here so
    lighter-weight callers (e.g. a post-ticket "do you still remember X?"
    follow-up check) don't need the full ticket-creation state machine just
    to send one more message.
    """
    try:
        input_field = await resolve_locator(
            page,
            key="chat.chat_input",
            candidates=[
                '[data-testid="chat-input"]',
                'textarea[placeholder*="message"]',
                'input[type="text"]',
                'textarea',
            ],
            description="the chat message input field",
            screenshot_dir=screenshot_dir,
            healed_selectors=healed_selectors,
            timeout_ms=5000,
        )
        await input_field.fill(message, timeout=150_000)
        await input_field.press('Enter')
        logger.info(f"💬 Sent: {message[:100]}...")
        return True
    except LocatorResolutionError:
        logger.error("✗ Could not find chat input field with any selector")
        return False
    except Exception as e:
        logger.error(f"✗ Failed to send message: {e}")
        return False


async def wait_for_bot_response(
    page: Page,
    baseline: Optional[str] = None,
    screenshot_dir: Optional[Path] = None,
    healed_selectors: Optional[List[Dict]] = None,
    poll_interval_ms: int = 1000,
    required_stable: int = 2,
    timeout_ms: int = 60_000,
) -> Optional[str]:
    """Poll for the bot's new response text after a message was sent.

    A minimal, suite-agnostic version of the polling loop embedded in both
    Workday's and ServiceNow's get_bot_response() — for callers that just
    need one more turn's text (e.g. a context-retention follow-up check)
    without the full approval/retry/dynamic-form state machine. Captures its
    own baseline if one isn't passed in.
    """
    if baseline is None:
        baseline = await capture_main_content_text(page)

    await wait_for_loading_cycle(page, screenshot_dir=screenshot_dir, healed_selectors=healed_selectors)

    elapsed_ms = 0
    last_body = ""
    stable_count = 0
    while elapsed_ms < timeout_ms:
        await page.wait_for_timeout(poll_interval_ms)
        elapsed_ms += poll_interval_ms

        current_body = await capture_main_content_text(page)
        if current_body == baseline:
            stable_count = 0
            continue

        if current_body == last_body:
            stable_count += 1
            if stable_count >= required_stable:
                response = extract_new_content(baseline, current_body)
                if response and looks_truncated(response) and elapsed_ms < timeout_ms:
                    logger.warning(f"⚠️ Response looks truncated, waiting for more: {response[:80]!r}")
                    stable_count = 0
                    continue
                return response
        else:
            last_body = current_body
            stable_count = 0

    if last_body and last_body != baseline:
        return extract_new_content(baseline, last_body)
    return None


def extract_new_content(baseline: str, current: str) -> Optional[str]:
    """Extract what's new in current compared to baseline.

    Line-based set difference rather than a character-prefix diff: the
    sidebar prepends each new conversation to "Recent" as soon as the first
    message is sent, which shifts everything below it and breaks prefix
    alignment (a prefix diff then dumps the whole misaligned tail — sidebar
    chrome and all — as "new content"). Any line whose exact text already
    existed anywhere in the baseline is excluded regardless of its new
    position; only genuinely new lines survive, in page order.

    Returns the raw joined new lines (not chrome-cleaned) — callers apply
    their own suite-specific clean_bot_text() afterward.
    """
    baseline_lines = {line.strip() for line in baseline.split('\n') if line.strip()}
    new_lines = [
        line.strip() for line in current.split('\n')
        if line.strip() and line.strip() not in baseline_lines
    ]
    new_content = '\n'.join(new_lines).strip()
    return new_content or None
