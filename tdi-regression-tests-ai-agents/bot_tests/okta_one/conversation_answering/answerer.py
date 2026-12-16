"""Orchestrates answering a bot's free-text question: Claude first, then
heuristics, then give up with a distinct, diagnosable error.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from .claude_answerer import analyze_with_claude
from .errors import UnansweredQuestionError
from .heuristics import generate_heuristic_answer

_NEGATIVE_ANSWERS = {"no", "reject", "decline", "cancel", "deny", "refused", "n"}

# Backstop for when the LLM's own reasoning flags a problem but still returns
# an affirmative suggested_answer anyway (the system prompt asks it not to,
# but shouldn't be the only thing standing between a self-detected error and
# blindly approving it).
_ERROR_INDICATORS_IN_REASONING = [
    "incorrect", "inaccurate", "not accurate", "doesn't match", "does not match",
    "mismatch", "inconsistent", "invalid date", "invalid input",
    "wrong date", "wrong name", "wrong amount", "wrong information",
    "should be corrected", "needs to be corrected", "silently dropped",
    "missing from the summary", "missing from the bot's", "field was missing",
    "field is missing", "detail was missing", "detail is missing",
]


def _is_negative(answer: str) -> bool:
    ans_lower = answer.strip().lower()
    return ans_lower in _NEGATIVE_ANSWERS or ans_lower.startswith(("reject", "decline", "no,", "no "))


def reasoning_flags_error(analysis: Dict) -> bool:
    """Does this Claude analysis's own reasoning admit a discrepancy?

    Exposed publicly (not just used internally by answer_bot_question) so
    callers can also validate a bot's FINAL "no response needed" completion
    message — e.g. "your name has been updated to Alex OOO-AI" — which never
    goes through answer_bot_question at all since nothing needs answering.
    """
    reasoning = (analysis.get("reasoning") or "").lower()
    return any(phrase in reasoning for phrase in _ERROR_INDICATORS_IN_REASONING)


async def answer_bot_question(
    bot_question: str,
    context: Dict,
    conversation_history: Optional[List[Dict]] = None,
    analysis: Optional[Dict] = None,
    aws_region: str = "us-west-2",
    model_id: str = "us.anthropic.claude-sonnet-4-20250514-v1:0",
    allow_generic_fallback: bool = True,
) -> str:
    """Best-effort answer to a bot's free-text question.

    Tries, in order:
      1. The `suggested_answer` from a Claude analysis (computed here, or passed
         in via `analysis` if the caller already ran one for this turn — avoids
         a duplicate Bedrock call when the caller also needs is_question/
         is_approval_request classification for this same bot response).
      2. Heuristic keyword/context matching.
      3. Giving up: raises UnansweredQuestionError.

    Never returns a negative word ("no"/"reject"/"decline"/"cancel") — this
    test automation always tries to move the request forward.

    Exception: if Claude's own reasoning flags a discrepancy in the bot's
    summary (wrong date, missing field, etc.), this skips straight to raising
    UnansweredQuestionError — heuristics has no way to "fix" or even represent
    that discrepancy, and generic yes/no keyword matching would just blindly
    affirm it too, defeating the whole point of catching it.

    allow_generic_fallback=False (pass this when matching against a fixed set
    of options, e.g. a radio group) disables the heuristic's last-resort
    prompt-restatement — that text can never match a real option, so it would
    otherwise turn an honest "can't answer" into a guaranteed mismatch.
    """
    if analysis is None:
        analysis = await analyze_with_claude(bot_question, context, conversation_history, aws_region, model_id)

    if analysis and reasoning_flags_error(analysis):
        raise UnansweredQuestionError(bot_question, context)

    if analysis:
        answer = analysis.get("suggested_answer")
        if answer and not _is_negative(answer):
            return answer

    answer = generate_heuristic_answer(bot_question, context, allow_generic_fallback=allow_generic_fallback)
    if answer and not _is_negative(answer):
        return answer

    raise UnansweredQuestionError(bot_question, context)
