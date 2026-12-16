"""Distinct exception type for "we don't know how to answer this" failures.

Kept separate from UI-structure failures (self_healing.LocatorResolutionError)
and from bot/business-failure detection (BOT_FAILURE_PATTERNS.md) so a triager
can tell at a glance which of the three categories broke a test.
"""

from __future__ import annotations

from typing import Dict


class UnansweredQuestionError(Exception):
    """Raised when neither Claude nor heuristics can answer the bot's question."""

    def __init__(self, bot_question: str, context: Dict):
        self.bot_question = bot_question
        self.context = context
        super().__init__(f"[UNANSWERED_QUESTION] Bot asked: {bot_question[:200]}")
