"""Keyword -> context-field heuristic answer matching.

Generalizes ServiceNow's regex-mining-from-prompt approach
(generate_heuristic_answer) and Workday's fixed-field lookup (the elif-chains
in have_conversation()/get_bot_response_raw()) into one matcher driven by a
generic `context: Dict`.

Unlike the original ServiceNow implementation, this does NOT fabricate
ungrounded specifics (fake phone numbers, employee IDs, departments, etc.)
when nothing in `context` supports an answer — it returns None instead, so
the caller (answer_bot_question) can fail fast with a distinct, diagnosable
reason rather than silently injecting made-up data into a real request.
"""

from __future__ import annotations

import re
from typing import Dict, Optional

_CONFIRMATION_PHRASES = [
    "just confirm", "shall i", "should i", "want me to go ahead",
    "should i go ahead", "should i submit", "want me to submit",
    "shall i proceed", "ready to submit", "want me to create",
    "should i create", "i can open", "i can create", "i can submit",
    "would you like me to", "want me to open",
    "i'll get that submitted", "i'll submit",
    "go ahead and", "proceed with", "confirm", "proceed",
    "look right", "look correct", "look good",
]

_YES_NO_PHRASES = [
    "is that", "is this", "are you", "do you", "would you", "can you",
    "does that", "correct", "right", "sure",
]

# A WH-question ("What date would you like...", "About when do you think
# your leave will end?", "How would you like to proceed with the pattern?")
# isn't a yes/no question just because it happens to contain "would
# you"/"do you" etc. mid-sentence — a genuine yes/no question essentially
# never contains a WH-word anywhere ("Is that correct?", "Would you like to
# proceed?"), while a WH-open-question always does, possibly after a leading
# filler ("About when...", "Just to confirm, what date...") — so check for
# the WH-word anywhere, not just a strict prefix. Without this, e.g. "What
# date would you like the flexible working pattern to take effect?" got
# misread as a confirmation and answered "Yes, that's correct." instead of
# falling through to the actual date-answering heuristic below.
_WH_QUESTION_WORD_RE = re.compile(r"\b(what|when|where|which|who|how|why)\b")

# A genuine yes/no question is grammatically formed around a leading
# auxiliary verb ("Has your manager been notified...?", "Did you already
# submit...?", "Will this affect...?", or with filler before it: "Also, has
# your manager..."). Matching that structurally, rather than maintaining a
# fixed phrase list, catches auxiliaries the list doesn't happen to
# enumerate without needing a new phrase added every time a question is
# phrased with a different (but still yes/no) auxiliary. Safe to search
# anywhere (not just a strict prefix) because it's already gated on
# endswith("?") and no WH-word present — a non-WH "?" sentence containing
# one of these auxiliaries is essentially always yes/no in practice.
_YES_NO_QUESTION_STARTER_RE = re.compile(
    r"\b(is|are|was|were|do|does|did|have|has|had|can|could|will|would|should|shall)\b"
)

# "Could/Can/Would/Will you {provide|tell me|share|specify|give me|send|list|
# let me know}...?" is grammatically shaped like a yes/no question (leading
# auxiliary, no WH-word, ends in "?") but is actually a request for specific
# information, not a confirmation — e.g. "Could you provide your employee
# ID?" reads as yes/no-shaped but means "what is your employee ID?". Blindly
# replying "Yes, that's correct." answers a question that was never asked
# and leaves the real ask unaddressed; skip the yes/no branch here and fall
# through to the field-specific branches (or None) below instead.
_INFO_REQUEST_VERB_RE = re.compile(
    r"\b(provide|tell me|tell us|share|specify|give me|send|list|let me know|let us know)\b"
)

