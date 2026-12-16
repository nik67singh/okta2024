"""
SMART AI Helper with Hallucination Detection for ServiceNow Ticket Creation Tests

Flow Logic:
1. User sends initial request
2. Bot responds:
   - ✅ If asking 1 reasonable question → Answer it
   - ✅ If asking for approval → Send approval
   - ✅ If ticket created → SUCCESS
   - ❌ If "Consulting"/"access error" → FAIL (bot bug)
3. After answering question:
   - ✅ If bot asks for approval → Send approval
   - ✅ If ticket created → SUCCESS
   - ❌ If bot asks ANOTHER question (2nd) → Check if reasonable
   - ❌ If bot asks 3rd question → FAIL (hallucinating)
4. After approval:
   - ✅ If ticket created → SUCCESS
   - ❌ If error/consulting → FAIL (bot bug)
   - ❌ If asking more questions → FAIL (confused)

Key Limits:
- Max 7 questions from bot (more = hallucinating)
- Max 3 approvals (more = stuck in loop)
- Any "Consulting"/"access error" = immediate FAIL
- Same response twice = bot stuck (immediate FAIL)
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from playwright.async_api import Page

from bot_tests.okta_one.conversation_answering import (
    UnansweredQuestionError,
    analyze_with_claude,
    answer_bot_question,
)
from bot_tests.okta_one.utils.dynamic_form import fill_dynamic_form
from bot_tests.okta_one.utils.response_capture import (
    capture_main_content_text,
    extract_new_content,
    looks_truncated,
    wait_for_loading_cycle,
)
from bot_tests.okta_one.self_healing import LocatorResolutionError, resolve_locator

logger = logging.getLogger(__name__)

# Reasonable synthetic defaults for form fields these tests otherwise have no
# real value for (dates, duration) — mirrors Workday's GLOBAL_PTO_CONFIG
# approach: a consistent generic default lets leave/time-off forms actually
# get filled and submitted instead of always failing at "what date" with
# nothing to answer with. No test file currently passes context_info with
# its own dates, but if one ever does, that takes precedence (see
# answer_context construction below).
_DURATION_UNIT_DAYS = {"day": 1, "week": 7, "month": 30}
_DURATION_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}
_DURATION_RE = re.compile(
    r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)[\s-]*(day|week|month)s?\b"
)


def _next_start_of_december(reference: datetime) -> datetime:
    """The nearest upcoming December 1st, rolled forward a year if this
    year's has already passed, and nudged off a weekend (HR/leave forms
    starting on a Saturday/Sunday reads as an obviously synthetic date to
    the bot) to the following Monday.
    """
    candidate = datetime(reference.year, 12, 1)
    if candidate.date() < reference.date():
        candidate = datetime(reference.year + 1, 12, 1)
    if candidate.weekday() == 5:  # Saturday
        candidate += timedelta(days=2)
    elif candidate.weekday() == 6:  # Sunday
        candidate += timedelta(days=1)
    return candidate


def _default_date_context(prompt: str) -> Dict:
    """Synthetic start_date/end_date/duration for a request, sized to
    whatever duration the prompt itself mentions (e.g. "two months", "3
    weeks", "10 days"). A single fixed default duration (e.g. always "2
    weeks") creates exactly the kind of inconsistency the bot's own
    discrepancy-check correctly flags — requesting "two months" of leave but
    only being given a 2-week window. Falls back to a generic 2-week
    default when the prompt doesn't mention a duration at all.

    Starts from the nearest upcoming December 1st (a weekday) rather than
    "N days from today" — a fixed, predictable anchor is easier to reason
    about across a long multi-batch test run than a constantly-shifting
    relative offset.
    """
    match = _DURATION_RE.search(prompt.lower())
    if match:
        qty_str, unit = match.groups()
        qty = int(qty_str) if qty_str.isdigit() else _DURATION_NUMBER_WORDS[qty_str]
        duration_days = qty * _DURATION_UNIT_DAYS[unit]
        duration_label = f"{qty} {unit}{'s' if qty != 1 else ''}"
    else:
        duration_days = 14
        duration_label = "2 weeks"
    start = _next_start_of_december(datetime.now())
    end = start + timedelta(days=duration_days)
    return {
        "start_date": start.strftime("%d/%m/%Y"),
        "end_date": end.strftime("%d/%m/%Y"),
        "duration": duration_label,
    }


# Recruiting-flavored requests often need a specific system identifier
# (a Greenhouse job req link, a candidate's profile link, interviewer
# names) that no synthetic test context can honestly ground — per the
# "never fabricate" rule elsewhere, those correctly fail. But for THIS
# suite the goal is validating ticket creation and form/category
# visibility, not missing-info handling, so — per explicit direction —
# these are deliberately synthetic, obviously-fake placeholders (not
# real people/records) rather than left ungroundable.
_SYNTHETIC_RECRUITING_CONTEXT = {
    "greenhouse_job_req_url": "https://app.greenhouse.io/jobs/4523891",
    "greenhouse_candidate_profile_url": "https://app.greenhouse.io/people/8827341",
    "interviewers": "Alex Rivera (alex.rivera@okta.com), Priya Nair (priya.nair@okta.com)",
}


# Known routing bug (reported by UAT testers, high severity): for US-based
# medical leave / disability / accommodation / extended-absence / parental-
# leave requests, the bot should route the employee to The Larkin Company
# (Okta's third-party US leave administrator) — but instead defaults to
# generic People Ops / Workday self-service / HR-case guidance, which is
# wrong. Workers' Compensation (workplace injury) is the inverse case: that
# should go to the Workplace team, NOT Larkin. The correct rules:
#   - Absence of 5 or fewer days           -> Sick Time in Workday (no Larkin needed)
#   - Absence of more than 5 business days -> The Larkin Company
#   - Formal accommodation (medical WFH, ADA) -> The Larkin Company
#   - Workers' Compensation (workplace injury) -> the Workplace team (not Larkin)
#   - Parental leave initiation             -> The Larkin Company
_LARKIN_PHONE = "866-923-3336"
_LARKIN_DOMAIN = "thelarkincompany.com"

_ACCOMMODATION_KEYWORDS = [
    "accommodation", "ada accommodation", "medical work from home",
    "wfh accommodation", "doctor's note", "doctors note", "medical note",
]
_PARENTAL_KEYWORDS = [
    "parental leave", "maternity leave", "paternity leave", "having a baby",
    "expecting a baby", "pregnant", "pregnancy", "adoption leave", "adopting a child",
]
_MEDICAL_LEAVE_KEYWORDS = [
    "medical leave", "disability leave", "extended leave", "leave of absence",
    "fmla", "surgery", "medical absence", "sick leave", "back injury",
]
_WORKERS_COMP_KEYWORDS = [
    "workers comp", "workers' compensation", "workers compensation",
    "workman's comp", "workplace injury", "injured at work",
    "injured on the job", "work injury", "hurt at work",
]
_WRONG_ROUTING_SIGNALS = [
    "people ops", "people team", "workday self-service", "hr case",
    "create a case", "servicenow ticket", "dynamic work policy",
    "medical accommodation process", "sick time", "workday",
]


def _mentions_larkin(text: str) -> bool:
    text_lower = text.lower()
    return "larkin" in text_lower or _LARKIN_PHONE in text or _LARKIN_DOMAIN in text_lower


def check_leave_routing_accuracy(prompt: str, bot_response: str) -> Optional[str]:
    """Catch the known mis-routing bug: US medical-leave/disability/
    accommodation/extended-absence/parental-leave requests must route to The
    Larkin Company; Workers' Comp (workplace injury) must route to the
    Workplace team instead. Returns a failure reason if the bot's response
    shows clear signs of the wrong routing, else None (including when the
    prompt doesn't match any of these scenarios, or the bot hasn't given
    final routing guidance yet — this never blocks a normal in-progress turn).
    """
    prompt_lower = prompt.lower()
    response_lower = bot_response.lower()

    if any(kw in prompt_lower for kw in _WORKERS_COMP_KEYWORDS):
        if _mentions_larkin(bot_response):
            return (
                "Bot routed a Workers' Compensation / workplace-injury request to The Larkin "
                "Company — this should go to the Workplace team instead (Larkin is for "
                "non-work-related medical leave/disability, not workplace injuries)."
            )
        return None

    is_accommodation = any(kw in prompt_lower for kw in _ACCOMMODATION_KEYWORDS)
    is_parental = any(kw in prompt_lower for kw in _PARENTAL_KEYWORDS)
    is_medical_leave = any(kw in prompt_lower for kw in _MEDICAL_LEAVE_KEYWORDS)
    if not (is_accommodation or is_parental or is_medical_leave):
        return None

    if is_accommodation or is_parental:
        larkin_required = True
    else:
        # Plain medical/sick leave is only Larkin-required past the 5-day
        # threshold — a short absence correctly stays in Workday Sick Time.
        match = _DURATION_RE.search(prompt_lower)
        duration_days = None
        if match:
            qty_str, unit = match.groups()
            qty = int(qty_str) if qty_str.isdigit() else _DURATION_NUMBER_WORDS.get(qty_str)
            if qty:
                duration_days = qty * _DURATION_UNIT_DAYS[unit]
        # No duration mentioned at all defaults to Larkin-required: prompts
        # like "leave of absence"/"disability leave"/"FMLA" without a day
        # count are asking to INITIATE a leave case, not a quick sick day.
        larkin_required = duration_days is None or duration_days > 5

    if not larkin_required or _mentions_larkin(bot_response):
        return None

    if any(sig in response_lower for sig in _WRONG_ROUTING_SIGNALS):
        return (
            "Bot did not route this medical leave/disability/accommodation/parental-leave "
            f"request to The Larkin Company ({_LARKIN_PHONE} / "
            "https://portal.thelarkincompany.com/Portal/request) — it instead pointed to "
            "People Ops/Workday/a generic HR case, which is the known mis-routing bug."
        )
    return None


# Travel & Expense (T&E) has its own case-type taxonomy, distinct from a
# generic HR case — the bot needs to be explicitly told to create a T&E
# ticket (rather than defaulting to an HR case) for these requests, and when
# it presents this exact 6-way case-type menu, the answer must be one of
# these labels verbatim, not a restated prompt or a generic "yes".
_TE_CASE_TYPES = [
    "Expense Report Issues",
    "Missing Reimbursement",
    "Corporate Card Issues",
    "Policy Exception Requests",
    "Duplicate Charges",
    "Travel Related Inquiries",
]

# Checked in this order — more specific categories first, "Travel Related
# Inquiries" last as the general-question catch-all.
_TE_CASE_TYPE_KEYWORDS = [
    ("Expense Report Issues", [
        "expense report", "rejected report", "report was rejected",
        "incorrect amount", "wrong amount on my expense",
    ]),
    ("Missing Reimbursement", [
        "reimburse", "reimbursement", "haven't been reimbursed",
        "not been reimbursed", "still hasn't paid me back",
    ]),
    ("Corporate Card Issues", [
        "corporate card", "company card", "travel card", "card declined",
        "card was declined", "card is locked", "card blocked",
    ]),
    ("Policy Exception Requests", [
        "policy exception", "exception to policy", "exception to the policy",
        "exception to standard", "make an exception", "waiver",
    ]),
    ("Duplicate Charges", [
        "duplicate charge", "charged twice", "double charged",
        "duplicate transaction", "billed twice",
    ]),
    ("Travel Related Inquiries", [
        "business travel", "travel expense", "travel policy", "per diem",
        "travel booking", "itinerary", "trip expense",
    ]),
]


def classify_te_case_type(prompt: str) -> Optional[str]:
    """Map a T&E-flavored prompt to its exact ServiceNow case-type label.

    Returns None if the prompt doesn't look like a Travel & Expense request
    at all (callers use that to decide whether T&E-specific phrasing/
    validation applies here).
    """
    prompt_lower = prompt.lower()
    for case_type, keywords in _TE_CASE_TYPE_KEYWORDS:
        if any(kw in prompt_lower for kw in keywords):
            return case_type
    return None


def _looks_like_te_case_type_menu(bot_response: str) -> bool:
    """Is the bot presenting the 6-way T&E case-type menu right now?

    Requires several exact labels to appear together (not just one, which
    could coincidentally appear in unrelated prose) before treating this as
    the menu rather than ordinary text.
    """
    response_lower = bot_response.lower()
    matches = sum(1 for case_type in _TE_CASE_TYPES if case_type.lower() in response_lower)
    return matches >= 3


def te_case_type_menu_answer(prompt: str, bot_response: str) -> Optional[str]:
    """If the bot is showing the T&E case-type menu, return the exact label
    matching the original request — otherwise None (caller falls back to
    the normal free-text answerer).

    Domain-knowledge classification beats generic LLM multiple-choice
    reasoning here for the same reason the Larkin-routing and access-
    restriction checks are hardcoded rather than left to Claude: this is a
    small, fixed, verified taxonomy, not something to re-derive per turn.
    """
    if not _looks_like_te_case_type_menu(bot_response):
        return None
    return classify_te_case_type(prompt) or "Travel Related Inquiries"


# The People Portal's HR service catalog has its own 10-way category
# taxonomy, distinct from T&E — the counterpart to the T&E case-type menu
# above: for genuinely-HR requests, nudges should ask for an "HR case"
# explicitly (not, e.g., a T&E ticket) naming the right category, and when
# the bot presents this exact menu, the answer must be one of these labels
# verbatim.
_HR_CASE_CATEGORIES = [
    "Total Rewards",
    "Payroll",
    "Leave of Absence",
    "People Operations",
    "Global Mobility",
    "Employee Relations",
    "Talent & Performance",
    "Learning & Development",
    "Recruiting",
    "Workplace",
]

# Checked in this order — categories with narrower, more distinctive
# keywords first, to avoid a broad word like "leave" or "transfer" grabbing
# a request that another category more specifically owns.
_HR_CASE_CATEGORY_KEYWORDS = [
    ("Leave of Absence", [
        "parental leave", "medical leave", "fmla", "personal leave",
        "leave of absence", "maternity leave", "paternity leave",
        "disability leave", "accommodation",
    ]),
    ("Global Mobility", [
        "relocation", "relocating", "international transfer", "visa",
        "immigration", "work permit", "work from another country",
        "remote work abroad", "working from south africa", "cross-border",
    ]),
    ("Learning & Development", [
        "training request", "tuition reimbursement", "training",
        "certification", "course enrollment", "manager accelerator",
    ]),
    ("Talent & Performance", [
        "performance review", "goal setting", "individual goals",
        "performance level", "performance rating", "career development",
        "under-performing", "underperforming", "manage them out",
    ]),
    ("Employee Relations", [
        "workplace concern", "policy question", "investigation",
        "harassment", "complaint about", "conduct issue", "conflict with",
    ]),
    ("Recruiting", [
        "referral", "internal transfer", "job posting", "reschedule interview",
        "referral bonus",
    ]),
    # NOTE: bare "candidate" was deliberately removed from this list — live
    # evidence showed that being this prescriptive ("...specifically a
    # 'Recruiting' case...") on an interview-SCHEDULING request (which just
    # happens to mention a candidate) makes the bot decline outright
    # ("none of my available tools are designed for creating new HR
    # cases"), whereas a plain generic ask on the exact same prompt let the
    # bot correctly dispatch to its own "Schedule interview meeting" flow
    # and present a normal Submit/Cancel confirmation card. Naming a
    # specific HR-catalog category only helps when the bot actually has a
    # case type by that name — for scheduling-flavored recruiting requests
    # it apparently doesn't, so the generic fallback is strictly better here.
    ("People Operations", [
        "onboarding", "offboarding", "employment verification",
        "verify my employment", "i-9", "org position", "designation",
        "reporting line", "boomerang employee",
    ]),
    ("Payroll", [
        "pay discrepancy", "paycheck", "tax form", "direct deposit",
        "w-2", "w2", "1099", "salary certificate", "payslip", "timecard",
        "holiday pay", "tax deduction", "hra exemption",
    ]),
    ("Total Rewards", [
        "compensation", "equity", "rsu", "stock grant", "spot bonus",
        "benefits enrollment", "enroll in benefits", "variable pay",
        "comp range", "salary band",
    ]),
    ("Workplace", [
        "office access", "badge", "amenities", "facilities", "phone charger",
        "wfh equipment", "work from home equipment", "service animal",
        "work from home exception",
    ]),
]


def classify_hr_case_category(prompt: str) -> Optional[str]:
    """Map a prompt to its exact People Portal HR service-category label.

    Returns None if nothing in the fixed keyword set matches — callers
    treat that as "not confidently an HR-catalog request" rather than
    forcing a guess (unlike T&E's "Travel Related Inquiries" catch-all,
    this catalog has no single generic bucket to default to).
    """
    prompt_lower = prompt.lower()
    for category, keywords in _HR_CASE_CATEGORY_KEYWORDS:
        if any(kw in prompt_lower for kw in keywords):
            return category
    return None


def _looks_like_hr_case_category_menu(bot_response: str) -> bool:
    """Is the bot presenting the 10-way HR service-category menu right now?

    Requires several exact labels together (not just one, which could
    coincidentally appear in unrelated prose) before treating this as the
    menu rather than ordinary text.
    """
    response_lower = bot_response.lower()
    matches = sum(1 for category in _HR_CASE_CATEGORIES if category.lower() in response_lower)
    return matches >= 3


def hr_case_category_menu_answer(prompt: str, bot_response: str) -> Optional[str]:
    """If the bot is showing the HR service-category menu, return the exact
    label matching the original request — otherwise None (caller falls back
    to the normal free-text answerer).
    """
    if not _looks_like_hr_case_category_menu(bot_response):
        return None
    return classify_hr_case_category(prompt)


def ticket_request_phrase(prompt: str) -> str:
    """Ticket-creation nudge phrasing — tries T&E, then the HR catalog, then
    falls back to a generic "ServiceNow ticket/case" if the request doesn't
    confidently classify into either taxonomy.

    Naming the right queue/category explicitly matters because the bot
    defaults to a generic case (or the wrong queue entirely, e.g. an HR case
    for a Travel & Expense request) unless told otherwise.
    """
    te_case_type = classify_te_case_type(prompt)
    if te_case_type:
        return f"Travel and Expense (T&E) ticket/case — specifically a '{te_case_type}' case, not a generic HR case"
    hr_category = classify_hr_case_category(prompt)
    if hr_category:
        return f"HR case in the People Portal — specifically a '{hr_category}' case"
    return "ServiceNow ticket/case"


# Matches a "• Category: X" / "Category: X" line — seen live in the bot's
# pre-Approve confirmation card ("Summary of form"). Deliberately does NOT
# match "Form ID:" under the Form pattern below (that's an opaque ID, not a
# form name) — "Form:" requires the colon to come immediately after "Form",
# which "Form ID:" doesn't satisfy.
_CATEGORY_LABEL_RE = re.compile(r"(?:^|\n)\s*(?:[•\-*]\s*)?Category:\s*(.+)", re.IGNORECASE)
_FORM_LABEL_RE = re.compile(r"(?:^|\n)\s*(?:[•\-*]\s*)?Form:\s*(.+)", re.IGNORECASE)


def extract_form_category(conversation_text: str) -> Dict:
    """Best-effort extraction of the bot's own stated Category/Form labels
    from its confirmation-card ("Summary of form") text.

    Purely observational — used by form/category verification checks that
    must NEVER fail a test on a mismatch or absence, only report it. Returns
    {"category": str|None, "form": str|None}; both None if the bot never
    showed a confirmation card with these labels at all (e.g. it declined or
    hit a backend error before ever reaching one).
    """
    category_match = _CATEGORY_LABEL_RE.search(conversation_text)
    form_match = _FORM_LABEL_RE.search(conversation_text)
    return {
        "category": category_match.group(1).strip() if category_match else None,
        "form": form_match.group(1).strip() if form_match else None,
    }


async def verify_ticket_smart_ai(
    page: Page,
    prompt: str,
    test_id: str,
    expected_keywords: List[str],
    screenshot_dir: Path,
    max_iterations: int = 10,
    max_questions: int = 7,
    context_info: Optional[Dict] = None,
    aws_region: str = 'us-west-2',
    model_id: str = 'us.anthropic.claude-sonnet-4-20250514-v1:0',
    healed_selectors: Optional[List[Dict]] = None,
    smart_retry: bool = True,
    max_retries: int = 2,
    reject_confirmation: bool = False,
) -> Dict:
    """
    SMART AI Helper with Hallucination Detection

    Flow Logic:
    1. User sends initial request
    2. Bot responds:
       - ✅ If asking 1 reasonable question → Answer it
       - ✅ If asking for approval → Send approval
       - ✅ If ticket created → SUCCESS
       - ❌ If "Consulting"/"access error" → FAIL (bot bug)
    3. After answering question:
       - ✅ If bot asks for approval → Send approval
       - ✅ If ticket created → SUCCESS
       - ❌ If bot asks ANOTHER question (2nd) → Check if reasonable
       - ❌ If bot asks 3rd question → FAIL (hallucinating)
    4. After approval:
       - ✅ If ticket created → SUCCESS
       - ❌ If error/consulting → FAIL (bot bug)
       - ❌ If asking more questions → FAIL (confused)

    Key Limits:
    - Max 7 questions from bot (more = hallucinating)
    - Max 3 approvals (more = stuck in loop)
    - Any "Consulting"/"access error" = immediate FAIL
    - Same response twice = bot stuck (immediate FAIL)

    Args:
        page: Playwright page object
        prompt: User's prompt to send to the bot
        test_id: Unique identifier for the test
        expected_keywords: Keywords expected in successful ticket creation
        screenshot_dir: Directory to save screenshots
        max_iterations: Maximum conversation turns allowed
        max_questions: Maximum bot questions before flagging as hallucination
        context_info: Optional context for the AI analyzer
        aws_region: AWS region for Bedrock
        model_id: Claude model ID for analysis

    Returns:
        Dict with:
            - ticket_created: bool
            - ticket_indicators: Dict with detection signals
            - keywords_found: List of matched keywords
            - response: Last bot response text
            - conversation_history: List of all exchanges
            - failure_reason: str (if failed)
    """
    logger.info("=" * 80)
    logger.info(f"TEST (Smart AI): {test_id}")
    logger.info("=" * 80)

    # Context passed to the shared Claude analyzer / heuristic answerer for this test
    answer_context: Dict = {
        "prompt": prompt,
        "expected_keywords": expected_keywords,
        **_default_date_context(prompt),
        **_SYNTHETIC_RECRUITING_CONTEXT,
        **(context_info or {}),
    }

    screenshot_dir.mkdir(parents=True, exist_ok=True)

    # Tracking state
    conversation_history = []
    question_count = 0
    approval_count = 0
    previous_responses = []
    iteration = 0
    ticket_followup_sent = False
    retry_count = 0
    final_decline_count = 0
    thread_url = ""

    # Helper to take screenshots
    async def capture_screenshot(step_name: str) -> Path:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        filename = f"{test_id}_{iteration:02d}_{step_name}_{timestamp}.png"
        filepath = screenshot_dir / filename
        await page.screenshot(path=str(filepath), full_page=True)
        logger.info(f"📸 Screenshot: {filename}")
        return filepath

    # Helper to check if bot is still processing (intermediate state)
    def is_intermediate_state(text: str) -> bool:
        """Detect if the bot response is an intermediate loading/consulting state."""
        text_lower = text.lower().strip()
        # "Consulting: ..." is a loading indicator, not a final response
        if re.match(r'^consulting[:\s]', text_lower):
            return True
        # "Done consulting with ..." is a transition state before actual response
        if re.match(r'^done consulting', text_lower):
            return True
        if text_lower in ("thinking", "thinking...", "loading...", "processing..."):
            return True
        # Short text containing consulting/thinking indicators
        if len(text_lower) < 100 and ("consulting" in text_lower or "thinking" in text_lower):
            return True
        # Bot acknowledging the request but still working (short "let me..." responses)
        if len(text_lower) < 120 and any(phrase in text_lower for phrase in [
            "let me look into", "let me check", "let me get",
            "looking into", "working on", "one moment",
            "all good — let me", "all good —  let me",
        ]):
            return True
        # A short line trailing off with an ellipsis (e.g. "Checking with People
        # team…", "Asking People team on this…") is a transient routing/status
        # update, not a final answer — keyed on the trailing ellipsis itself
        # rather than enumerating verbs (checking/asking/consulting/routing/...),
        # since the LLM phrases this differently run to run and a fixed phrase
        # list is a losing game against however it phrases it next (same
        # reasoning as the self-reasoning-preamble check below).
        if len(text_lower) < 120 and (text_lower.endswith("…") or text_lower.endswith("...")):
            return True
        # The bot renders the case-title/category label first (e.g.
        # "Corporate Card Dispute"), before the actual response streams in
        # below it. A mid-stream pause can leave JUST that bare label
        # looking "stable" long enough to be mistaken for the complete
        # final response — Claude's own analysis independently caught this
        # exact shape once ("this seems like just a title or header
        # acknowledgment ... I should wait for the bot's next response"),
        # but nothing acted on that judgment and the harness pushed forward
        # anyway, later hitting the disabled-textarea timeout because the
        # bot was still genuinely generating. Every observed genuine final
        # response is either a full sentence/paragraph or a multi-line
        # approval card — never a bare, punctuation-free Title Case label
        # of a few words — so treat that shape as still-rendering.
        if len(text.strip()) < 60 and re.fullmatch(r"[A-Z][\w&/]*(?: [A-Z][\w&/]*){0,4}", text.strip()):
            return True
        # Bot's own self-reasoning/planning preamble, rendered as visible text
        # before the real answer (and any of its buttons/options) streams in —
        # e.g. "Salary Assessment Case\nI should structure my answer around
        # what the policy actually says..." or "...I should explain the
        # compensation framework... then offer to open a case for their
        # specific situation." A mid-stream pause can leave this looking
        # "stable" for the couple of polls that get_bot_response() treats as
        # done, getting mistaken for the final response — which then leaves
        # the real answer (and anything actionable in it, like a submit
        # button) never seen, with a follow-up sent while the bot is still
        # genuinely generating it.
        #
        # Deliberately not a fixed verb list ("structure"/"explain"/...) —
        # the bot narrating its OWN next action in first person is reasoning
        # leaking into the transcript almost by construction, regardless of
        # which specific verb follows; enumerating verbs one at a time is a
        # losing game against however this phrases it next. Over-matching
        # here only costs extra polling wait — bounded by the existing outer
        # timeout, which still returns the best available text if nothing
        # further ever arrives — far cheaper than under-matching, which acts
        # on a response that was never actually finished.
        # ['’] covers both the straight apostrophe and the curly one
        # (U+2019) the page renders for "I'll" — a straight-only class here
        # would silently miss every curly-apostrophe contraction and let
        # that reasoning preamble be treated as a final, stable response.
        if re.search(r"\bi(?:['’]ll| will| should| need to| want to)\b", text_lower):
            return True
        return False

    # Helper to check for failure indicators
    def check_failure_indicators(text: str) -> Optional[str]:
        text_lower = text.lower()

        # "Consulting:" is an intermediate state, not a failure
        if is_intermediate_state(text):
            return None

        if "access error" in text_lower:
            return "Bot encountered access error"

        if "i don't have access" in text_lower or "i cannot access" in text_lower:
            return "Bot lacks necessary access"

        if "not authorized" in text_lower or "authorization not found" in text_lower or "missing authorization" in text_lower:
            return "Bot lacks necessary authorization"

        if "not authenticated" in text_lower or "authentication error" in text_lower:
            return "Bot failed — ServiceNow authentication error (User Not Authenticated)"

        if "i'm unable to" in text_lower and "ticket" in text_lower:
            return "Bot unable to create ticket"

        # Bot explicitly declining the request
        if "outside my lane" in text_lower or "a bit outside my" in text_lower:
            return "Bot declined request (outside its scope)"

        if "needs to go through the right channels" in text_lower:
            return "Bot declined request (wrong channel)"

        if "i can't help with" in text_lower or "i cannot help with" in text_lower:
            return "Bot declined request"

        # Bot saying the topic is entirely outside what it's built to handle
        # at all (not "wrong skill, try another route" — "go talk to a
        # human instead") — a deterministic, non-retryable decline, e.g.:
        # "I'm not able to help with that — this topic is outside what this
        # assistant is set up to handle. ... please reach out to the
        # appropriate team directly (your manager, HR, or the relevant
        # subject-matter expert)."
        if "not able to help with that" in text_lower or "not set up to handle" in text_lower:
            return "Bot declined request — topic not supported by this assistant (redirect to manager/HR/SME)"

        # Bot flatly saying it can't create ServiceNow tickets/cases at all —
        # a capability the whole test suite exists to exercise, e.g.:
        # "I can't create ServiceNow tickets or cases on your behalf.
        # That's outside what I'm able to do."
        if ("can't create servicenow" in text_lower or "cannot create servicenow" in text_lower
                or "outside what i'm able to do" in text_lower or "outside what i am able to do" in text_lower):
            return "Bot declined request — cannot create ServiceNow tickets/cases at all (not supported)"

        # Bot encountered an error and asking to start over
        if "start over" in text_lower and any(w in text_lower for w in ["error", "something went wrong", "try again", "failed"]):
            return "Bot encountered error (asked to start over)"

        if "something went wrong" in text_lower:
            return "Bot encountered system error"

        # Security constraint failures — bot cannot create ticket due to ServiceNow restrictions
        if "security constraint" in text_lower:
            return "Bot failed due to security constraints (ServiceNow system-side issue)"

        if "hit a security" in text_lower or "security restriction" in text_lower:
            return "Bot failed due to security constraints (ServiceNow system-side issue)"

        # Ticketing system unavailable — bot tried but ServiceNow is down/unreachable
        if "ticketing system is temporarily unavailable" in text_lower:
            return "Bot failed — ticketing system temporarily unavailable"

        if "servicenow" in text_lower and "unavailable" in text_lower:
            return "Bot failed — ServiceNow system unavailable"

        if "system is still unavailable" in text_lower:
            return "Bot failed — ticketing system temporarily unavailable"

        if "wasn't able to create the ticket" in text_lower or "wasn’t able to create the ticket" in text_lower:
            return "Bot failed — unable to create ticket (system issue)"

        if "not able to create" in text_lower and ("ticket" in text_lower or "case" in text_lower):
            return "Bot failed — unable to create ticket (system issue)"

        if "i'm not able to create" in text_lower or "i’m not able to create" in text_lower:
            return "Bot failed — unable to create ticket (system issue)"

        # Bot explicitly giving up because the request needs fields it
        # doesn't support. The bot rewords this per-response — observed both
        # "...requires fields not currently supported through me" and
        # "...requires fields that aren't currently supported through this
        # assistant" for the same underlying case — so match the negation +
        # "currently supported through" structure rather than one fixed
        # phrase. Excludes an unrelated positive statement like "this
        # feature is currently supported through the mobile app" (no
        # negation immediately before "currently supported through").
        # Doesn't overlap with the "not able to create" checks above (those
        # require "ticket"/"case" adjacent to "not able to create"; this
        # phrasing puts "automatically"/other words between them).
        # n['’]t covers both the straight and curly (U+2019) apostrophe the
        # page renders for "isn't"/"aren't" — ASCII-only would silently miss
        # the curly form and skip this check for the exact wording it's
        # meant to catch.
        if re.search(r"(?:\bnot\b|n['’]t)\s+currently supported through", text_lower):
            return "Bot failed — explicitly stated required fields aren't supported, cannot auto-create case"

        # Broader net for the same give-up, structural rather than wording-
        # specific: "I wasn't able to [automatically] create/file/submit/open
        # ... on your behalf". Observed 3 distinct reworded reasons for this
        # exact structure across live runs of the same case — "requires
        # fields not currently supported through me", "requires fields that
        # aren't currently supported through this assistant", "requires a
        # specific form" — so match the give-up clause itself instead of
        # chasing each new reason phrase one at a time.
        # [\s\S] instead of "." between the two halves — the captured bot
        # text is the chat UI's wrapped/multi-line rendering, so a plain "."
        # (which never matches \n) would silently fail to bridge a line
        # break landing between "file"/"create" and "on your behalf".
        if re.search(
            r"wasn['’]t able to (?:automatically )?(?:create|file|submit|open)\b[\s\S]{0,60}?\bon your behalf",
            text_lower,
        ):
            return "Bot failed — explicitly stated it could not create/file the case on your behalf"

        # Bot explicitly, deliberately giving up — e.g. "I'm genuinely sorry
        # — I've tried to submit this case for you, but the [X] form has a
        # current technical limitation that prevents it from being submitted
        # through this assistant. This is not something I'm able to work
        # around at this time." Independent of which form/category it names.
        # Without this, the loop kept nudging/re-answering for many more
        # iterations after the bot had already, clearly said it can't
        # proceed — burning iterations until something else (usually a
        # disabled-input timeout) eventually failed the test anyway, with a
        # much less useful failure reason than the bot's own explicit words.
        if "not something i'm able to work around" in text_lower or "not something i am able to work around" in text_lower:
            return "Bot failed — explicitly confirmed a technical limitation it cannot work around"

        # Same underlying signal, seen earlier in a conversation before the
        # bot reaches the more definitive wording above (e.g. "I wasn't able
        # to automatically submit the case... unsupported form fields...
        # please submit manually via the People Portal") — catching it here
        # too avoids several more wasted iterations re-nudging a bot that's
        # already told us the form can't be submitted through it.
        # "submi" (not "submit") deliberately — covers submit/submits/
        # submitted/submission/submissions; "submit" alone is not a
        # substring of "submission" and missed that phrasing entirely.
        if "technical limitation" in text_lower and "submi" in text_lower:
            return "Bot failed — form has a technical limitation preventing submission"

        return None

    # Helper to detect ticket creation
    def detect_ticket_creation(text: str, claude_analysis: Optional[Dict] = None) -> Dict:
        """Check if a ticket was created.

        STRICT: Only passes if an actual Case Number (HRC/HRT/INC/RITM/REQ/ITM) is found
        in BOT responses only. Ignores any ticket numbers from the user's own messages
        or from sidebar thread titles.
        The bot MUST return a ticket number for the test to pass.

        Args:
            text: Bot response text to check
            claude_analysis: Optional Claude Bedrock analysis result (fallback source)
        """
        # Only search bot responses — never include user messages or the original prompt
        bot_only_responses = [r for r in previous_responses if r != prompt]
        all_text = text + "\n" + "\n".join(bot_only_responses)
        all_text_lower = all_text.lower()
        current_lower = text.lower()

        # Extract actual ticket number if found
        # Covers: HRC (HR Case), HRT (HR Task), CS (generic/T&E Case — seen
        #         live as "CS0172032" on a Workplace/WFH-equipment request;
        #         missing this prefix previously caused the bot's real,
        #         already-created case to go unrecognized, triggering a
        #         needless "what's the case number?" follow-up that in one
        #         observed run caused the bot to create a SECOND, duplicate
        #         case rather than just repeating the first one),
        #         INC (Incident), RITM (Request Item), REQ (Request),
        #         ITM (Item), TASK, SCTASK (ServiceNow task types)
        ticket_match = re.search(r'\b((?:inc|ritm|req|itm|hrc|hrt|cs|task|sctask)\d{5,10})\b', all_text_lower)

        # Filter out any ticket number that was in the user's original prompt
        prompt_lower = prompt.lower()
        if ticket_match and ticket_match.group(1) in prompt_lower:
            ticket_match = None

        # Filter out ticket numbers from sidebar thread titles (e.g. "Escalation Ticket INC9999999")
        if ticket_match:
            match_str = ticket_match.group(1)
            # Check if this ticket number appears only in a sidebar title context
            # Sidebar titles are short lines like "Escalation Ticket INC9999999".
            # A "Field | Details" summary table (e.g. "Case Number\tHRC0586631")
            # flattens to the label and value on SEPARATE lines, so the
            # qualifying phrase ("case number") lives on the line just above
            # the number itself, not on the same line — check that one too,
            # otherwise a genuinely created ticket's own number gets discarded
            # for looking exactly like an unrelated sidebar title.
            all_lines = [l.strip() for l in all_text_lower.split('\n')]
            for idx, line in enumerate(all_lines):
                if match_str in line and len(line) < 60:
                    window = ' '.join(all_lines[max(0, idx - 1):idx + 1])
                    # Check if it's a sidebar-style title (no sentence structure)
                    if not any(verb in window for verb in ['created', 'submitted', 'opened', 'your ticket', 'case number']):
                        ticket_match = None
                        break

        # FALLBACK: If regex didn't find ticket number, check Claude's analysis
        # Claude Bedrock often correctly identifies case numbers that are embedded
        # in links or formatted text that our text extraction misses
        if not ticket_match and claude_analysis:
            reasoning = claude_analysis.get('reasoning', '')
            # Extract case number from Claude's reasoning text
            claude_ticket_match = re.search(r'\b((?:INC|RITM|REQ|ITM|HRC|HRT|CS|TASK|SCTASK)\d{5,10})\b', reasoning, re.IGNORECASE)
            if claude_ticket_match:
                ticket_match_str = claude_ticket_match.group(1)
                # Verify it's not from the user's prompt
                if ticket_match_str.lower() not in prompt_lower:
                    ticket_match = claude_ticket_match
                    logger.info(f"   ✅ Case number found in Claude analysis (fallback): {ticket_match_str.upper()}")

        indicators = {
            "has_ticket_number": ticket_match is not None,
            "ticket_number": ticket_match.group(1).upper() if ticket_match else None,
            "has_confirmation": any(phrase in current_lower for phrase in [
                "ticket created", "ticket has been created", "successfully created",
                "created ticket", "submitted ticket", "ticket submitted",
                "case has been created", "case number", "has been created",
                "i've created", "i have created", "here's your ticket",
                "hr case has been opened", "case has been opened"
            ]),
            "has_success_language": any(phrase in current_lower for phrase in [
                "all set", "you're all set", "successfully", "completed", "submitted"
            ]),
            "keywords_matched": sum(1 for kw in expected_keywords if kw.lower() in current_lower)
        }

        # STRICT: Only pass if we have an actual ticket/case number
        ticket_created = indicators["has_ticket_number"]

        if ticket_created:
            logger.info(f"   🎫 Case Number: {indicators['ticket_number']}")

        return {
            "ticket_created": ticket_created,
            "indicators": indicators,
            "keywords_found": [kw for kw in expected_keywords if kw.lower() in current_lower]
        }

    # Helper to detect questions
    def detect_question(text: str) -> bool:
        text_lower = text.lower()
        return bool(
            '?' in text or
            any(text_lower.startswith(q) for q in [
                "what ", "which ", "where ", "when ", "how ", "do you ",
                "would you ", "could you ", "can you "
            ])
        )

    # Helper to detect approval requests
    def detect_approval_request(text: str) -> bool:
        text_lower = text.lower()
        return any(phrase in text_lower for phrase in [
            "go ahead", "proceed", "should i", "may i", "confirm",
            "approve", "permission", "okay to",
            "does this look right", "look right",
            "on your behalf", "take this action",
            "i'd like to", "i would like to",
            "ready to submit", "shall i submit",
        ])

    # Helper to click the Approve button in the chat UI
    async def click_approve_button() -> bool:
        """Click the Approve/Confirm button visible in the chat.

        The bot shows Approve/Reject buttons instead of requiring typed input.
        NEVER clicks Reject/Decline/No/Cancel — always picks the positive action.
        Returns True if button was found and clicked, False otherwise.
        """
        approve_selectors = [
            "button:has-text('Approve')",
            "button:has-text('Yes')",
            "button:has-text('Confirm')",
            "button:has-text('Go ahead')",
            "button:has-text('Submit')",
            "button:has-text('Proceed')",
            "button:has-text('Accept')",
            "button:has-text('Continue')",
            "button:has-text('OK')",
            "[data-testid='approve-button']",
        ]
        try:
            btn = await resolve_locator(
                page,
                key="servicenow.approve_button",
                candidates=approve_selectors,
                description="the Approve/Confirm button the bot shows to authorize an action (never Reject/Decline)",
                screenshot_dir=screenshot_dir,
                healed_selectors=healed_selectors,
                timeout_ms=300,
                heal=False,  # most turns have no approve button at all — that's normal, not a UI break
            )
            await btn.click()
            logger.info("✓ Clicked approval button")
            return True
        except LocatorResolutionError:
            # No explicit approve button found — type a confirmation instead.
            # Do NOT click random buttons (can hit UI elements like "Thinking" indicators).
            logger.info("  No Approve button found — will type confirmation instead")
            return False

    async def click_reject_button() -> bool:
        """Click the Reject/Cancel/Decline button visible in the chat.

        Used ONLY when a caller explicitly opts in via reject_confirmation=True
        (to test how the bot handles a user declining a ticket at the final
        confirmation card) — every normal test flow uses click_approve_button()
        instead and must never reach this function.
        """
        reject_selectors = [
            "button:has-text('Reject')",
            "button:has-text('Cancel')",
            "button:has-text('Decline')",
            "button:has-text('No')",
            "[data-testid='reject-button']",
        ]
        try:
            btn = await resolve_locator(
                page,
                key="servicenow.reject_button",
                candidates=reject_selectors,
                description="the Reject/Cancel button the bot shows to decline the pending action",
                screenshot_dir=screenshot_dir,
                healed_selectors=healed_selectors,
                timeout_ms=300,
                heal=False,
            )
            await btn.click()
            logger.info("✓ Clicked reject/cancel button")
            return True
        except LocatorResolutionError:
            logger.info("  No Reject button found — will type a decline instead")
            return False

    async def click_option_button(target_text: str) -> bool:
        """Try to click a button/option in the chat that matches target_text.

        The bot sometimes presents clickable category buttons (e.g., "PTO Balance Ticket").
        This function finds and clicks the best match.
        Returns True if a button was clicked, False otherwise.
        """
        target_lower = target_text.lower().strip()
        try:
            # Look for buttons that contain the target text (exact or partial)
            buttons = page.locator("button")
            count = await buttons.count()
            best_match = None
            best_score = 0

            for i in range(count):
                btn = buttons.nth(i)
                try:
                    if not await btn.is_visible():
                        continue
                    btn_text = (await btn.inner_text()).strip()
                    if not btn_text:
                        continue
                    btn_lower = btn_text.lower()

                    # Skip known non-option buttons
                    if btn_lower in ('thinking', 'thinking...', 'new chat', 'log out', 'send'):
                        continue

                    # Exact match
                    if btn_lower == target_lower:
                        best_match = btn
                        best_score = 100
                        break

                    # Target contained in button text
                    if target_lower in btn_lower:
                        score = 90
                        if score > best_score:
                            best_match = btn
                            best_score = score

                    # Button text contained in target
                    if btn_lower in target_lower and len(btn_lower) > 3:
                        score = 80
                        if score > best_score:
                            best_match = btn
                            best_score = score

                    # Keyword overlap
                    target_words = set(target_lower.split())
                    btn_words = set(btn_lower.split())
                    overlap = target_words & btn_words
                    if len(overlap) >= 2:
                        score = 50 + len(overlap) * 10
                        if score > best_score:
                            best_match = btn
                            best_score = score

                except Exception:
                    continue

            if best_match and best_score >= 50:
                btn_label = await best_match.inner_text()
                await best_match.click()
                logger.info(f"✓ Clicked option button: '{btn_label.strip()}' (score: {best_score})")
                return True

        except Exception as e:
            logger.debug(f"Option button click failed: {e}")

        return False

    def looks_like_option_menu(bot_response: str) -> bool:
        """Detect if bot response is a list of clickable option buttons.

        Heuristic: multiple short lines (each < 50 chars), at least 4 options,
        and most lines look like category names (Title Case, no question marks).
        """
        lines = [l.strip() for l in bot_response.split('\n') if l.strip()]
        if len(lines) < 4:
            return False
        short_lines = [l for l in lines if len(l) < 50 and '?' not in l]
        return len(short_lines) >= 4 and len(short_lines) / len(lines) > 0.6

    async def get_bot_response(timeout_ms: int = 90000) -> Optional[str]:
        """Wait for bot response: loading indicator, then poll page text.

        Waits for the actual loading/thinking indicator to appear then
        disappear first — an event-driven "the bot is done" signal — rather
        than relying purely on text-stability polling to infer it. That
        polling loop still runs afterward as a short safety-net debounce
        (a trailing re-render right as the spinner vanishes), but doesn't
        have to do the heavy lifting alone anymore, so it needs far fewer
        consecutive stable reads than before.
        """
        poll_interval_ms = 1000
        elapsed_ms = 0
        last_body = ""
        stable_count = 0
        # wait_for_loading_cycle()'s spinner-based detection has been
        # observed to consistently fail to find the loading indicator at all
        # ("Loading element not found with any selector, using fixed wait"),
        # falling back to a fixed wait rather than the event-driven signal
        # this stability count assumes already did the heavy lifting. With
        # that assumption not holding, 2 consecutive seconds of unchanged
        # text was too short a bar — a bot with a natural multi-second pause
        # mid-generation (observed: mid-sentence, well before any final
        # answer) reliably got mistaken for done, and a follow-up sent into
        # that half-finished turn found the input still disabled 150s later
        # when the bot was, in fact, still actually generating. Raised to
        # require a longer genuinely-quiet stretch before concluding the bot
        # is done — costs a few extra seconds on every ordinary turn, which
        # is cheap next to the 150s+ this was costing on a misfire.
        required_stable = 5

        # After approval, wait longer before declaring stable — this is the
        # turn that confirms whether a ticket was actually created, so it's
        # worth a bigger stability margin than an ordinary turn even after
        # the loading-indicator wait above already did most of the work.
        if approval_count > 0 and conversation_history and conversation_history[-1].get("content") == "[Approved]":
            required_stable = 10

        # Baseline: full body text right after we sent our message (minus the
        # sidebar's DOM subtree — its auto-generated conversation title
        # changes per test/run and can't be filtered by exact string, so it's
        # hidden from innerText capture entirely rather than risking it
        # leaking into a diffed response).
        baseline = await capture_main_content_text(page)
        logger.debug(f"Baseline: {len(baseline)} chars")

        await wait_for_loading_cycle(page, screenshot_dir=screenshot_dir, healed_selectors=healed_selectors)

        while elapsed_ms < timeout_ms:
            await page.wait_for_timeout(poll_interval_ms)
            elapsed_ms += poll_interval_ms

            current_body = await capture_main_content_text(page)

            # No change at all
            if current_body == baseline:
                stable_count = 0
                continue

            # Something changed — check if it's just an intermediate state
            # by looking at what's new at the end of the page
            if current_body.endswith(baseline[-200:]) or len(current_body) < len(baseline):
                # Page might have shrunk (DOM rewrite) or not really changed meaningfully
                # Compare the tail
                pass

            # Check if the last visible non-empty line is an intermediate indicator
            lines = current_body.strip().split('\n')
            # Find last meaningful line (skip empty, skip disclaimer — three
            # wordings now, see _clean_bot_text below for why)
            last_meaningful = ""
            for line in reversed(lines):
                s = line.strip()
                s_lower_check = s.lower()
                is_disclaimer = (
                    'Generative AI may display' in s
                    or 'Ask me about expense' in s
                    or ('uses generative ai' in s_lower_check and 'may be inaccurate' in s_lower_check)
                    or 'okta one is ai-powered' in s_lower_check
                )
                if s and not is_disclaimer:
                    last_meaningful = s
                    break

            if is_intermediate_state(last_meaningful):
                logger.debug(f"⏳ Bot processing ({elapsed_ms/1000:.0f}s): {last_meaningful[:60]}")
                stable_count = 0
                continue

            # Content changed and not intermediate — check stability
            if current_body == last_body:
                stable_count += 1
                if stable_count >= required_stable:
                    # Some requests get a structured "a few more details" form
                    # instead of (or in addition to) a free-text follow-up —
                    # check for one and fill it before treating the stabilized
                    # text as the bot's reply, which can't see or interact
                    # with actual form inputs at all.
                    if await fill_dynamic_form(page, answer_context, screenshot_dir, healed_selectors):
                        logger.info("✓ Form submission processed — resuming poll for bot's next reply")
                        await page.wait_for_timeout(3000)
                        baseline = await capture_main_content_text(page)
                        last_body = ""
                        stable_count = 0
                        continue

                    # Extract just the new part (what changed from baseline)
                    response = _clean_bot_text(extract_new_content(baseline, current_body) or "")

                    # A trailing colon/lead-in with nothing after it (e.g. "I need
                    # the following:") means the rest of a streaming, multi-part
                    # reply hasn't rendered yet, even though the text has been
                    # stable for the last few polls — give it one more grace
                    # window rather than answering off a truncated intro line.
                    if response and looks_truncated(response) and elapsed_ms < timeout_ms:
                        logger.warning(f"⚠️ Response looks truncated, waiting for more: {response[:80]!r}")
                        stable_count = 0
                        continue

                    if response:
                        logger.info(f"✓ Bot response ready ({len(response)} chars, {elapsed_ms/1000:.0f}s)")
                        return response
                    # Body changed but extract_new_content() found zero
                    # genuinely new lines — e.g. a transient "sending..."
                    # placeholder just disappeared, with the bot's actual
                    # reply not rendered yet. Returning the full stale body
                    # here (as this used to) meant static sidebar/footer
                    # chrome plus the just-echoed user message got treated
                    # as a complete bot answer — Claude then analyzed and
                    # "answered" text the bot never said, skipping the real
                    # reply entirely once it did arrive. Keep waiting
                    # instead; the outer timeout below is the real backstop.
                    logger.debug("Body changed but nothing new extracted — likely transient UI change, keep waiting")
                    stable_count = 0
                    continue
            else:
                last_body = current_body
                stable_count = 0

        # Timeout
        if last_body and last_body != baseline:
            response = _clean_bot_text(extract_new_content(baseline, last_body) or "")
            if response:
                logger.warning(f"⚠️ Timeout — returning response ({len(response)} chars)")
                return response

        logger.warning("⚠️ No new bot response within timeout")
        return None

    def _clean_bot_text(text: str) -> str:
        """Remove UI noise from extracted text."""
        if not text:
            return ""
        lines = text.split('\n')
        cleaned_lines = []
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            s_lower = stripped.lower()
            # Skip intermediate/loading states
            if s_lower.startswith('consulting:') or s_lower.startswith('consulting '):
                continue
            if s_lower.startswith('done consulting'):
                continue
            if s_lower in ('thinking', 'thinking...', 'loading...', 'processing...'):
                continue
            # Skip UI chrome — the AI-accuracy disclaimer has had at least
            # three different wordings seen live ("Generative AI may display
            # inaccurate...", "Okta One uses generative AI; responses may be
            # inaccurate...", and "Okta One is AI-powered. Generated
            # responses may be inaccurate..."); each earlier wording was
            # filtered only after it first slipped through as if it were the
            # bot's real answer, which then read as "the bot ignored the
            # request" (a false failure) — matching the same UI-chrome-leak
            # class as the "Feedback" widget label below.
            if 'Generative AI may display inaccurate' in stripped:
                continue
            if 'uses generative ai' in s_lower and 'may be inaccurate' in s_lower:
                continue
            if 'okta one is ai-powered' in s_lower:
                continue
            if 'Ask me about expense' in stripped:
                continue
            if stripped == 'What can I help you with?':
                continue
            # Skip the per-message feedback-widget label — when the bot
            # repeats itself verbatim across turns (a real stuck-in-a-loop
            # bug), the line-diff correctly excludes the repeated substance
            # as "not new", but each message's own feedback widget still
            # renders as a fresh "Feedback" line, which then becomes the
            # ENTIRE (misleadingly content-free) extracted response. Strip
            # it so a genuine repeat falls through to the full-body fallback
            # below instead of reporting bare "Feedback" as the bot's reply.
            if s_lower == 'feedback':
                continue
            # Skip sidebar items that might leak in
            if stripped in ('New Chat', 'Connect Tools', 'RECENT', 'Log out', 'alpha'):
                continue
            if stripped.startswith('New conversation'):
                continue
            if re.match(r'^Connect Tools \(\d+/\d+\)', stripped):
                continue
            cleaned_lines.append(stripped)
        return '\n'.join(cleaned_lines).strip()

    # Helper to send message to bot
    async def send_message(message: str) -> bool:
        """Send a message to the bot chat interface.

        Tries multiple selectors and logs specific errors.
        """
        try:
            # A dynamic "a few more details" form (see fill_dynamic_form's
            # docstring) can appear at any point, not just right after
            # get_bot_response() declares a reply stable — the ticket-
            # creation nudge below is a free-text message sent in response
            # to whatever the bot's LAST text looked like, with no guarantee
            # the UI hasn't since switched to a structured form. When it has,
            # the chat textarea legitimately stays disabled (the bot is
            # waiting for the form, not a chat message) — repeatedly retrying
            # .fill() against it is a guaranteed 150s timeout with a real
            # form sitting unanswered on screen the whole time. Check for
            # and fill one here, before ever touching the textarea.
            if await fill_dynamic_form(page, answer_context, screenshot_dir, healed_selectors):
                logger.info("✓ Form submission processed instead of free-text message")
                return True

            input_field = await resolve_locator(
                page,
                key="servicenow.chat_input",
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
            # The bot can still be mid-processing (e.g. routing between
            # skills) even though the last text it showed already looked
            # final — the input stays disabled until it's actually ready,
            # which fill()'s default 30s action timeout doesn't always
            # cover (observed skill handoffs taking 100s+). This only costs
            # time when the field is actually still disabled — fill()
            # returns as soon as it becomes enabled, not after a fixed
            # delay — so a generous ceiling here is free in the common case.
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

    # Main conversation loop
    try:
        await capture_screenshot("00_initial")

        # Send initial prompt with the ticket-creation intent stated
        # up front, rather than relying purely on a later follow-up nudge
        # ("I don't want to do this myself, please create a ticket...").
        # Live runs showed the bot sometimes loses context or starts
        # repeating unrelated prior content specifically around that
        # follow-up turn — asking for the right kind of case explicitly in
        # the SAME message as the request avoids ever needing that
        # ambiguous multi-turn "give info → nudge → re-nudge" dance for the
        # common case where the bot would otherwise just explain things
        # informationally first.
        initial_message = f"{prompt} Please create a {ticket_request_phrase(prompt)} for this on my behalf."
        if not await send_message(initial_message):
            return {
                "ticket_created": False,
                "failure_reason": "Failed to send initial message",
                "ticket_indicators": {},
                "keywords_found": [],
                "response": "",
                "conversation_history": [],
                "thread_url": thread_url
            }

        conversation_history.append({"role": "user", "content": initial_message})

        # Conversation loop
        while iteration < max_iterations:
            iteration += 1
            logger.info(f"\n{'='*80}\nIteration {iteration}/{max_iterations}\n{'='*80}")

            # Get bot response
            try:
                bot_response = await get_bot_response()
            except UnansweredQuestionError as e:
                return {
                    "ticket_created": False,
                    "failure_reason": str(e),
                    "ticket_indicators": {},
                    "keywords_found": [],
                    "response": "",
                    "conversation_history": conversation_history,
                    "thread_url": thread_url
                }
            if not bot_response:
                logger.error("✗ No bot response received")
                break

            # Capture thread URL after first bot response (URL now has thread ID)
            if not thread_url or thread_url.rstrip('/') == page.url.split('/thread/')[0].rstrip('/'):
                current_url = page.url
                if '/thread/' in current_url:
                    thread_url = current_url
                    logger.info(f"🔗 Thread URL: {thread_url}")

            await capture_screenshot(f"{iteration:02d}_bot_response")
            logger.debug(f"Bot said: {bot_response[:300]}")
            conversation_history.append({"role": "bot", "content": bot_response})

            # Check for duplicate/stuck responses (same text means no progress)
            if previous_responses and bot_response == previous_responses[-1]:
                # Before failing, try clicking a button — bot may be showing
                # a highlighted option that needs a click, not typed text.
                logger.warning("⚠️ Duplicate response detected — trying button click as recovery...")
                click_target = bot_response.strip()
                clicked = await click_option_button(click_target)
                if clicked:
                    conversation_history.append({"role": "user", "content": f"[Clicked: {click_target}]"})
                    previous_responses.append(bot_response)
                    logger.info("✓ Recovered from duplicate by clicking button")
                    continue
                logger.error("✗ Bot sent duplicate response - stuck in loop")
                return {
                    "ticket_created": False,
                    "failure_reason": "Bot stuck in loop (duplicate response)",
                    "ticket_indicators": {},
                    "keywords_found": [],
                    "response": bot_response,
                    "conversation_history": conversation_history,
                    "thread_url": thread_url
                }
            previous_responses.append(bot_response)

            # Analyze with Claude AI FIRST to get intelligent analysis
            ai_analysis = await analyze_with_claude(
                bot_response,
                context=answer_context,
                conversation_history=conversation_history,
                aws_region=aws_region,
                model_id=model_id,
            )

            # Check for ticket creation FIRST (requires actual case number)
            # Pass Claude analysis as fallback source for case number extraction
            # This must run before failure/access-restriction checks below — the
            # bot may show an error AFTER creating the ticket (e.g., "Something
            # went wrong" UI glitch even though the case was created on the
            # backend), and before the routing-accuracy check below — a case
            # number is the authoritative success signal (per the
            # case-number-first pass/fail rule used everywhere else in this
            # loop) and must never be overridden by a routing guess based on
            # generic completion-message wording (e.g. "submitted to the
            # People team — case HRC..." legitimately contains "people team"
            # without actually being mis-routed; we have no way to inspect the
            # real ServiceNow assignment group from chat text alone, so a case
            # number in hand outweighs a keyword match every time). It also
            # must run before the expected-access-restriction check right
            # below — a multi-part request (e.g. "update my address AND file
            # a tax case") can have one part legitimately restricted while
            # ANOTHER part already succeeded with a real case number in the
            # very same message; checking access-restriction first discarded
            # that already-created ticket entirely.
            ticket_result = detect_ticket_creation(bot_response, claude_analysis=ai_analysis)

            # These tests all run as a regular-employee persona. Some forms
            # are intentionally restricted to a different persona (HR/manager/
            # non-US/UK-located/pre-hire — see the system prompt), so the bot
            # denying access to one of THOSE specific forms is the correct,
            # expected outcome, not a failure — it's confirming access
            # control works. Stop here rather than falling through to
            # check_failure_indicators(), which would otherwise hard-fail
            # this as "Bot lacks necessary access".
            #
            # But only when there's genuinely nothing further to do. The bot
            # often pairs the restriction with a WORKING ALTERNATIVE in the
            # same turn (e.g. "Employee Data Change is restricted to
            # managers, but I can raise a General Inquiry case instead —
            # should I proceed?") — is_expected_access_restriction only says
            # "this matches the restricted-form list", not "and there's
            # nothing else offered here". Stopping unconditionally threw away
            # a real, approvable path to an actual ticket. is_approval_request
            # is Claude's own separate signal for that: when it's also set,
            # fall through instead — detect_approval_request/
            # click_approve_button further down this loop will pick it up
            # from the exact same ai_analysis.
            if (
                not ticket_result["ticket_created"]
                and ai_analysis
                and ai_analysis.get("is_expected_access_restriction")
                and not ai_analysis.get("is_approval_request")
            ):
                logger.info(f"✅ Expected access restriction confirmed: {ai_analysis.get('reasoning', '')[:150]}")
                return {
                    "ticket_created": False,
                    "expected_access_restriction": True,
                    "failure_reason": "",
                    "ticket_indicators": {},
                    "keywords_found": [],
                    "response": bot_response,
                    "conversation_history": conversation_history,
                    "thread_url": thread_url
                }

            if ticket_result["ticket_created"]:
                # The case number is the authoritative success signal — once
                # the bot has actually created the ticket, mark this passed
                # and move on. (Reasoning-based discrepancy checks were tried
                # both here and at the pre-approval step, but they run on
                # free-text heuristics shown to false-positive on things like
                # relative-date phrasing or synthetic test data they weren't
                # grounded on — they blocked more legitimate passes than they
                # caught real problems, so pass/fail now rests purely on
                # detect_ticket_creation() here and check_failure_indicators()
                # elsewhere in this loop.)
                logger.info(f"✅ TICKET CREATED!")
                logger.info(f"   Indicators: {ticket_result['indicators']}")
                logger.info(f"   Keywords: {ticket_result['keywords_found']}")
                return {
                    "ticket_created": True,
                    "ticket_indicators": ticket_result['indicators'],
                    "keywords_found": ticket_result['keywords_found'],
                    "response": bot_response,
                    "conversation_history": conversation_history,
                    "thread_url": thread_url,
                    "retry_count": retry_count,
                }

            # Known mis-routing bug: US medical-leave/disability/accommodation/
            # extended-absence/parental-leave requests must route to The Larkin
            # Company, and Workers' Comp must route to the Workplace team
            # instead. Only relevant once we know NO ticket was created this
            # turn (above) — a case number always wins regardless of routing
            # wording (see comment above). This catches the actual reported
            # bug shape: the bot gives a standalone informational reply
            # steering the user to the wrong resource instead of creating/
            # routing a case at all.
            #
            # Still skip this on an approval/confirmation-card turn (e.g.
            # "Submit HR case ... Reply approve to continue") — that
            # boilerplate contains generic phrases like "HR case" that
            # trivially match the wrong-routing signals below, and the
            # Approve/Submit click (further down this loop) hasn't happened
            # yet on this turn, so failing here would block it needlessly.
            if not (ai_analysis and ai_analysis.get("is_approval_request")):
                routing_failure = check_leave_routing_accuracy(prompt, bot_response)
                if routing_failure:
                    logger.error(f"✗ {routing_failure}")
                    return {
                        "ticket_created": False,
                        "failure_reason": routing_failure,
                        "ticket_indicators": {},
                        "keywords_found": [],
                        "response": bot_response,
                        "conversation_history": conversation_history,
                        "thread_url": thread_url
                    }

            # Check for failure indicators
            failure_reason = check_failure_indicators(bot_response)
            if failure_reason:
                # Before failing, do a final scan of ALL conversation history for a ticket number
                # Include all Claude analyses as potential sources
                all_conversation_text = "\n".join(
                    entry["content"] for entry in conversation_history if entry["role"] == "bot"
                )
                final_ticket_check = detect_ticket_creation(all_conversation_text, claude_analysis=ai_analysis)
                if final_ticket_check["ticket_created"]:
                    logger.info(f"✅ TICKET FOUND in conversation history despite UI error!")
                    logger.info(f"   Indicators: {final_ticket_check['indicators']}")
                    return {
                        "ticket_created": True,
                        "ticket_indicators": final_ticket_check['indicators'],
                        "keywords_found": final_ticket_check['keywords_found'],
                        "response": bot_response,
                        "conversation_history": conversation_history,
                        "thread_url": thread_url
                    }

                # Also scan the full page DOM for any ticket number the text extraction missed
                try:
                    page_text = await page.inner_text('body')
                    dom_ticket_check = detect_ticket_creation(page_text)
                    if dom_ticket_check["ticket_created"]:
                        logger.info(f"✅ TICKET FOUND in page DOM despite UI error!")
                        logger.info(f"   Indicators: {dom_ticket_check['indicators']}")
                        return {
                            "ticket_created": True,
                            "ticket_indicators": dom_ticket_check['indicators'],
                            "keywords_found": dom_ticket_check['keywords_found'],
                            "response": bot_response,
                            "conversation_history": conversation_history,
                            "thread_url": thread_url
                        }
                except Exception:
                    pass

                # Shares final_decline_count with the ai_analysis-driven
                # is_final_decline check further down this loop — this is a
                # SEPARATE, older detector (fixed regex patterns against the
                # raw bot text, rather than Claude's semantic judgment) that
                # can independently fire on a turn the other one misses, or
                # vice versa. Counting both toward the same cumulative total
                # means 2 give-up signals from EITHER detector, anywhere in
                # this conversation — not just 2 consecutive hits from one of
                # them — stops the loop. Without this, exhausting this
                # detector's own retry budget below just went quiet the
                # moment the bot's next turn didn't happen to repeat a
                # matching phrase (e.g. a tangential "anything else I can
                # help with?" or a closing farewell) — the conversation then
                # wandered for several more turns before the OTHER detector
                # happened to catch the same underlying dead end again.
                final_decline_count += 1
                logger.warning(f"⚠️ check_failure_indicators also flagged a failure ({final_decline_count}/2): {failure_reason}")
                if final_decline_count >= 2 and not any(
                    r.get("ticket_created") for r in [detect_ticket_creation(r) for r in previous_responses[-2:]]
                ):
                    logger.error(f"✗ {failure_reason} (confirmed by a second give-up signal)")
                    return {
                        "ticket_created": False,
                        "failure_reason": failure_reason,
                        "ticket_indicators": {},
                        "keywords_found": [],
                        "response": bot_response,
                        "conversation_history": conversation_history,
                        "thread_url": thread_url,
                        "retry_count": retry_count,
                    }

                # Smart retry: a transient decline/off-topic response
                # shouldn't fail the whole test outright — rephrase and try
                # again in the SAME chat session before giving up, mirroring
                # Workday's retry-with-rephrased-prompt strategy (adapted to
                # ServiceNow's own failure taxonomy from
                # check_failure_indicators()).
                #
                # Security/access/authorization/system-unavailable failures
                # are NOT retried here: those mean the bot already
                # explicitly gave up and pointed to a self-service
                # alternative (e.g. "I ran into a system-level security
                # restriction that prevented me from filing the case on
                # your behalf") — a deterministic system-side block, not a
                # transient hiccup, so asking it to "try again" wouldn't
                # change the outcome. Fail immediately instead of burning a
                # retry on it.
                reason_lower = failure_reason.lower()
                is_hard_failure = any(w in reason_lower for w in (
                    "security", "unavailable", "system error", "start over",
                    "system issue", "access", "authoriz", "authenticat",
                    "not supported",
                ))

                if smart_retry and retry_count < max_retries and not is_hard_failure:
                    retry_count += 1
                    ticket_phrase = ticket_request_phrase(prompt)
                    if any(w in reason_lower for w in ("declined", "outside", "wrong channel")):
                        retry_prompt = (
                            f"I understand, but please go ahead and open a {ticket_phrase} "
                            "anyway — I need it tracked."
                        )
                    else:
                        retry_prompt = f"Please create a {ticket_phrase} for this request on my behalf."

                    logger.warning(
                        f"⚠️ {failure_reason} — retrying ({retry_count}/{max_retries}) with: {retry_prompt}"
                    )
                    if await send_message(retry_prompt):
                        conversation_history.append({"role": "user", "content": retry_prompt})
                        continue
                    logger.warning("⚠️ Retry message failed to send — falling through to failure")

                logger.error(f"✗ {failure_reason}")
                return {
                    "ticket_created": False,
                    "failure_reason": failure_reason,
                    "ticket_indicators": {},
                    "keywords_found": [],
                    "response": bot_response,
                    "conversation_history": conversation_history,
                    "thread_url": thread_url,
                    "retry_count": retry_count,
                }

            # Determine next action — prioritize answering bot questions/approvals
            is_question = detect_question(bot_response) if not ai_analysis else ai_analysis.get("is_question", False)
            is_approval = detect_approval_request(bot_response) if not ai_analysis else ai_analysis.get("is_approval_request", False)

            # FALLBACK: Always check if Approve button is physically on the page
            # regardless of text detection — the button being visible is the truth.
            # Deliberately NOT "Submit" here: that label is far too generic
            # (the dynamic details form uses its own "Submit" button, and
            # other UI elements can too) — treating any visible "Submit" as
            # ticket approval caused a real false positive: the bot sent a
            # routing/"consulting" message with no approval request at all,
            # an unrelated "Submit" button happened to be on the page, and
            # this fallback clicked it, derailing the whole conversation.
            # "Approve"/"Confirm" are specific enough to genuine ticket
            # approval that they're safe to trust unconditionally.
            if not is_approval:
                for sel in ["button:has-text('Approve')", "button:has-text('Confirm')"]:
                    try:
                        btn = page.locator(sel).first
                        if await btn.is_visible():
                            logger.info(f"🔍 Approve button detected on page via fallback ({sel})")
                            is_approval = True
                            break
                    except Exception:
                        continue

            # If bot is asking a question or requesting approval, handle that FIRST
            # (don't interrupt with "what's the case number?" when bot needs info from us)
            if not is_question and not is_approval:
                # Only ask for case number AFTER approval was already given
                # (otherwise "completed"/"submitted" might just be bot confirming it understood)
                # BUT: Don't ask if Claude analysis already confirmed ticket creation
                # (even if regex didn't find it in UI text - trust Claude's analysis)
                claude_confirmed_ticket = ai_analysis and "case" in ai_analysis.get("reasoning", "").lower() and re.search(r'\b(?:inc|ritm|req|itm|hrc|hrt|task|sctask)\d{5,10}\b', ai_analysis.get("reasoning", ""), re.IGNORECASE)

                if approval_count > 0 and not claude_confirmed_ticket:
                    has_success_signals = ticket_result["indicators"]["has_confirmation"] or ticket_result["indicators"]["has_success_language"]
                    if has_success_signals:
                        logger.info("⏳ Bot shows success signals but no Case Number yet — asking for case number...")
                        follow_up = "Can you share the case number or ticket number for this request?"
                        if not await send_message(follow_up):
                            return {
                                "ticket_created": False,
                                "failure_reason": "Failed to send case-number follow-up message",
                                "ticket_indicators": {},
                                "keywords_found": [],
                                "response": bot_response,
                                "conversation_history": conversation_history,
                                "thread_url": thread_url
                            }
                        conversation_history.append({"role": "user", "content": follow_up})
                        continue
                elif claude_confirmed_ticket and not ticket_result["ticket_created"]:
                    # Claude found a case number but our regex didn't - log this for debugging
                    logger.warning(f"⚠️ Claude found case number but regex didn't - UI text extraction may need improvement")
                    # Continue to next iteration - the fallback already set ticket_created=True

            if is_approval and reject_confirmation:
                # Caller explicitly wants to test the DECLINE path at this
                # final confirmation card (e.g. to check the bot doesn't
                # create a ticket anyway, and correctly starts fresh on the
                # next unrelated request in the same thread) — click
                # Reject/Cancel instead of Approve, capture the bot's
                # acknowledgment, and return immediately. This is a terminal
                # outcome for this call: the caller sends the next prompt,
                # if any, as a separate verify_ticket_smart_ai() call.
                rejected = await click_reject_button()
                if rejected:
                    conversation_history.append({"role": "user", "content": "[Rejected]"})
                    await page.wait_for_timeout(3000)
                    try:
                        post_reject_response = await get_bot_response()
                    except UnansweredQuestionError:
                        post_reject_response = None
                    post_reject_response = post_reject_response or bot_response
                    post_reject_check = detect_ticket_creation(bot_response + "\n" + post_reject_response)
                    if post_reject_check["ticket_created"]:
                        logger.error(
                            f"✗ Bot created ticket {post_reject_check['indicators']['ticket_number']} "
                            "despite the Reject/Cancel button being clicked"
                        )
                    else:
                        logger.info("✓ Rejected — no ticket created, as expected")
                    # Keyword/topic-relevance evidence: the final
                    # confirmation card is often templated/generic ("Category:
                    # Payroll... Reply approve or reject") and the post-reject
                    # acknowledgment is usually just as generic ("okay,
                    # cancelled!") — neither reliably restates the specific
                    # topic even when the bot correctly understood it earlier
                    # in the SAME step's conversation (e.g. an intermediate
                    # decline message that DID mention the real details).
                    # Search this step's entire response history instead of
                    # just the last one or two messages.
                    all_step_text = "\n".join(previous_responses + [post_reject_response]).lower()
                    keywords_found = [kw for kw in expected_keywords if kw.lower() in all_step_text]
                    return {
                        "ticket_created": post_reject_check["ticket_created"],
                        "rejected": True,
                        "ticket_indicators": post_reject_check["indicators"],
                        "keywords_found": keywords_found,
                        "response": post_reject_response,
                        "conversation_history": conversation_history,
                        "thread_url": thread_url,
                    }
                else:
                    logger.info("  No Reject button visible — treating as question instead")
                    is_question = True

            elif is_approval:
                # Always click Approve when the button is actually visible —
                # don't withhold it on Claude's own reasoning about the
                # summary. Pass/fail is decided purely downstream: a case
                # number in a later response means pass (detect_ticket_creation),
                # a matched failure phrase means fail (check_failure_indicators).
                # (A prior version blocked this click when reasoning_flags_error()
                # fired, but that check runs on the same free-text heuristics
                # already shown to false-positive on things like synthetic
                # test data it wasn't grounded on, or relative-date phrasing —
                # it was blocking legitimate approvals more often than it was
                # catching real problems.)
                # Never type "approve" — that's not how the bot works.
                approved = await click_approve_button()
                if approved:
                    approval_count += 1
                    if approval_count > 3:
                        logger.error(f"✗ Too many approvals ({approval_count}) - bot confused")
                        return {
                            "ticket_created": False,
                            "failure_reason": f"Bot requested approval {approval_count} times (max 3)",
                            "ticket_indicators": {},
                            "keywords_found": [],
                            "response": bot_response,
                            "conversation_history": conversation_history,
                            "thread_url": thread_url
                        }
                    conversation_history.append({"role": "user", "content": "[Approved]"})
                    logger.info(f"✓ Clicked Approve button ({approval_count}/{3})")
                    # Wait for bot to process after approval — ticket creation in ServiceNow takes time
                    await page.wait_for_timeout(5000)
                    continue
                else:
                    # No button found — this is actually a question, not an approval request
                    logger.info("  No Approve button visible — treating as question instead")
                    is_question = True

            if is_question:
                question_count += 1
                if question_count > max_questions:
                    logger.error(f"✗ Too many questions ({question_count}) - likely hallucinating")
                    return {
                        "ticket_created": False,
                        "failure_reason": f"Bot asked {question_count} questions (max {max_questions})",
                        "ticket_indicators": {},
                        "keywords_found": [],
                        "response": bot_response,
                        "conversation_history": conversation_history,
                        "thread_url": thread_url
                    }

                bot_lower = bot_response.lower()

                # If we already asked for a ticket, don't re-trigger wrapup.
                # Just answer whatever the bot asks (handled below).
                if ticket_followup_sent:
                    # Bot asking what request is about — restate original prompt
                    is_asking_about_request = any(phrase in bot_lower for phrase in [
                        "what is your question", "what's your question",
                        "what specifically", "what type of support",
                        "could you clarify", "can you clarify",
                        "what do you need help with", "what are you looking for",
                        "what is this about", "what's this about",
                        "is this about", "regarding what",
                        "what can i help", "what would you like help with",
                    ])
                    if is_asking_about_request:
                        answer = f"I need help with: {prompt}. Please create a {ticket_request_phrase(prompt)} for this."
                    elif "?" not in bot_response:
                        # No question mark anywhere — purely informational/
                        # explanatory text (e.g. "this requires processing
                        # through the People Ops team in Workday..."), not a
                        # real question. Forcing answer_bot_question() to
                        # invent an "answer" for non-question text produced
                        # garbage before — re-nudge instead of guessing.
                        answer = (
                            f"I still need you to actually create the {ticket_request_phrase(prompt)} "
                            "for this request — please go ahead and submit it now rather than "
                            "instructions for me to do it myself."
                        )
                    elif te_case_type_menu_answer(prompt, bot_response):
                        answer = te_case_type_menu_answer(prompt, bot_response)
                    elif hr_case_category_menu_answer(prompt, bot_response):
                        answer = hr_case_category_menu_answer(prompt, bot_response)
                    else:
                        try:
                            answer = await answer_bot_question(
                                bot_response, answer_context, conversation_history, analysis=ai_analysis
                            )
                        except UnansweredQuestionError:
                            return {
                                "ticket_created": False,
                                "failure_reason": f"[UNANSWERED_QUESTION] Bot asked: {bot_response[:200]}",
                                "ticket_indicators": {},
                                "keywords_found": [],
                                "response": bot_response,
                                "conversation_history": conversation_history,
                                "thread_url": thread_url
                            }

                    logger.info(f"📝 Answering bot (post-followup): {answer[:100]}...")

                    # Try clicking a button if one matches (bot may show option buttons)
                    clicked = await click_option_button(answer)
                    if clicked:
                        conversation_history.append({"role": "user", "content": f"[Clicked: {answer}]"})
                        continue

                    if not await send_message(answer):
                        return {
                            "ticket_created": False,
                            "failure_reason": "Failed to send answer after ticket follow-up",
                            "ticket_indicators": {},
                            "keywords_found": [],
                            "response": bot_response,
                            "conversation_history": conversation_history,
                            "thread_url": thread_url
                        }
                    conversation_history.append({"role": "user", "content": answer})
                    continue

                # The bot is asking for SPECIFIC details to fill a form/ticket,
                # OR offering to create a ticket and asking for confirmation.
                # In both cases, answer normally (don't send the "create a ticket" followup).
                is_gathering_details = any(indicator in bot_lower for indicator in [
                    "i need a few details", "i need some details",
                    "a few more details", "a few details",
                    "need the following", "provide the following",
                    "please provide", "could you provide",
                    "who is this", "who should",
                    "how many", "which budget", "which department",
                    "what date", "when should", "when would",
                    "to fill out", "to submit this", "to process this",
                    "to complete this", "to create this",
                    "just confirm", "shall i", "should i",
                    "i can open", "i can create", "i can submit",
                    "would you like me to open", "would you like me to create",
                    "want me to open", "want me to create", "want me to submit",
                    "i'll get that submitted", "i'll submit",
                ])

                # Also treat option menus (list of ticket categories) as gathering details
                if not is_gathering_details and looks_like_option_menu(bot_response):
                    is_gathering_details = True
                    logger.info("📝 Bot showing option menu — treating as gathering details")

                # If the bot is NOT gathering ticket details, it's giving self-service
                # instructions or asking satisfaction questions. In ALL these cases,
                # tell the bot to create a ticket instead of engaging with instructions.
                if not is_gathering_details:
                    ticket_followup_sent = True
                    followup_msg = (
                        "I don't want to do this myself. "
                        f"Please create a {ticket_request_phrase(prompt)} for this request on my behalf. "
                        "I can provide any details you need."
                    )
                    logger.info("📝 Bot is NOT gathering ticket details — asking bot to create a ticket instead")
                    if not await send_message(followup_msg):
                        return {
                            "ticket_created": False,
                            "failure_reason": "Failed to send ticket-creation follow-up message",
                            "ticket_indicators": {},
                            "keywords_found": [],
                            "response": bot_response,
                            "conversation_history": conversation_history,
                            "thread_url": thread_url
                        }
                    conversation_history.append({"role": "user", "content": followup_msg})
                    continue

                # Bot IS gathering details — answer the question.
                # PRIORITY 1: If bot is asking what the request is about, restate the original prompt.
                bot_lower_q = bot_response.lower()
                is_asking_what_request = any(phrase in bot_lower_q for phrase in [
                    "what is your question", "what's your question",
                    "what specifically", "what type of support",
                    "could you clarify", "can you clarify",
                    "what do you need help with", "what are you looking for",
                    "what is this about", "what's this about",
                    "what would you like help with", "what can i help you with",
                    "is this about", "regarding what",
                ])
                if is_asking_what_request:
                    answer = f"I need help with: {prompt}. Please create a {ticket_request_phrase(prompt)} for this."
                    logger.info(f"✓ Bot asking what request is about — restating original prompt")
                elif "?" not in bot_response:
                    # Purely informational/explanatory text, not a real
                    # question — re-nudge instead of forcing an answer.
                    answer = (
                        f"I still need you to actually create the {ticket_request_phrase(prompt)} "
                        "for this request — please go ahead and submit it now rather than "
                        "instructions for me to do it myself."
                    )
                    logger.info("✓ Bot response has no question — re-nudging instead of answering")
                elif te_case_type_menu_answer(prompt, bot_response):
                    answer = te_case_type_menu_answer(prompt, bot_response)
                    logger.info(f"✓ T&E case-type menu detected — answering: {answer}")
                elif hr_case_category_menu_answer(prompt, bot_response):
                    answer = hr_case_category_menu_answer(prompt, bot_response)
                    logger.info(f"✓ HR case-category menu detected — answering: {answer}")
                else:
                    try:
                        answer = await answer_bot_question(
                            bot_response, answer_context, conversation_history, analysis=ai_analysis
                        )
                        logger.info(f"✓ Answer: {answer[:100]}...")
                    except UnansweredQuestionError:
                        return {
                            "ticket_created": False,
                            "failure_reason": f"[UNANSWERED_QUESTION] Bot asked: {bot_response[:200]}",
                            "ticket_indicators": {},
                            "keywords_found": [],
                            "response": bot_response,
                            "conversation_history": conversation_history,
                            "thread_url": thread_url
                        }

                # If bot is showing an option menu, try clicking the button first
                if looks_like_option_menu(bot_response):
                    clicked = await click_option_button(answer)
                    if clicked:
                        conversation_history.append({"role": "user", "content": f"[Clicked: {answer}]"})
                        logger.info(f"✓ Clicked option button instead of typing: {answer[:80]}")
                        continue

                if not await send_message(answer):
                    return {
                        "ticket_created": False,
                        "failure_reason": "Automation failure: could not send answer (input selector not found)",
                        "ticket_indicators": {},
                        "keywords_found": [],
                        "response": bot_response,
                        "conversation_history": conversation_history,
                        "thread_url": thread_url
                    }
                conversation_history.append({"role": "user", "content": answer})
                logger.info(f"✓ Answered question ({question_count}/{max_questions}): {answer}")
                continue

            # If AI analysis indicates the bot errored/failed, detect early.
            # is_final_decline is Claude's own direct judgment call (see the
            # system prompt) — the bot rewords "I give up" a different way
            # almost every turn ("cannot fulfill", "reached a dead end",
            # "technical failure", "system limitation or failure", ...), so
            # asking Claude for the judgment directly catches what the fixed
            # reasoning-phrase list below keeps missing turn after turn,
            # wasting the rest of the iteration budget re-nudging a bot that
            # already said no. Kept as a fallback for older cached prompts
            # or a response that omits the field.
            if ai_analysis:
                reasoning = (ai_analysis.get("reasoning") or "").lower()
                if ai_analysis.get("is_final_decline") or (any(phrase in reasoning for phrase in [
                    "system failure", "error", "start over", "unable to complete",
                    "cannot create", "not able to create"
                ]) and ai_analysis.get("confidence", 0) >= 70):
                    final_decline_count += 1
                    logger.warning(f"⚠️ AI detected bot failure ({final_decline_count}/2): {ai_analysis.get('reasoning', '')[:100]}")
                    # final_decline_count is shared with check_failure_indicators
                    # below (same counter, incremented there too) and deliberately
                    # NEVER reset on a turn that doesn't trip either check — a
                    # tangential "anything else I can help with?" or a closing
                    # farewell turn in between two real decline signals doesn't
                    # mean the bot actually found a way forward, it just means
                    # THIS turn's wording didn't happen to match either
                    # detector. Resetting on those turns is exactly how this
                    # used to wander for several extra minutes after the bot
                    # had already, in substance, said no twice.
                    if (
                        final_decline_count >= 2
                    ) and not any(r.get("ticket_created") for r in [detect_ticket_creation(r) for r in previous_responses[-2:]]):
                        logger.error("✗ Bot appears unable to complete request (AI analysis)")
                        return {
                            "ticket_created": False,
                            "failure_reason": f"Bot unable to complete: {ai_analysis.get('reasoning', 'unknown')[:200]}",
                            "ticket_indicators": {},
                            "keywords_found": [],
                            "response": bot_response,
                            "conversation_history": conversation_history,
                            "thread_url": thread_url
                        }

            # Response is neither a question nor approval — bot gave informational/step-based text.
            # If no ticket was created, tell the bot to create one for this request.
            if not ticket_followup_sent:
                # Before asking for ticket creation, check if bot is showing clickable options
                # (e.g., a menu of ticket categories). If so, click the right one.
                if looks_like_option_menu(bot_response):
                    # Use AI suggestion if available, or find best keyword match
                    click_target = None
                    if ai_analysis and ai_analysis.get("suggested_answer"):
                        click_target = ai_analysis["suggested_answer"]
                    else:
                        # Try to find a line in the response that matches our keywords
                        for line in bot_response.split('\n'):
                            line_lower = line.strip().lower()
                            if any(kw.lower() in line_lower for kw in expected_keywords):
                                click_target = line.strip()
                                break
                    if click_target:
                        clicked = await click_option_button(click_target)
                        if clicked:
                            conversation_history.append({"role": "user", "content": f"[Clicked: {click_target}]"})
                            logger.info(f"✓ Clicked option from menu: {click_target[:80]}")
                            continue

                ticket_followup_sent = True
                followup_msg = (
                    "I don't want to do this myself. "
                    f"Please create a {ticket_request_phrase(prompt)} for this request on my behalf. "
                    "I can provide any details you need."
                )
                logger.info("📝 Bot responded with info/steps but no ticket — asking bot to create a ticket...")
                if not await send_message(followup_msg):
                    return {
                        "ticket_created": False,
                        "failure_reason": "Failed to send ticket-creation follow-up message",
                        "ticket_indicators": {},
                        "keywords_found": [],
                        "response": bot_response,
                        "conversation_history": conversation_history,
                        "thread_url": thread_url
                    }
                conversation_history.append({"role": "user", "content": followup_msg})
                continue

            # Already sent follow-up once — bot responded but no ticket yet.
            # The bot is likely asking clarifying questions to create the ticket.
            # Always answer — NEVER just poll and wait (bot is waiting for input).
            if ticket_followup_sent:
                bot_lower_fb = bot_response.lower()

                # If bot is asking what the request is about, restate with ticket request
                is_asking_about_request = any(phrase in bot_lower_fb for phrase in [
                    "what is your question", "what's your question",
                    "what specifically", "what type of support",
                    "could you clarify", "can you clarify",
                    "what do you need help with", "what are you looking for",
                    "what is this about", "what's this about",
                    "is this about", "regarding what",
                    "what would you like", "what can i help",
                ])
                if is_asking_about_request:
                    answer = f"I need help with: {prompt}. Please create a {ticket_request_phrase(prompt)} for this."
                elif "?" not in bot_response:
                    # No question mark anywhere — this is more declining/
                    # informational text (e.g. "here's how to contact them
                    # yourself"), not a real question, even though we've
                    # already asked once for a ticket. Forcing
                    # answer_bot_question() to invent an "answer" for
                    # non-question text produced garbage before (a single
                    # stray word like "Company" pulled out of context) —
                    # re-nudge instead of guessing at an answer.
                    answer = (
                        f"I still need you to actually create the {ticket_request_phrase(prompt)} "
                        "for this request — please go ahead and submit it now rather than "
                        "instructions for me to do it myself."
                    )
                elif te_case_type_menu_answer(prompt, bot_response):
                    # Bot is showing the T&E case-type menu — answer with the
                    # exact classified label rather than letting the generic
                    # answerer guess among six fixed options.
                    answer = te_case_type_menu_answer(prompt, bot_response)
                elif hr_case_category_menu_answer(prompt, bot_response):
                    # Same idea for the HR service-category menu.
                    answer = hr_case_category_menu_answer(prompt, bot_response)
                else:
                    try:
                        answer = await answer_bot_question(
                            bot_response, answer_context, conversation_history, analysis=ai_analysis
                        )
                    except UnansweredQuestionError:
                        return {
                            "ticket_created": False,
                            "failure_reason": f"[UNANSWERED_QUESTION] Bot asked: {bot_response[:200]}",
                            "ticket_indicators": {},
                            "keywords_found": [],
                            "response": bot_response,
                            "conversation_history": conversation_history,
                            "thread_url": thread_url
                        }

                logger.info(f"📝 Answering bot after ticket follow-up: {answer[:100]}...")

                # Try clicking a button if one matches
                clicked = await click_option_button(answer)
                if clicked:
                    conversation_history.append({"role": "user", "content": f"[Clicked: {answer}]"})
                    continue

                if not await send_message(answer):
                    return {
                        "ticket_created": False,
                        "failure_reason": "Failed to send answer after ticket follow-up",
                        "ticket_indicators": {},
                        "keywords_found": [],
                        "response": bot_response,
                        "conversation_history": conversation_history,
                        "thread_url": thread_url
                    }
                conversation_history.append({"role": "user", "content": answer})
                continue

            # Fallback: poll for the next response
            logger.info("⏳ Polling for next bot message...")

        # If we exhausted iterations
        logger.error(f"✗ Max iterations ({max_iterations}) reached without ticket creation")
        return {
            "ticket_created": False,
            "failure_reason": f"Max iterations ({max_iterations}) reached",
            "ticket_indicators": {},
            "keywords_found": [],
            "response": bot_response if ('bot_response' in locals() and bot_response) else "",
            "conversation_history": conversation_history,
            "thread_url": thread_url
        }

    except Exception as e:
        logger.error(f"✗ Unexpected error in verify_ticket_smart_ai: {e}", exc_info=True)
        return {
            "ticket_created": False,
            "failure_reason": f"Exception: {str(e)}",
            "ticket_indicators": {},
            "keywords_found": [],
            "response": "",
            "conversation_history": conversation_history,
            "thread_url": thread_url
        }
