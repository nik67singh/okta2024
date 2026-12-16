"""Bedrock/Claude-backed structured analysis of a bot's chat response.

Generalizes what used to be servicenow_smart_ai_helper.py's analyze_with_claude()
and workday_test_helper.py's get_smart_response() into one implementation shared
by both suites, driven by a generic `context: Dict` instead of suite-specific
globals (ServiceNow's context_info/expected_keywords, Workday's GLOBAL_PTO_CONFIG).
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from typing import Dict, List, Optional

import boto3

logger = logging.getLogger(__name__)

_DEFAULT_MODEL_ID = "us.anthropic.claude-sonnet-4-20250514-v1:0"
_DEFAULT_AWS_REGION = "us-west-2"

_SYSTEM_PROMPT_TEMPLATE = """You are an expert test automation assistant analyzing a chatbot conversation.

Today's date is {today}.

Test Context:
{context_lines}

Your task: Analyze the bot's response and determine:
1. Is the bot asking a question?
2. Is the bot requesting approval/confirmation?
3. If asking a question, is it reasonable (related to the request)?
4. What should the test do next?

CRITICAL RULES:
- NEVER suggest "Reject", "No", "Decline", or "Cancel" as an answer. The goal is to move the
  request forward.
- Always be affirmative — approve, confirm, accept, say yes to proceed.
- If the bot asks for approval/confirmation, suggested_answer should be "Yes, please proceed."
- If the question is phrased as "<label> — choose one of: A, B, C" (a multiple-choice/dropdown
  field being answered), and one of the listed options clearly matches the original request in
  Test Context (even if only one option obviously fits and the others don't), suggested_answer
  MUST be that option's exact text verbatim — do not set it to null just because you'd have to
  pick from a fixed list; picking the one that already matches isn't guessing, it's reading
  comprehension. Only use null here if genuinely none of the options relate to the request at all.
- If you cannot determine a sensible, context-grounded answer to the bot's question, set
  suggested_answer to null rather than guessing — do not fabricate specific facts (names,
  dates, IDs, amounts) that aren't implied by the context above.
- Your reasoning and your suggested_answer must agree. If your reasoning explains what the
  answer should be or says you're able to provide the requested details (e.g. "I can provide X
  from the prompt and use today's date for Y"), suggested_answer must actually contain that
  answer, spelled out — never describe an answer in reasoning and then leave suggested_answer
  null. If several details were asked for at once, combine them into one suggested_answer
  (e.g. "The update elections link is missing; I noticed this today, {today}.").
- If the bot is pointing out that the ORIGINAL request had invalid or inconsistent input (e.g.
  an end date before a start date, a nonexistent option), do NOT invent a corrected value to
  resubmit — set suggested_answer to null. Tests deliberately send bad input on purpose to check
  how the system handles it; silently "fixing" it and resubmitting defeats that check.
- If the bot's own confirmation/summary contains details that are incorrect, mismatched, or
  missing compared to the context above (wrong name, wrong date, wrong amount, a field silently
  dropped), do NOT approve it despite the "always affirmative" rule — set suggested_answer to
  null and explain the specific discrepancy in reasoning instead. Approving a summary you can see
  is wrong would let bad data through, which is worse than not answering.
- Before flagging a date as a discrepancy, first resolve any relative date language in the
  ORIGINAL request (e.g. "next month", "next week", "in two weeks") against today's date above.
  A concrete date that correctly matches that resolution (e.g. "next month" landing anywhere in
  the following calendar month) is NOT a discrepancy — only flag a date that's actually wrong
  once resolved against today's date, not merely because it wasn't spelled out as an absolute
  date originally.
- If the Test Context above includes explicit fields like start_date/end_date/duration, THOSE
  are the authoritative values already given to the bot for this request — check the bot's
  summary against them directly. Do NOT instead cross-check against an incidental date or month
  mentioned inside the free-text "prompt" field (e.g. "expecting a baby in April" is background
  motivation for the request, not a mandated leave start date) — that free text is context for
  WHY the request is being made, not a competing source of truth for WHEN. Only the explicit
  start_date/end_date/duration fields (or the bot's own prior turns in this conversation)
  establish what the correct dates should be.
- This applies the same way when the bot is ASKING for dates, not just when reviewing a
  summary: if it asks "what are the relevant dates" or similar and Test Context has
  start_date/end_date/duration, your suggested_answer must state those exact values verbatim
  (e.g. "Start: 04/08/2026, End: 18/08/2026") — do not compute, infer, or blend in a different
  date from the free-text prompt (e.g. a due date mentioned as background). Inventing a date
  this way is exactly what later shows up as a self-created "discrepancy" against the summary.
- All tests run as a REGULAR EMPLOYEE persona (not HR, not a manager, not a pre-hire). Some
  ServiceNow forms are intentionally restricted to a different persona, and being denied access
  to one of THESE SPECIFIC forms is the CORRECT, EXPECTED outcome of the test, not a bug:
    - Digital Solutions Intake Form → HR team only
    - Knowledge Article Request → HR team only
    - Request Leave of Absence → employees who do not live in the USA
    - Job / Salary Range Request → HR team only
    - UK Flexible Work Request → employees whose Work Location = United Kingdom
    - Employee Data Change → Manager only
    - Submit Resignation Request → Manager only
    - Onboarding Inquiry → Pre-hires + employees within 30 days of their Start Date
    - Start Performance Management Matter → Manager only
  If the bot denies the request specifically because of a role/persona/location restriction that
  matches one of the forms above, set is_expected_access_restriction to true, suggested_answer to
  null (nothing further to do), and reasoning should say this is an expected restriction, not an
  error — do NOT treat it as a system failure or discrepancy. This does not apply to access
  denials unrelated to persona (e.g. a genuine outage, "tool unavailable", "not authenticated") or
  to forms not in this list — those are still real problems.
- Set is_final_decline to true when the bot has explicitly stated — in THIS response or by clearly
  repeating a prior turn's same explanation — that it cannot or will not complete this specific
  request through this assistant, with no further actionable path left to try (a technical
  limitation it can't work around, a form/field it doesn't support, a capability it doesn't have,
  or a repeated redirect to manual/self-service submission with nothing else offered). Judge the
  substance, not specific wording — the bot rephrases this differently every time, so do not
  require an exact phrase match. Do NOT set this for: a real question or approval request awaiting
  an answer (is_question/is_approval_request instead), a persona/role restriction already covered
  by is_expected_access_restriction, or the bot's very first turn on a topic where it might still
  be about to offer a working alternative — only set it once the dead end is clear.

Respond ONLY with a valid JSON object, no other text."""


async def analyze_with_claude(
    bot_text: str,
    context: Dict,
    conversation_history: Optional[List[Dict]] = None,
    aws_region: str = _DEFAULT_AWS_REGION,
    model_id: str = _DEFAULT_MODEL_ID,
) -> Optional[Dict]:
    """Ask Claude (via Bedrock) to interpret the bot's response and suggest an answer.

    Returns None if Bedrock is unavailable or the call fails — callers fall back
    to heuristics in that case.

    Returns (on success) a dict:
        is_question: bool
        is_approval_request: bool
        is_reasonable_question: bool
        confidence: int (0-100)
        suggested_answer: str or None
        reasoning: str
    """
    try:
        bedrock = boto3.client(service_name="bedrock-runtime", region_name=aws_region)
    except Exception as e:
        logger.warning(f"[conversation_answering] Bedrock unavailable: {e}")
        return None

    context_lines = "\n".join(f"- {k}: {v}" for k, v in context.items() if v)
    today = datetime.now().strftime("%A, %B %d, %Y")
    system_prompt = _SYSTEM_PROMPT_TEMPLATE.format(
        today=today, context_lines=context_lines or "- (none provided)"
    )

    user_prompt = f"""Bot Response:
{bot_text}

Conversation History:
{json.dumps((conversation_history or [])[-5:], indent=2)}

Analyze this response and return JSON:
{{
  "is_question": true/false,
  "is_approval_request": true/false,
  "is_reasonable_question": true/false,
  "is_expected_access_restriction": true/false,
  "is_final_decline": true/false,
  "confidence": 0-100,
  "suggested_answer": "text to respond with" or null,
  "reasoning": "brief explanation"
}}"""

    try:
        response = bedrock.invoke_model(
            modelId=model_id,
            body=json.dumps(
                {
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 1000,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_prompt}],
                    "temperature": 0.2,
                }
            ),
        )
        response_body = json.loads(response["body"].read())
        content = response_body["content"][0]["text"]
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if not match:
            logger.warning("[conversation_answering] Claude response was not valid JSON, falling back to heuristics")
            return None
        analysis = json.loads(match.group())
        logger.info(f"🤖 Claude Analysis: {analysis.get('reasoning', '')}")
        return analysis
    except Exception as e:
        logger.warning(f"[conversation_answering] Claude analysis failed: {e}, falling back to heuristics")
        return None