# A numbered/bulleted list ("1. KB Article Number ... 2. What needs to be
# updated? ... 3. ... a specific reason for the update ...") is a compound,
# multi-field ask, not a single question. Every branch below matches on ONE
# keyword found anywhere in the question — on a compound list, that keyword
# can easily belong to just ONE list item (e.g. "reason" inside item 3) while
# items 1 and 2 go completely unaddressed. Answering with just that one
# field's value (or worse, the generic prompt-restatement fallback) as if it
# covered the whole list is actively wrong, not just incomplete — it reads to
# the bot as a complete reply and gets submitted as ticket data. Bail out to
# None for a clearly compound question instead: an honest "can't ground this"
# beats a confidently wrong partial answer.
_LIST_MARKER_RE = re.compile(r"(?:^|\n)\s*(?:\d+[.)]|[-•*])\s+\S", re.M)

# A single-sentence, single-"?" ask can still be compound in prose form —
# "Could you provide the employee name, bonus amount, and effective date?"
# has no bullet markers and only one "?", so the two checks above miss it
# entirely. Structurally, a request verb followed (within the same clause)
# by a comma- or "and"/"or"-joined list is a reliable signal of 2+ items
# being asked for, regardless of which specific fields they are — this is
# intentionally about sentence STRUCTURE, not the field-specific keyword
# lists in the branches below, so tightening it can't change what a single-
# field question matches there.
_ENUMERATION_REQUEST_RE = re.compile(
    r"\b(?:provide|need|share|specify|confirm|give|send|tell (?:me|us)|let (?:me|us) know)\b"
    r"[^.?!]*?,[^.?!]*?\b(?:and|or)\b"
)


def _looks_like_compound_request(question: str) -> bool:
    if _LIST_MARKER_RE.search(question):
        return True
    if question.count("?") >= 2:
        return True
    return bool(_ENUMERATION_REQUEST_RE.search(question.lower()))


