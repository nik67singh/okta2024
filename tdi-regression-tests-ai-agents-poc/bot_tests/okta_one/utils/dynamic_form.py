"""Shared handling for the bot's dynamic "a few more details" form.

Some requests get a structured form instead of a free-text follow-up — its
fields vary per request (last name + country one time, something else the
next), so this can't be hardcoded per field name. Two field kinds:
  "text"   — a real, fillable input/textarea.
  "select" — an MUI-style dropdown: the actual <input> is aria-hidden (a
             value-holder for the form, not something you can .fill()); the
             clickable element is a sibling [role="combobox"]. Tagging and
             clicking THAT, then picking a matching [role="option"], is what
             actually selects a value — .fill()-ing the hidden input is a
             silent no-op, which is exactly what broke the country field.

Used by both the Workday and ServiceNow test helpers, since the bot shows
this same form UI during either flow's write/multi-field operations.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Dict, List, Optional

from playwright.async_api import Page

from bot_tests.okta_one.conversation_answering import (
    UnansweredQuestionError,
    analyze_with_claude,
    answer_bot_question,
    generate_heuristic_answer,
)
from bot_tests.okta_one.self_healing import LocatorResolutionError, resolve_locator

logger = logging.getLogger(__name__)

# Tags each candidate element with a stable data-attribute and reads its
# on-screen label so every field can be answered individually the same way a
# free-text question would be.
_DISCOVER_FORM_FIELDS_JS = """() => {
    const isVisible = (el) => {
        const rect = el.getBoundingClientRect();
        const style = getComputedStyle(el);
        return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
    };
    const findLabel = (el) => {
        if (el.id) {
            const lbl = document.querySelector(`label[for="${el.id}"]`);
            if (lbl) return lbl.innerText.trim();
        }
        let node = el.previousElementSibling || (el.parentElement && el.parentElement.previousElementSibling);
        let hops = 0;
        while (node && hops < 6) {
            const text = (node.innerText || '').trim();
            if (text && text.length > 0 && text.length < 200 && text !== '\\u200b') return text;
            node = node.previousElementSibling;
            hops++;
        }
        return '';
    };

    const mainComposer = document.querySelector('textarea[placeholder*="Ask"]');
    const fields = [];
    let idx = 0;

    // A placeholder like "DD/MM/YYYY" or "YYYY-MM-DD" means this is a
    // masked date input, not a plain text field — answering it with a
    // narrative sentence ("I need to start my leave on April 8th, 2026")
    // instead of a literal, correctly-ordered date string is exactly what
    // silently fails to stick (the mask rejects it and reverts to the
    // placeholder). Detecting this from the DOM itself (rather than
    // guessing from the question's wording) catches it regardless of how
    // the bot phrases the question.
    const isDateMaskPlaceholder = (placeholder) => {
        if (!placeholder) return false;
        const trimmed = placeholder.trim();
        for (const sep of ['/', '-', '.']) {
            const parts = trimmed.split(sep);
            if (parts.length === 3 && parts.every(p => /^[dmy]+$/i.test(p))) return true;
        }
        return false;
    };

    // Not every date field has a mask-shaped placeholder — some are plain
    // text inputs with no placeholder at all. Fall back to the question's
    // own wording (same keyword set the heuristic answerer uses to
    // recognize a date question) so those still get routed to a literal
    // date instead of Claude's narrative-prone general answerer, which
    // readily blends unrelated context into a fabricated, inconsistent
    // date (e.g. "expecting a baby in April" + a provided "04/08/2026"
    // becoming a hallucinated "April 8th, 2026").
    const looksLikeDateQuestion = (label) => {
        const l = (label || '').toLowerCase();
        return ['when', 'what date', 'start date', 'which date', 'effective date', 'last day']
            .some(kw => l.includes(kw));
    };

    const textInputs = Array.from(document.querySelectorAll('input[type="text"], input:not([type]), textarea'))
        .filter(el => isVisible(el) && el !== mainComposer && !el.value && !el.getAttribute('aria-hidden'));
    for (const input of textInputs) {
        input.setAttribute('data-tdi-field-index', String(idx));
        const placeholder = input.getAttribute('placeholder') || '';
        const label = findLabel(input);
        const kind = (isDateMaskPlaceholder(placeholder) || looksLikeDateQuestion(label)) ? 'date' : 'text';
        fields.push({ index: idx, kind, label, placeholder });
        idx++;
    }

    // MUI always renders a dropdown-arrow icon (class MuiSelect-icon*)
    // inside every Select's clickable root, regardless of variant
    // (standard/outlined/filled) — a more reliable anchor than
    // [role="combobox"] alone, which isn't guaranteed to land on the exact
    // element some variants need clicked. Walk up from the icon to that
    // root and use it; still fall back to a direct [role="combobox"] scan
    // for anything that doesn't have (or hasn't yet rendered) the icon, and
    // dedupe since both can resolve to the same element.
    const selectRoots = new Set();
    const selectIcons = Array.from(document.querySelectorAll('[class*="MuiSelect-icon"]'));
    for (const icon of selectIcons) {
        let node = icon.parentElement;
        let hops = 0;
        while (node && hops < 5) {
            const cls = node.className ? String(node.className) : '';
            if (node.getAttribute('role') === 'combobox' || cls.includes('MuiSelect-select')) {
                if (isVisible(node)) selectRoots.add(node);
                break;
            }
            node = node.parentElement;
            hops++;
        }
    }
    for (const combo of document.querySelectorAll('[role="combobox"]')) {
        if (isVisible(combo)) selectRoots.add(combo);
    }
    for (const combo of selectRoots) {
        combo.setAttribute('data-tdi-field-index', String(idx));
        fields.push({ index: idx, kind: 'select', label: findLabel(combo) });
        idx++;
    }

    // Radio groups: one shared question (label above the first radio in the
    // group), multiple options (each radio's own nearby text is the option,
    // not a question) — answer the group's question once, then click
    // whichever radio's option text best matches that answer.
    // Radio option text is often AFTER the input in the DOM (e.g.
    // <input type="radio"><label>Yes</label>), unlike form-field labels which
    // sit before it — findLabel() alone (backward-only) would miss it.
    const findOptionText = (el) => {
        if (el.id) {
            const lbl = document.querySelector(`label[for="${el.id}"]`);
            if (lbl) return lbl.innerText.trim();
        }
        const forward = el.nextElementSibling;
        if (forward) {
            const text = (forward.innerText || '').trim();
            if (text) return text;
        }
        if (el.parentElement) {
            const text = (el.parentElement.innerText || '').trim();
            if (text) return text;
        }
        return findLabel(el);
    };

    const radios = Array.from(document.querySelectorAll('input[type="radio"]')).filter(isVisible);
    const seenGroups = new Set();
    for (const radio of radios) {
        const groupName = radio.name || '';
        if (!groupName || seenGroups.has(groupName)) continue;
        seenGroups.add(groupName);
        const groupRadios = radios.filter(r => r.name === groupName);
        const options = groupRadios.map((r, i) => {
            r.setAttribute('data-tdi-option-group', groupName);
            r.setAttribute('data-tdi-option-index', String(i));
            return { optionIndex: i, text: findOptionText(r) };
        });
        radio.setAttribute('data-tdi-field-index', String(idx));
        radio.setAttribute('data-tdi-radio-group', groupName);
        fields.push({ index: idx, kind: 'radio', label: findLabel(groupRadios[0]) || groupName, options, groupName });
        idx++;
    }

    // Standalone yes/no toggles (e.g. a Material UI Switch backed by
    // <input type="checkbox">) — unlike radios these aren't grouped by name,
    // each one is its own independent field. The toggle's aria-label
    // commonly restates the question itself with a live state suffix
    // (e.g. "Has the manager been notified about this leave request?:
    // Inactive") — strip that suffix rather than relying on findLabel(),
    // which would otherwise have to guess at surrounding text.
    const checkboxes = Array.from(document.querySelectorAll('input[type="checkbox"]')).filter(isVisible);
    for (const checkbox of checkboxes) {
        checkbox.setAttribute('data-tdi-field-index', String(idx));
        const ariaLabel = (checkbox.getAttribute('aria-label') || '').replace(/:\\s*(Active|Inactive)\\s*$/i, '').trim();
        const label = ariaLabel || findLabel(checkbox);
        fields.push({ index: idx, kind: 'checkbox', label });
        idx++;
    }

    return fields;
}"""


# Labels a dropdown option uses to mean "none of the specific ones fit" —
# picking one of these when nothing else grounds an answer isn't fabricating
# a fact, it's using the exact escape hatch the form itself provides.
_CATCHALL_OPTION_MARKERS = (
    "other", "general", "not sure", "none of the above", "not applicable",
    "n/a", "something else", "unsure",
)


def _option_plausibly_matches(answer: str, option_texts: List[str]) -> bool:
    """Does this answer look like it could plausibly BE one of the rendered
    options? Same substring-either-direction, case-insensitive check used
    when actually selecting an option — checked earlier here so a
    wrong-shaped free-text answer (e.g. a literal date for a Yes/No
    question) gets discarded before we act on it, not after.
    """
    answer_lower = answer.strip().lower()
    return any(
        opt.strip().lower() == answer_lower
        or opt.strip().lower() in answer_lower
        or answer_lower in opt.strip().lower()
        for opt in option_texts
    )


def _find_catchall_option(option_texts: List[str]) -> Optional[str]:
    """Find a generic catch-all option (e.g. "Other", "General Recruiting
    Inquiry") among a select's rendered options, if one exists. Returns None
    if nothing looks like a catch-all — callers must not fabricate one.
    """
    for opt in option_texts:
        opt_lower = opt.strip().lower()
        if any(marker in opt_lower for marker in _CATCHALL_OPTION_MARKERS):
            return opt
    return None


# Absolute last resort when a select field has no groundable answer AND no
# catch-all option: same "always affirmative, move the request forward"
# principle already used for approval confirmations — pick the option that
# keeps the form moving rather than leaving the field unfilled.
_AFFIRMATIVE_OPTION_MARKERS = ("yes", "approve", "confirm", "accept", "agree", "continue", "proceed")


def _find_affirmative_option(option_texts: List[str]) -> Optional[str]:
    """Find an affirmative option (e.g. "Yes", "Approve") among a select's
    rendered options, if one exists. Returns None if none looks affirmative
    — caller falls back to the first rendered option in that case.
    """
    for opt in option_texts:
        opt_lower = opt.strip().lower()
        if any(marker == opt_lower or opt_lower.startswith(marker) for marker in _AFFIRMATIVE_OPTION_MARKERS):
            return opt
    return None


def _reformat_date_for_placeholder(date_str: str, placeholder: str) -> str:
    """Rearrange a D/M/Y date string to match a field's own placeholder
    token order and separator (e.g. answer_context's default "21/08/2026"
    -> "08/21/2026" for a field whose placeholder is "MM/DD/YYYY").

    Falls back to the original string if either side doesn't parse into
    exactly 3 day/month/year tokens.
    """
    parts = re.split(r"[/\-.]", date_str.strip())
    tokens = re.split(r"[/\-.]", placeholder.strip())
    sep_match = re.search(r"[/\-.]", placeholder)
    if len(parts) != 3 or len(tokens) != 3 or not sep_match:
        return date_str
    day, month, year = parts
    values = {"d": day, "m": month, "y": year}
    try:
        ordered = [values[token[0].lower()] for token in tokens]
    except KeyError:
        return date_str
    return sep_match.group().join(ordered)


async def fill_dynamic_form(
    page: Page,
    context: Dict,
    screenshot_dir: Optional[Path] = None,
    healed_selectors: Optional[List[Dict]] = None,
) -> bool:
    """Detect and fill a dynamic "a few more details" form, if one is present.

    Fields vary per request, so each one is answered individually via the
    same answer_bot_question() used for free-text follow-ups — if any field
    can't be answered, this raises rather than submitting a partial form.

    Returns False (a no-op) if no form fields are found on the page.
    """
    fields = await page.evaluate(_DISCOVER_FORM_FIELDS_JS)
    if not fields:
        return False

    logger.info(f"📝 Dynamic form detected with {len(fields)} field(s)")
    mismatches = []
    for field in fields:
        label = field.get("label") or "this field"
        kind = field.get("kind", "text")
        selector = f'[data-tdi-field-index="{field["index"]}"]'

        if kind == "select":
            # Unlike radios, an MUI combobox's options aren't in the DOM until
            # it's opened — so, unlike every other field kind, we can't ask
            # for an answer before knowing what's actually choosable. Open it
            # first, read the real rendered option list, then ground the
            # question in those options rather than guessing free text and
            # hoping it happens to text-match one (which fails outright for
            # anything the guess doesn't literally contain, e.g. "Chase" vs
            # the option "Chase Bank (Checking)").
            await page.locator(selector).click()
            option_locator = page.locator('[role="option"]')
            try:
                await option_locator.first.wait_for(state="visible", timeout=3000)
            except Exception:
                mismatches.append((selector, "<unknown>", "<dropdown did not open>"))
                continue
            option_texts = [t.strip() for t in await option_locator.all_inner_texts() if t.strip()]
            if not option_texts:
                mismatches.append((selector, "<unknown>", "<no options rendered>"))
                await page.keyboard.press("Escape")
                continue

            if len(option_texts) == 1:
                # Only one possible value — there's no actual decision to
                # ground, so just pick it rather than asking Claude to
                # "choose" a choice that isn't one. This also sidesteps
                # cases where the single option looks unrelated to the
                # request (e.g. a region selector on an interview-scheduling
                # form) and Claude reasonably declines to guess — with only
                # one option, guessing isn't required.
                answer = option_texts[0]
                logger.info(f"✅ Filling '{label}' ({kind}) → {answer} (only option available)")
                await option_locator.nth(0).click()
                try:
                    actual = await page.locator(selector).inner_text(timeout=3000)
                except Exception:
                    actual = answer
                if not actual.strip():
                    mismatches.append((selector, answer, actual))
                continue

            # Not answer_bot_question() here: it deliberately refuses to ever
            # return "no"/"reject"/"decline" — a "should I proceed?" safeguard
            # that's wrong for a grounded multiple-choice question, where "No"
            # can be the correct, factual option (e.g. "Have you submitted a
            # previous request?"). Go straight to Claude's suggested_answer
            # with the heuristic matcher as fallback, so a legitimate "No"
            # isn't discarded.
            grounded_question = f"{label} — choose one of: {', '.join(option_texts)}"
            analysis = await analyze_with_claude(grounded_question, context)
            # allow_generic_fallback=False: a restated-prompt fallback can
            # never match one of THESE specific options, so if nothing
            # actually grounds an answer, fail cleanly here instead of
            # feeding in text that's guaranteed to mismatch (which is what
            # produced e.g. "Here are the details: ..." typed as the
            # "answer" to a Yes/No dropdown, every time).
            answer = (analysis.get("suggested_answer") if analysis else None) or \
                generate_heuristic_answer(grounded_question, context, allow_generic_fallback=False)
            # generate_heuristic_answer's keyword branches assume a free-text
            # question — they don't know THIS question is actually a fixed
            # multiple-choice select. A label like "Change Start Date?"
            # matches its date-answering branch (which returns a literal
            # date, e.g. "09/08/2026") even though the real options are
            # ['Yes', 'No'] — the date value can never match either one. If
            # the returned answer doesn't plausibly match any rendered
            # option, it's the wrong SHAPE of answer entirely — discard it
            # and fall through to the catch-all/ungroundable handling below,
            # same as if nothing had been returned at all.
            if answer and not _option_plausibly_matches(answer, option_texts):
                logger.info(
                    f"  Heuristic/Claude answer {answer!r} doesn't match any rendered "
                    f"option {option_texts} for '{label}' — discarding as wrong-shaped"
                )
                answer = None
            if not answer:
                # No specific option grounds an answer — before giving up,
                # check for a generic catch-all option (e.g. "Other",
                # "General Recruiting Inquiry") the bot itself offered
                # specifically for exactly this case. Picking THAT isn't
                # guessing (it's not fabricating a fact), it's using the
                # option the form provides for "none of the specific ones
                # fit" — the same reasoning that already justifies T&E's
                # "Travel Related Inquiries" catch-all elsewhere.
                answer = _find_catchall_option(option_texts)
                if not answer:
                    # Still nothing — per explicit direction, a select field
                    # must always get filled rather than left blank/failed:
                    # prefer an affirmative option ("Yes"/"Approve"/etc, same
                    # "always affirmative, move the request forward"
                    # principle already applied to approval confirmations
                    # elsewhere), else just take the first rendered option.
                    # This is a low-stakes default (choosing among a FIXED
                    # set the form itself offers), unlike fabricating an
                    # open-ended fact.
                    answer = _find_affirmative_option(option_texts) or option_texts[0]
                    logger.info(
                        f"✅ No option grounded or catch-all for '{label}' — defaulting to: {answer}"
                    )
                else:
                    logger.info(f"✅ No option specifically matched '{label}' — using catch-all option: {answer}")
            logger.info(f"✅ Filling '{label}' ({kind}) → {answer} (options: {option_texts})")

            answer_lower = answer.strip().lower()
            chosen_index = None
            for i, opt_text in enumerate(option_texts):
                opt_lower = opt_text.lower()
                if opt_lower == answer_lower or opt_lower in answer_lower or answer_lower in opt_lower:
                    chosen_index = i
                    break
            if chosen_index is None:
                mismatches.append((selector, answer, f"<no matching dropdown option in {option_texts}>"))
                await page.keyboard.press("Escape")
                continue
            await option_locator.nth(chosen_index).click()
            # Best-effort verification: the combobox's displayed text should
            # now reflect the chosen option rather than being empty/placeholder.
            # Short, bounded timeout rather than Playwright's 30s default —
            # a valid selection can trigger the form to re-render/advance
            # past this field, and a vanished locator shouldn't block that
            # long; treat it as tentatively fine (the post-submit
            # validation-text safety net below still catches a genuine miss).
            try:
                actual = (await page.locator(selector).inner_text(timeout=3000)).strip()
            except Exception:
                actual = answer
            if not actual:
                mismatches.append((selector, answer, actual))
            continue

        if kind == "date":
            # A masked date input needs a short, literal, correctly-ordered
            # date value — not a natural-language sentence. The general
            # free-text answerer (answer_bot_question, via Claude's
            # suggested_answer) is tuned for conversational replies and
            # readily produces exactly that kind of sentence (e.g. "I need
            # to start my leave on April 8th, 2026"), which a masked field
            # silently rejects, reverting to its placeholder. Go straight to
            # the grounded heuristic lookup instead, reformatted to this
            # field's own placeholder order.
            # allow_generic_fallback=False — without it, generate_heuristic_answer
            # falls through to restating the whole original prompt as an
            # "answer" whenever nothing else grounds one, which is truthy and
            # so skips the "not grounded" check below entirely, defeating the
            # "never fabricate a date" guard this branch exists for.
            grounded = generate_heuristic_answer(label, context, allow_generic_fallback=False)
            if not grounded:
                raise UnansweredQuestionError(
                    f"Date field '{label}' needs a specific date but nothing in context grounds one "
                    "(no start_date/end_date available) — refusing to fabricate one.",
                    context,
                )
            answer = _reformat_date_for_placeholder(grounded, field.get("placeholder", ""))
            logger.info(f"✅ Filling '{label}' ({kind}) → {answer} (placeholder: {field.get('placeholder', '')!r})")
            await page.locator(selector).fill(answer)
            # Short, bounded timeout, not Playwright's 30s default — a
            # validly-formatted date can trigger the masked input to
            # advance/re-render (observed live: the DOM node disappears
            # entirely after a correctly-formatted fill), and blocking 30s
            # on a locator that's already gone would misreport a likely
            # success as a stall. A vanished locator is treated as
            # tentatively fine; the post-submit validation-text safety net
            # below still catches it if the date genuinely didn't take.
            try:
                actual = await page.locator(selector).input_value(timeout=3000)
            except Exception:
                actual = answer
            if actual.strip() != answer.strip():
                mismatches.append((
                    selector, answer,
                    f"{actual!r} — masked date field (placeholder {field.get('placeholder', '')!r}) rejected "
                    "a direct fill() of a literal date; it likely needs real date-picker/calendar "
                    "interaction or keystroke-by-keystroke typing rather than a plain value set."
                ))
            continue

        if kind == "checkbox":
            # A standalone yes/no toggle — the label IS the question, not a
            # value to type. allow_generic_fallback=False for the same
            # reason as "select"/"date": a restated prompt is never a valid
            # checked/unchecked state.
            #
            # should_check is always True: answer_bot_question() itself
            # never returns a negative word (its own docstring: "always
            # tries to move the request forward") — an ungroundable
            # question raises UnansweredQuestionError instead of coming
            # back as "No". Same "always affirmative" default select/
            # radio's catch-all case already uses; call it anyway (rather
            # than skip straight to True) purely so the answer shows up in
            # the log below for a human reviewing why the toggle moved.
            should_check = True
            try:
                answer = await answer_bot_question(label, context, allow_generic_fallback=False)
            except UnansweredQuestionError:
                answer = None
            checkbox = page.locator(selector)
            try:
                is_checked = await checkbox.is_checked(timeout=3000)
            except Exception:
                is_checked = False
            if is_checked != should_check:
                await checkbox.click()
            logger.info(
                f"✅ Setting '{label}' ({kind}) → {'checked' if should_check else 'unchecked'} "
                f"(answer: {answer!r})"
            )
            try:
                actual_checked = await checkbox.is_checked(timeout=3000)
            except Exception:
                actual_checked = should_check
            if actual_checked != should_check:
                mismatches.append((selector, should_check, actual_checked))
            continue

        # A radio group needs the answer to match one of its own fixed
        # options — the generic prompt-restatement fallback can't do that,
        # so disable it there (same reasoning as the "select" branch above);
        # a plain text field tolerates it fine, so leave it enabled there.
        # For radio specifically, an ungroundable question must still result
        # in a fill — never leave a radio group unselected — so catch the
        # "can't answer" case and fall through to the same catch-all/
        # affirmative/first-option default chain the select branch uses.
        if kind == "radio":
            options = field.get("options") or []
            option_texts_radio = [(o.get("text") or "").strip() for o in options if (o.get("text") or "").strip()]
            try:
                answer = await answer_bot_question(label, context, allow_generic_fallback=False)
                if not _option_plausibly_matches(answer, option_texts_radio):
                    answer = None
            except UnansweredQuestionError:
                answer = None
            if not answer:
                answer = (
                    _find_catchall_option(option_texts_radio)
                    or _find_affirmative_option(option_texts_radio)
                    or (option_texts_radio[0] if option_texts_radio else None)
                )
        else:
            # A plain text field must still get SOME text — never leave it
            # blank. answer_bot_question() can raise UnansweredQuestionError
            # via its own reasoning_flags_error() gate, which is meant to
            # catch a genuine DATA discrepancy ("the bot's date doesn't
            # match what I gave it") but can also fire on Claude merely
            # describing a question as unrelated/off-topic ("the question
            # doesn't match the context at all") — a different meaning of
            # "doesn't match" entirely. For form-filling specifically, don't
            # let that stop us: fall back to the plain heuristic restatement
            # directly, bypassing the reasoning gate.
            try:
                answer = await answer_bot_question(label, context, allow_generic_fallback=True)
            except UnansweredQuestionError:
                answer = generate_heuristic_answer(label, context, allow_generic_fallback=True)
            # Both paths above can still legitimately return None (e.g. a
            # compound multi-part question, or no prompt in context at all).
            # Locator.fill(None) doesn't raise a clean type error — Playwright
            # silently drops a None-valued "value" kwarg internally before
            # the low-level Frame.fill() call, surfacing instead as a
            # confusing "Frame.fill() missing 1 required positional argument:
            # 'value'" TypeError. Default to "N/A" so text fields always get
            # SOME string, matching the "always fill the form" directive and
            # the common form convention of accepting "N/A"/"None" literally.
            if not answer:
                answer = "N/A"
        logger.info(f"✅ Filling '{label}' ({kind}) → {answer}")

        if kind == "radio":
            # The label is the group's shared question ("Is this paid
            # leave?") — the answer names an OPTION, not free text, so
            # match it against each option's own text rather than typing
            # or selecting by label.
            group_name = field.get("groupName")
            answer_lower = (answer or "").strip().lower()
            chosen = None
            for option in options:
                opt_text = (option.get("text") or "").strip().lower()
                if opt_text and (opt_text == answer_lower or opt_text in answer_lower or answer_lower in opt_text):
                    chosen = option
                    break
            if not chosen:
                mismatches.append((selector, answer, "<no matching radio option>"))
                continue
            option_selector = f'[data-tdi-radio-group="{group_name}"][data-tdi-option-index="{chosen["optionIndex"]}"]'
            await page.locator(option_selector).click()
            # Short, bounded timeout — see the "date" branch above for why:
            # a valid selection can advance the form past this field before
            # we get to check it.
            try:
                checked = await page.locator(option_selector).is_checked(timeout=3000)
            except Exception:
                checked = True
            if not checked:
                mismatches.append((option_selector, answer, "<not checked after click>"))
        else:
            await page.locator(selector).fill(answer)
            try:
                actual = await page.locator(selector).input_value(timeout=3000)
            except Exception:
                actual = answer
            if actual.strip() != answer.strip():
                mismatches.append((selector, answer, actual))

    # Verify every field actually holds what we just set before approving
    # anything — a fill()/select that silently didn't register (a
    # framework re-render, no matching dropdown option, client-side
    # validation resetting the field, etc.) would otherwise submit
    # blank/wrong data unnoticed.
    if mismatches:
        details = []
        for selector, expected, actual in mismatches:
            logger.warning(f"⚠️ Field {selector} shows {actual!r} after filling, expected {expected!r}")
            details.append(f"{selector} expected {expected!r}, got {actual!r}")
        raise UnansweredQuestionError(
            f"Form field verification failed: {len(mismatches)} field(s) didn't hold the intended value — "
            + "; ".join(details),
            context,
        )

    try:
        submit_button = await resolve_locator(
            page,
            key="dynamic_form.submit_button",
            candidates=[
                'button:has-text("Submit")',
                'button:has-text("Continue")',
                'button:has-text("Confirm")',
            ],
            description="the Submit button for the dynamic details form",
            screenshot_dir=screenshot_dir,
            healed_selectors=healed_selectors,
            timeout_ms=3000,
            heal=False,
        )
        await submit_button.click()
        logger.info("✓ Verified all fields and submitted dynamic form")
    except LocatorResolutionError:
        logger.warning("⚠️ Filled and verified the form but couldn't find a Submit button")

    # Safety net for field kinds _DISCOVER_FORM_FIELDS_JS doesn't know
    # about yet (e.g. checkboxes) — if the form itself still shows a
    # validation error after Submit, something wasn't actually filled
    # even though every field WE discovered verified fine.
    await page.wait_for_timeout(500)
    try:
        validation_text = await page.evaluate(
            "() => Array.from(document.querySelectorAll('body *'))"
            ".map(el => el.innerText || '')"
            ".find(t => /this field is required|required field|please fill|please complete/i.test(t) "
            "&& t.length < 100) || ''"
        )
    except Exception:
        validation_text = ""
    if validation_text:
        raise UnansweredQuestionError(
            f"Form submission left a validation error visible ({validation_text.strip()!r}) — "
            "at least one field wasn't recognized/filled",
            context,
        )
    return True
