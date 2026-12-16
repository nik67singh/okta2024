"""Chat page object for Okta One — standard Material UI (no shadow DOM)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List

from playwright.async_api import Locator, Page


_GREETING = re.compile(r"^Good (morning|afternoon|evening)", re.I)


def landing_heading(page: Page) -> Locator:
    """Locator matching the authenticated landing heading in either environment:
    the new (dev) personalized greeting OR the legacy (uat) empty-state heading.
    """
    return page.get_by_role("heading", name=_GREETING).or_(
        page.locator('h1:has-text("What can I help you with?")')
    )

from bot_tests.okta_one.self_healing import LocatorResolutionError, resolve_locator, resolve_selector_string

_ANSWER_PARAGRAPH_CANDIDATES = [
    'p[class*="MuiTypography-body1"]',
    '[data-testid="chat-message"] p',
    '.MuiBox-root p',
]


class ChatPage:
    """Interacts with the Okta One full-page chat interface."""

    def __init__(self, page: Page, screenshot_dir: Path):
        self.page = page
        self.screenshot_dir = screenshot_dir
        self.healed_selectors: List[Dict] = []

    def _screenshot_path(self, name: str) -> str:
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        return str(self.screenshot_dir / f"{name}.png")

    async def wait_for_ready(self) -> str:
        """Wait for the chat textarea to be visible. Returns 'ready' or 'timeout'."""
        print("  [chat] Waiting for chat input …", flush=True)
        try:
            await resolve_locator(
                self.page,
                key="chat.input_textarea",
                candidates=["textarea[placeholder*='Ask anything across']", "textarea[placeholder*='Ask me about']", "textarea"],
                description="the chat message input textarea",
                screenshot_dir=self.screenshot_dir,
                healed_selectors=self.healed_selectors,
                timeout_ms=15_000,
            )
            print("  [chat] Chat input ready", flush=True)
            return "ready"
        except LocatorResolutionError:
            print("  [chat] Timeout waiting for chat input", flush=True)
            await self.page.screenshot(path=self._screenshot_path("chat_timeout"))
            return "timeout"

    async def send_message(self, message: str) -> str:
        """Type a message and submit it. Returns 'sent' or error."""
        print(f"  [chat] Typing: '{message}' …", flush=True)

        textarea = await resolve_locator(
            self.page,
            key="chat.input_textarea",
            candidates=["textarea[placeholder*='Ask anything across']", "textarea[placeholder*='Ask me about']", "textarea"],
            description="the chat message input textarea",
            screenshot_dir=self.screenshot_dir,
            healed_selectors=self.healed_selectors,
            timeout_ms=5_000,
        )
        await textarea.fill(message)
        await self.page.screenshot(path=self._screenshot_path("04_message_typed"))

        submit_btn = await resolve_locator(
            self.page,
            key="chat.submit_button",
            candidates=["button[type='submit']"],
            description="the chat message submit button",
            screenshot_dir=self.screenshot_dir,
            healed_selectors=self.healed_selectors,
            timeout_ms=5_000,
        )
        await submit_btn.click()
        print("  [chat] Message submitted", flush=True)
        await self.page.screenshot(path=self._screenshot_path("05_message_sent"))
        return "sent"

    async def _resolve_answer_selector(self) -> str:
        return await resolve_selector_string(
            self.page,
            key="chat.answer_paragraph",
            candidates=_ANSWER_PARAGRAPH_CANDIDATES,
            description="the paragraph elements containing the chatbot's answer text in the chat transcript",
            screenshot_dir=self.screenshot_dir,
            healed_selectors=self.healed_selectors,
        )

    async def _get_paragraph_count(self) -> int:
        """Get current count of answer paragraphs on page."""
        try:
            answer_selector = await self._resolve_answer_selector()
        except LocatorResolutionError:
            answer_selector = _ANSWER_PARAGRAPH_CANDIDATES[0]
        return await self.page.evaluate(
            "(sel) => document.querySelectorAll(sel).length", answer_selector
        )

    async def capture_response(self, user_message: str, timeout_s: int = 90, skip_paragraphs: int = 0) -> str:
        """Wait for the bot's final answer to appear after the Thinking phase completes.

        Args:
            user_message: The message that was sent (filtered from captured text).
            timeout_s: Max wait time in seconds.
            skip_paragraphs: Number of existing paragraphs to skip (for multi-turn,
                pass the paragraph count from before sending the message).
        """
        print(f"  [chat] Waiting for bot answer (up to {timeout_s}s) …", flush=True)

        try:
            answer_selector = await self._resolve_answer_selector()
        except LocatorResolutionError:
            # Nothing on the page matches any known/healed pattern yet (e.g. no
            # reply has streamed in at all) — fall back to the primary default
            # and let the polling loop below time out naturally if it's truly broken.
            answer_selector = _ANSWER_PARAGRAPH_CANDIDATES[0]

        response_text = await self.page.evaluate("""(args) => {
            const [userMessage, timeoutMs, skipCount, answerSelector] = args;
            return new Promise((resolve) => {
                let attempts = 0;
                let lastText = '';
                let stableCount = 0;
                const maxAttempts = timeoutMs / 1000;
                let thinkingDone = false;

                const ROUTING_PATTERNS = [
                    'I should consult',
                    'skill to get the best answer',
                    'consulting',
                    'done consulting',
                    'all good',
                ];

                const interval = setInterval(() => {
                    attempts++;

                    const paragraphs = document.querySelectorAll(answerSelector);
                    const allParas = Array.from(paragraphs);

                    // Skip paragraphs from previous messages
                    const newParas = allParas.slice(skipCount);

                    const allParaTexts = newParas
                        .map(el => el.innerText?.trim())
                        .filter(t => t && t.length > 10)
                        .filter(t => t !== userMessage)
                        .filter(t => !t.includes('Okta One uses generative AI'))
                        .filter(t => !t.includes('Ask anything across'));

                    // Separate routing text from actual answer text
                    const answerTexts = allParaTexts.filter(t =>
                        !ROUTING_PATTERNS.some(p => t.toLowerCase().includes(p.toLowerCase()))
                    );

                    const candidate = answerTexts.join('\\n');

                    // If we have answer text (non-routing), start stability check
                    if (candidate.length > 20) {
                        if (!thinkingDone) {
                            thinkingDone = true;
                        }
                        if (candidate === lastText) {
                            stableCount++;
                        } else {
                            stableCount = 0;
                            lastText = candidate;
                        }
                        if (stableCount >= 5) {
                            clearInterval(interval);
                            resolve(candidate);
                        }
                    }

                    // Fallback: if only routing text stable for 15s, accept it
                    if (!thinkingDone && allParaTexts.length > 0) {
                        const routingCandidate = allParaTexts.join('\\n');
                        if (routingCandidate === lastText) {
                            stableCount++;
                        } else {
                            stableCount = 0;
                            lastText = routingCandidate;
                        }
                        if (stableCount >= 15) {
                            clearInterval(interval);
                            resolve(routingCandidate);
                        }
                    }

                    if (attempts >= maxAttempts) {
                        clearInterval(interval);
                        resolve(lastText || '');
                    }
                }, 1000);
            });
        }""", [user_message, timeout_s * 1000, skip_paragraphs, answer_selector])

        await self.page.screenshot(path=self._screenshot_path("06_response_captured"))
        print(f"  [chat] Response ({len(response_text)} chars): {response_text[:80]}…", flush=True)
        return response_text