def generate_heuristic_answer(
    bot_question: str, context: Dict, allow_generic_fallback: bool = True
) -> Optional[str]:
    """Best-effort answer to a bot's free-text question using `context`.

    `context` may hold structured fields (start_date/end_date/duration/reason/
    address/preferred_name/business_title/time_off_type/...) and/or a
    free-text "prompt" describing the original request, mined via regex for
    names, locations, phone numbers, etc. Returns None if nothing in context
    plausibly answers the question — never fabricates specifics.

    allow_generic_fallback controls the very last resort (restating the
    original prompt) — appropriate for a free-text chat reply, but never
    useful for a dropdown/select, radio, or anything else that needs the
    answer to match one of a fixed set of options: a restated prompt can't
    match any real option, so returning it there just replaces an honest
    "couldn't determine an answer" with a guaranteed, confusing mismatch.
    Callers grounding a select/radio option should pass False.
    """
    question_lower = bot_question.lower()
    prompt = context.get("prompt") or ""
    prompt_lower = prompt.lower()

    if _looks_like_compound_request(bot_question):
        return None

    if any(phrase in question_lower for phrase in _CONFIRMATION_PHRASES):
        return "Yes, please go ahead."

    stripped_question = question_lower.strip()
    if (
        stripped_question.endswith("?")
        and not _WH_QUESTION_WORD_RE.search(stripped_question)
        and not _INFO_REQUEST_VERB_RE.search(stripped_question)
        and (
            _YES_NO_QUESTION_STARTER_RE.search(stripped_question)
            or any(word in question_lower for word in _YES_NO_PHRASES)
        )
    ):
        return "Yes, that's correct."

    # Every branch below targets a SPECIFIC atomic fact (a date, a name, an
    # ID, ...). Once the question's wording tells us WHICH fact it wants,
    # that's the only correct answer or no answer at all — falling through
    # to the generic prompt-restatement fallback further down would type a
    # restated essay into a field that's asking for e.g. a person's name or
    # an ID, which is worse than admitting we can't ground it (that garbage
    # answer gets typed into a real form field and can end up submitted as
    # actual ticket data). So each branch below `return`s unconditionally
    # once its trigger words match — the found value, or None.

    if any(word in question_lower for word in ["type of leave", "vacation or sick", "which type"]):
        return context.get("time_off_type")

    if any(word in question_lower for word in ["when", "what date", "start date", "which date", "effective date", "last day", "pay period", "date this", "date should", "date will"]):
        if any(word in question_lower for word in ["end", "return", "back"]) and context.get("end_date"):
            return context["end_date"]
        return context.get("start_date")

    if any(word in question_lower for word in ["how many days", "how long", "duration"]):
        return context.get("duration")

    # Deliberately narrow — generic words like "details"/"more info" show up in
    # requests for all sorts of unrelated information (a name, an ID, a date),
    # not just "why". Matching on them made this return the PTO "reason" field
    # for completely unrelated questions (e.g. "I need two details to update
    # your preferred name") purely because "details" was in both.
    if any(word in question_lower for word in ["reason", "why", "what for", "what's the reason"]):
        if context.get("reason"):
            return context["reason"]
        # Restating the request as its own "reason" is semantically sound
        # here (unlike using it as e.g. a person's name) — the prompt IS
        # typically why the user wants this.
        return prompt[:150] if prompt else None

    if any(word in question_lower for word in ["address", "where do you live", "what's your address"]):
        return context.get("address")

    if "last name" in question_lower:
        return context.get("last_name")

    if any(word in question_lower for word in ["preferred name", "what name", "call you"]):
        return context.get("preferred_name")

    if any(word in question_lower for word in ["business title", "job title", "position"]):
        return context.get("business_title")

    # Greenhouse/recruiting system identifiers and interviewer names —
    # checked before the generic "who/name/person" branch below, which
    # would otherwise try (and fail) to extract a name from the free-text
    # prompt instead of using these dedicated fields.
    if "greenhouse" in question_lower and any(w in question_lower for w in ["job req", "requisition", "job requisition"]):
        return context.get("greenhouse_job_req_url")
    if "greenhouse" in question_lower and any(w in question_lower for w in ["candidate", "profile"]):
        return context.get("greenhouse_candidate_profile_url")
    if "interviewer" in question_lower:
        return context.get("interviewers")

    # Person/name questions — extract from the free-text prompt, if any
    if any(word in question_lower for word in ["who", "name", "person", "employee", "manager", "buddy", "contact"]):
        name_match = re.search(r"(?:for|named?|contact|manager|report)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", prompt)
        if name_match:
            return name_match.group(1)
        return context.get("preferred_name")

    # Location/office questions
    if any(word in question_lower for word in ["where", "location", "office", "building", "city", "site"]):
        if context.get("address"):
            return context["address"]
        locations = re.findall(r"(?:from|to|in|at)\s+(?:the\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?(?:\s+office)?)", prompt)
        return locations[-1] if locations else None

    # Phone/number questions
    if any(word in question_lower for word in ["phone", "number", "extension"]):
        phone_match = re.search(r"(\d{3}[-.]?\d{4})", prompt)
        return phone_match.group(1) if phone_match else None

    # Employee ID questions
    if any(word in question_lower for word in ["employee id", "emp id", "worker id", "id number"]):
        id_match = re.search(r"(?:id|ID)\s*(?:is|:)?\s*(\d{4,6})", prompt)
        return id_match.group(1) if id_match else None

    # Priority/urgency questions — grounded in the prompt's own wording
    if any(word in question_lower for word in ["priority", "urgent", "severity"]):
        if any(word in prompt_lower for word in ["urgent", "critical", "immediately"]):
            return "High priority"
        return None

    # Email questions
    if any(word in question_lower for word in ["email", "e-mail"]):
        email_match = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", prompt)
        return email_match.group(0) if email_match else None

    # Default: restate the original request, if we have one — grounded, not
    # fabricated, but only useful for a free-text reply (see
    # allow_generic_fallback above).
    if allow_generic_fallback and prompt:
        return f"Here are the details: {prompt[:200]}"

    return None
