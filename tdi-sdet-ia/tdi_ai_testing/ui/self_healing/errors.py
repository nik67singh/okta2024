"""Distinct exception type for UI-structure locator failures (moved from the QA repo).

Kept separate from bot/business-failure detection (see BOT_FAILURE_PATTERNS.md)
so a "the UI changed and even AI healing couldn't find the element" failure is
never confused with "the bot itself is broken".
"""

from __future__ import annotations

from typing import List, Optional


class LocatorResolutionError(Exception):
    """Raised when a logical element can't be resolved.

    ``heal_attempted`` distinguishes the two ways this happens, because they mean
    different things to whoever reads the failure:

      True  — the candidate selectors failed AND Bedrock could not propose a working
              selector either. The UI has most likely changed.
      False — the caller passed ``heal=False``, so healing was deliberately skipped.
              Callers do that for elements that are legitimately often absent (a
              conditional button, a spinner that may never render), where paying LLM
              latency to confirm "not present" is waste. This is usually an expected
              outcome, not a regression.

    Defaults to False: an unset flag must not assert that healing ran.
    """

    def __init__(
        self,
        key: str,
        description: str,
        candidates_tried: List[str],
        screenshot_path: Optional[str] = None,
        heal_attempted: bool = False,
    ):
        self.key = key
        self.description = description
        self.candidates_tried = candidates_tried
        self.screenshot_path = screenshot_path
        self.heal_attempted = heal_attempted
        tried = (
            f"Tried {len(candidates_tried)} candidate selector(s) and AI healing; all failed."
            if heal_attempted
            else f"Tried {len(candidates_tried)} candidate selector(s); "
                 f"AI healing was skipped (heal=False)."
        )
        message = (
            f"[UI_STRUCTURE_CHANGE] Could not resolve locator '{key}' ({description}). "
            f"{tried} "
            f"Screenshot: {screenshot_path or 'n/a'}"
        )
        super().__init__(message)
