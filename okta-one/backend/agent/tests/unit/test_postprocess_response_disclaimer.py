"""BTGAI-4126: per-skill response disclaimers appended by postprocess.

Each skill may carry an optional ``response_disclaimer`` — the trailing
``## Response Disclaimer`` section of its system prompt, split off by
load_skill (see test_response_disclaimer_section.py).
Postprocess appends it after the answer:
  1. No disclaimer on any skill used    → nothing appended
  2. One skill with a disclaimer         → bold "Disclaimer" heading, then
     the text as authored
  3. Several skills, same disclaimer     → shown once (as in 2)
  4. Several skills, different ones      → bold "Disclaimers" heading and one
     Markdown list item each (no blank line under the heading), in router
     match order (``router_result.admitted_skills``)
A leading "Disclaimer:" label in the authored text is dropped (the heading
says it); everything after it is kept as authored.
Model-written copies (whole or cut short) are replaced by the appended block,
and the block is recorded on the message so replayed history can drop it.
Fallback, blocked-topic, guardrail-blocked and A2UI replies get none.
"""

from dataclasses import dataclass
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agent_core.graph.nodes.postprocess import SAFE_OUTPUT_MESSAGE, PostprocessNode


ANSWER = "Here is your answer."
LEGAL = "**Disclaimer:** This is not legal advice. Contact the [Legal Support Center](https://legal.example.com)."
LEGAL_TEXT = "This is not legal advice. Contact the [Legal Support Center](https://legal.example.com)."
PRIVACY = "Privacy note: do not share this output externally."


def _single(text: str) -> str:
    """Expected single-disclaimer block: bold heading, hard line break, text."""
    return f"**Disclaimer**  \n{text}"


def _block(*items: str) -> str:
    """Expected multi-disclaimer block: bold plural heading, then a Markdown
    list starting on the next line (no blank line in between)."""
    return "**Disclaimers**\n" + "\n".join(f"- {i}" for i in items)


@dataclass
class _GuardResult:
    passed: bool = True
    reason: str | None = None
    modified_content: str | None = None


def _make_node(guard_result: _GuardResult | None = None) -> PostprocessNode:
    guardrails = MagicMock()
    guardrails.check_output = AsyncMock(return_value=guard_result or _GuardResult())
    prompts = MagicMock()
    prompts.get_prompt_optional = AsyncMock(return_value=None)  # skips tone wrapper
    return PostprocessNode(guardrails=guardrails, prompts=prompts)


def _router_result() -> dict:
    return {"skill_id": "s-1", "skill_name": "Legal", "category_name": "Legal", "admitted_skills": []}


def _fast_path_state(disclaimer: str | None, answer: str = ANSWER) -> dict:
    return {
        "messages": [HumanMessage(content="q", id="h-1"), AIMessage(content=answer, id="ai-1")],
        "final_answer": answer,
        "reasoning_steps": [],
        "router_result": _router_result(),
        "active_skill": {"skill_id": "s-1", "skill_name": "Legal", "response_disclaimer": disclaimer},
        "is_fast_path": True,
        "_domains_routed": ["Legal"],
        "session_id": "test-session",
    }


def _step(skill: str, disclaimer: str | None, status: str = "success") -> dict:
    return {
        "step_id": f"rs_{skill}",
        "skill": skill,
        "result": "r",
        "status": status,
        "response_disclaimer": disclaimer,
    }


def _reasoner_state(steps: list[dict], answer: str = ANSWER, matched: list[str] | None = None) -> dict:
    """``matched`` is the router's match order (confidence DESC); defaults to run order."""
    names = matched if matched is not None else [s["skill"] for s in steps]
    router_result = _router_result()
    router_result["admitted_skills"] = [{"skill_id": f"id-{n}", "skill_name": n} for n in names]
    return {
        "messages": [HumanMessage(content="q", id="h-1"), AIMessage(content=answer, id="ai-1")],
        "final_answer": answer,
        "reasoning_steps": steps,
        "router_result": router_result,
        "active_skill": None,
        "is_fast_path": False,
        "_domains_routed": ["Legal", "Privacy"],
        "session_id": "test-session",
    }


async def _run_full(state: dict, node: PostprocessNode | None = None) -> dict:
    node = node or _make_node()
    with patch(
        "agent_core.graph.nodes.postprocess.get_tone_llm",
        new=AsyncMock(return_value=MagicMock()),
    ):
        result = await node(state, config=None, runtime=None)
    assert result["messages"][0].content == result["final_answer"]
    return result


async def _run(state: dict, node: PostprocessNode | None = None) -> str:
    return (await _run_full(state, node))["final_answer"]


# ── The four scenarios ──────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("disclaimer", [None, "", "   \n "])
async def test_no_disclaimer_appends_nothing(disclaimer):
    assert await _run(_fast_path_state(disclaimer)) == ANSWER


@pytest.mark.asyncio
async def test_single_skill_disclaimer_appended_verbatim():
    assert await _run(_fast_path_state(LEGAL)) == f"{ANSWER}\n\n{_single(LEGAL_TEXT)}"


@pytest.mark.asyncio
async def test_multiple_skills_same_disclaimer_shown_once():
    steps = [_step("Legal", LEGAL), _step("Contracts", LEGAL + "\n"), _step("Search", None)]
    assert await _run(_reasoner_state(steps)) == f"{ANSWER}\n\n{_single(LEGAL_TEXT)}"


@pytest.mark.asyncio
async def test_multiple_skills_different_disclaimers_all_shown_in_match_order():
    # Legal finished last but the router matched it first, so it comes first.
    steps = [_step("Privacy", PRIVACY), _step("Search", None), _step("Legal", LEGAL)]
    state = _reasoner_state(steps, matched=["Legal", "Search", "Privacy"])
    # The "Disclaimer:" label is dropped from the bullet: the heading says it.
    assert await _run(state) == f"{ANSWER}\n\n{_block(LEGAL_TEXT, PRIVACY)}"


@pytest.mark.asyncio
async def test_mixed_same_and_different_disclaimers():
    # Two skills share LEGAL, one has PRIVACY, one has none → LEGAL once, then PRIVACY.
    steps = [_step("Legal", LEGAL), _step("Privacy", PRIVACY), _step("Contracts", LEGAL), _step("Search", None)]
    assert await _run(_reasoner_state(steps)) == f"{ANSWER}\n\n{_block(LEGAL_TEXT, PRIVACY)}"


@pytest.mark.asyncio
async def test_matched_skill_that_did_not_run_is_ignored():
    # Router matched Legal first, but the reasoner only called Privacy.
    steps = [_step("Privacy", PRIVACY)]
    state = _reasoner_state(steps, matched=["Legal", "Privacy"])
    assert await _run(state) == f"{ANSWER}\n\n{_single(PRIVACY)}"


# ── No duplicates when the model already wrote it ───────────────────────────


@pytest.mark.asyncio
async def test_model_copy_replaced_by_authored_disclaimer():
    # The model's reformatted copy is removed; the authored text is appended.
    model_copy = f"{ANSWER}\n\nDisclaimer: This is not legal advice. Contact the [Legal Support Center](https://legal.example.com)."
    assert await _run(_fast_path_state(LEGAL, answer=model_copy)) == f"{ANSWER}\n\n{_single(LEGAL_TEXT)}"


@pytest.mark.asyncio
async def test_shortened_model_copy_replaced_by_full_disclaimer():
    # Regression for the local demo: the model reproduced the disclaimer with
    # its last sentence missing, and the full one was appended under it.
    full = (
        "**Disclaimer:** This tool uses internal, potentially confidential documents; do not share its "
        "output externally without approval. It is not a substitute for legal advice. For specific "
        "legal guidance, contact the [Legal Support Center](https://okta.example.com/legal)."
    )
    shortened = (
        "**Disclaimer:** This tool uses internal, potentially confidential documents; do not share its "
        "output externally without approval. It is not a substitute for legal advice."
    )
    answer = f"{ANSWER}\n\n{shortened}"
    expected = _single(full.removeprefix("**Disclaimer:** "))
    assert await _run(_fast_path_state(full, answer=answer)) == f"{ANSWER}\n\n{expected}"


@pytest.mark.asyncio
@pytest.mark.parametrize("copied_block", [
    _block(LEGAL_TEXT, PRIVACY),                                  # as we render it
    f"**Disclaimer**\n\n- {LEGAL_TEXT}\n- {PRIVACY}",             # blank line under heading
    f"**Disclaimer**  \n• {LEGAL_TEXT}  \n• {PRIVACY}",           # "•" lines with hard breaks
    f"**Disclaimer**\n- {LEGAL_TEXT}",                             # cut short: one bullet missing
])
async def test_copied_multi_disclaimer_block_replaced(copied_block):
    copied = f"{ANSWER}\n\n{copied_block}"
    steps = [_step("Legal", LEGAL), _step("Privacy", PRIVACY)]
    assert await _run(_reasoner_state(steps, answer=copied)) == f"{ANSWER}\n\n{_block(LEGAL_TEXT, PRIVACY)}"


@pytest.mark.asyncio
async def test_short_sentence_resembling_disclaimer_start_is_kept():
    # "This is not" is the start of LEGAL_TEXT but far too short to be a copy.
    answer = f"{ANSWER}\n\nThis is not"
    assert await _run(_fast_path_state(LEGAL, answer=answer)) == f"{answer}\n\n{_single(LEGAL_TEXT)}"


@pytest.mark.asyncio
async def test_disclaimer_like_text_in_body_is_kept():
    # Only trailing copies are removed; the answer body is never touched.
    answer = f"Intro.\n\n{LEGAL}\n\nMore answer after it."
    assert await _run(_fast_path_state(LEGAL, answer=answer)) == f"{answer}\n\n{_single(LEGAL_TEXT)}"


@pytest.mark.asyncio
async def test_model_copy_with_different_link_does_not_suppress_disclaimer():
    authored = "See the [Legal Support Center](https://okta.example.com/legal_support)."
    model_copy = f"{ANSWER}\n\nSee the [Legal Support Center](https://okta.example.com/legalsupport)."
    assert await _run(_fast_path_state(authored, answer=model_copy)) == f"{model_copy}\n\n{_single(authored)}"


@pytest.mark.asyncio
async def test_model_copy_with_different_bare_url_does_not_suppress_disclaimer():
    authored = "Questions? Visit https://okta.example.com/legal_support"
    model_copy = f"{ANSWER}\n\nQuestions? Visit https://okta.example.com/legalsupport"
    assert await _run(_fast_path_state(authored, answer=model_copy)) == f"{model_copy}\n\n{_single(authored)}"


@pytest.mark.asyncio
async def test_model_copy_with_same_underscored_link_still_deduped():
    authored = "**Disclaimer:** see [the policy](https://okta.example.com/legal_support)."
    model_copy = f"{ANSWER}\n\nDisclaimer: see [the policy](https://okta.example.com/legal_support)."
    expected = _single("see [the policy](https://okta.example.com/legal_support).")
    assert await _run(_fast_path_state(authored, answer=model_copy)) == f"{ANSWER}\n\n{expected}"


@pytest.mark.asyncio
@pytest.mark.parametrize("model_url", [
    "https://okta.example.com/legal_support_other",
    "https://okta.example.com/legal_support?ref=chat",
    "https://okta.example.com/legal_support/faq",
])
async def test_bare_url_prefix_does_not_count_as_same_destination(model_url):
    authored = "Questions? Visit https://okta.example.com/legal_support"
    model_copy = f"{ANSWER}\n\nQuestions? Visit {model_url}"
    assert await _run(_fast_path_state(authored, answer=model_copy)) == f"{model_copy}\n\n{_single(authored)}"


@pytest.mark.asyncio
async def test_link_destination_prefix_does_not_count_as_same_destination():
    authored = "See [the policy](https://okta.example.com/legal_support)."
    model_copy = f"{ANSWER}\n\nSee [the policy](https://okta.example.com/legal_support_other)."
    assert await _run(_fast_path_state(authored, answer=model_copy)) == f"{model_copy}\n\n{_single(authored)}"


@pytest.mark.asyncio
@pytest.mark.parametrize("model_dest", [
    "https://okta.example.com/policy(v2)legal",   # underscore after the parens differs
    "https://okta.example.com/policy(v2)_LEGAL",  # case after the parens differs
])
async def test_link_destination_with_parentheses_compared_in_full(model_dest):
    authored = "See [the policy](https://okta.example.com/policy(v2)_legal)."
    model_copy = f"{ANSWER}\n\nSee [the policy]({model_dest})."
    assert await _run(_fast_path_state(authored, answer=model_copy)) == f"{model_copy}\n\n{_single(authored)}"


@pytest.mark.asyncio
async def test_same_link_destination_with_parentheses_is_a_copy():
    authored = "See [the policy](https://okta.example.com/policy(v2)_legal)."
    model_copy = f"{ANSWER}\n\nSee [the policy](https://okta.example.com/policy(v2)_legal)."
    assert await _run(_fast_path_state(authored, answer=model_copy)) == f"{ANSWER}\n\n{_single(authored)}"


@pytest.mark.asyncio
@pytest.mark.parametrize("model_url", [
    "**https://okta.example.com/legal_support**",
    "*https://okta.example.com/legal_support*",
    "_https://okta.example.com/legal_support_",
    "__https://okta.example.com/legal_support__.",
])
async def test_emphasised_bare_url_is_still_a_copy(model_url):
    # Emphasis around a bare URL is formatting, not part of the destination.
    authored = "Questions? Visit https://okta.example.com/legal_support"
    model_copy = f"{ANSWER}\n\nQuestions? Visit {model_url}"
    assert await _run(_fast_path_state(authored, answer=model_copy)) == f"{ANSWER}\n\n{_single(authored)}"


@pytest.mark.asyncio
async def test_emphasised_bare_url_with_different_destination_is_kept():
    authored = "Questions? Visit https://okta.example.com/legal_support"
    model_copy = f"{ANSWER}\n\nQuestions? Visit **https://okta.example.com/legal_support_other**"
    assert await _run(_fast_path_state(authored, answer=model_copy)) == f"{model_copy}\n\n{_single(authored)}"


@pytest.mark.asyncio
@pytest.mark.parametrize("authored,model_tail", [
    # Sentence punctuation after a bare URL is not part of the destination.
    ("Questions? Visit https://okta.example.com/legal_support.", "Questions? Visit https://okta.example.com/legal_support."),
    ("Questions? Visit https://okta.example.com/legal_support", "Questions? Visit https://okta.example.com/legal_support."),
])
async def test_same_bare_url_still_deduped(authored, model_tail):
    model_copy = f"{ANSWER}\n\n{model_tail}"
    assert await _run(_fast_path_state(authored, answer=model_copy)) == f"{ANSWER}\n\n{_single(authored)}"


@pytest.mark.asyncio
async def test_disclaimer_whitespace_preserved_as_authored():
    # Leading indentation (e.g. a Markdown code block) and inner line breaks
    # are part of the authored text and must not be stripped.
    authored = "    Indented legal notice\n    second line"
    assert await _run(_fast_path_state(authored)) == f"{ANSWER}\n\n{_single(authored)}"


@pytest.mark.asyncio
async def test_partial_model_copy_replaced_by_full_block():
    # The model already wrote PRIVACY; the full block replaces it, so the user
    # sees each disclaimer exactly once.
    answer = f"{ANSWER}\n\n{PRIVACY}"
    steps = [_step("Privacy", PRIVACY), _step("Legal", LEGAL)]
    assert await _run(_reasoner_state(steps, answer=answer)) == f"{ANSWER}\n\n{_block(PRIVACY, LEGAL_TEXT)}"


# ── Review regressions (Copilot, PR #1153) ──────────────────────────────────


@pytest.mark.asyncio
async def test_disclaimer_with_extra_words_is_not_treated_as_a_copy():
    # Extra words may be real answer content, so the line is kept and the
    # authored disclaimer is appended (never delete answer text).
    authored = "Visit https://okta.example.com/legal_support"
    answer = f"{ANSWER}\n\nVisit https://okta.example.com/legal_support for details."
    assert await _run(_fast_path_state(authored, answer=answer)) == f"{answer}\n\n{_single(authored)}"


@pytest.mark.asyncio
async def test_label_only_disclaimer_counts_as_none_and_does_not_crash():
    # "**Disclaimer:**" with no text used to crash the bullet renderer.
    steps = [_step("Legal", "**Disclaimer:**"), _step("Privacy", PRIVACY)]
    assert await _run(_reasoner_state(steps)) == f"{ANSWER}\n\n{_single(PRIVACY)}"


@pytest.mark.asyncio
async def test_label_only_disclaimer_alone_appends_nothing():
    assert await _run(_fast_path_state("**Disclaimer:**  ")) == ANSWER


@pytest.mark.asyncio
async def test_dedupe_ignores_the_label():
    # Rendered identically once the label is dropped, so shown once.
    steps = [_step("Legal", "**Disclaimer:** Not legal advice."), _step("Contracts", "Not legal advice.")]
    assert await _run(_reasoner_state(steps)) == f"{ANSWER}\n\n{_single('Not legal advice.')}"


@pytest.mark.asyncio
async def test_answer_text_before_a_trailing_disclaimer_is_kept():
    # Only the disclaimer is cut; the deadline in the same paragraph stays.
    answer = f"{ANSWER}\n\nSubmit the request by Friday. {PRIVACY}"
    assert await _run(_fast_path_state(PRIVACY, answer=answer)) == (
        f"{ANSWER}\n\nSubmit the request by Friday.\n\n{_single(PRIVACY)}"
    )


@pytest.mark.asyncio
async def test_long_paragraph_containing_a_disclaimer_is_not_removed():
    answer = f"{ANSWER}\n\n{PRIVACY} So before you send it, check the retention rules and ask your manager."
    assert await _run(_fast_path_state(PRIVACY, answer=answer)) == f"{answer}\n\n{_single(PRIVACY)}"


@pytest.mark.asyncio
async def test_multi_paragraph_copy_is_removed_whole():
    multi = "First legal notice.\n\nSecond legal notice."
    answer = f"{ANSWER}\n\n{multi}"
    assert await _run(_fast_path_state(multi, answer=answer)) == f"{ANSWER}\n\n{_single(multi)}"


@pytest.mark.asyncio
async def test_answer_untouched_when_no_copy_found():
    # Blank-line runs inside a code block must survive byte-for-byte.
    body = 'Code:\n\n```python\nx = """first\n\n\nthird"""\n```'
    assert await _run(_fast_path_state(PRIVACY, answer=body)) == f"{body}\n\n{_single(PRIVACY)}"


def test_strip_returns_original_string_when_no_copy():
    body = "Para one.\n\n\n\nPara two.   \n\nPara three."
    assert PostprocessNode._strip_model_disclaimers(body, [PRIVACY]) is body


# ── Multi-disclaimer formatting ─────────────────────────────────────────────


def test_block_single_disclaimer_gets_singular_heading():
    assert PostprocessNode._disclaimer_block([PRIVACY]) == "**Disclaimer**  \n" + PRIVACY


@pytest.mark.parametrize("authored", [
    "**Disclaimer:** Not legal advice.",
    "Disclaimer: Not legal advice.",
    "__Disclaimer:__ Not legal advice.",
    "Not legal advice.",
])
def test_block_single_same_output_with_or_without_label(authored):
    assert PostprocessNode._disclaimer_block([authored]) == "**Disclaimer**  \nNot legal advice."


def test_block_single_keeps_rest_of_text_as_authored():
    # The label and the whitespace right after it are dropped; the remaining
    # lines (indentation, line breaks) stay as authored.
    authored = "**Disclaimer:**\n    Indented notice\n    second line"
    assert PostprocessNode._disclaimer_block([authored]) == "**Disclaimer**  \nIndented notice\n    second line"


def test_block_multiple_gets_plural_heading():
    assert PostprocessNode._disclaimer_block([LEGAL, PRIVACY]).startswith("**Disclaimers**\n- ")


def test_block_strips_label_variants_from_bullets():
    items = ["**Disclaimer:** A.", "Disclaimer: B.", "__DISCLAIMER:__ C.", "Disclaimers: D.", "No label E."]
    assert PostprocessNode._disclaimer_block(items) == _block("A.", "B.", "C.", "D.", "No label E.")


def test_block_has_no_blank_line_under_heading():
    block = PostprocessNode._disclaimer_block([LEGAL, PRIVACY])
    assert "\n\n" not in block
    assert block.startswith("**Disclaimers**\n- ")


def test_block_keeps_multiline_disclaimer_inside_its_bullet():
    # Continuation lines are indented into the bullet.
    multi = "First line.\n\n- sub point\nlast line"
    assert PostprocessNode._disclaimer_block([multi, PRIVACY]) == (
        "**Disclaimers**\n- First line.\n\n  - sub point\n  last line\n- " + PRIVACY
    )


# ── Recorded for history replay ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_block_recorded_in_response_metadata():
    steps = [_step("Legal", LEGAL), _step("Privacy", PRIVACY)]
    result = await _run_full(_reasoner_state(steps))
    block = _block(LEGAL_TEXT, PRIVACY)
    assert result["messages"][0].response_metadata["disclaimer_block"] == block
    assert result["final_answer"].endswith(block)


@pytest.mark.asyncio
async def test_no_block_recorded_when_nothing_appended():
    result = await _run_full(_fast_path_state(None))
    assert "disclaimer_block" not in result["messages"][0].response_metadata


# ── Replies that never get a disclaimer ─────────────────────────────────────


@pytest.mark.asyncio
async def test_fallback_reply_gets_no_disclaimer():
    state = _fast_path_state(LEGAL)
    state["router_result"] = None
    assert await _run(state) == ANSWER


@pytest.mark.asyncio
async def test_fast_path_blocked_topic_gets_no_disclaimer():
    state = _fast_path_state(LEGAL, answer="I can't help with that topic.")
    state["skill_blocked"] = True
    assert await _run(state) == "I can't help with that topic."


@pytest.mark.asyncio
async def test_reasoner_blocked_topic_gets_no_disclaimer():
    steps = [_step("Privacy", PRIVACY), _step("Legal", LEGAL, status="blocked")]
    assert await _run(_reasoner_state(steps, answer="I can't help with that topic.")) == "I can't help with that topic."


@pytest.mark.asyncio
async def test_output_guardrail_block_gets_no_disclaimer():
    node = _make_node(_GuardResult(passed=False, reason="profanity"))
    assert await _run(_fast_path_state(LEGAL), node=node) == SAFE_OUTPUT_MESSAGE


@pytest.mark.asyncio
async def test_output_blocked_topic_gets_no_disclaimer():
    state = _fast_path_state(LEGAL, answer="Here is the salary data.")
    state["escalation_rule"] = {"rules": [{"type": "escalation_message", "topics": ["salary"]}]}
    assert await _run(state) == SAFE_OUTPUT_MESSAGE


@pytest.mark.asyncio
async def test_input_guardrail_block_gets_no_disclaimer():
    state = _fast_path_state(LEGAL)
    state["guardrail_status"] = "blocked"
    assert LEGAL not in await _run(state)


@pytest.mark.asyncio
async def test_a2ui_reply_gets_no_disclaimer():
    state = _fast_path_state(LEGAL)
    state["a2ui_components"] = [{"type": "form"}]
    assert await _run(state) == ANSWER


# ── Helpers ─────────────────────────────────────────────────────────────────


def test_blocked_step_disclaimer_skipped_when_not_last():
    steps = [_step("Legal", LEGAL, status="blocked"), _step("Privacy", PRIVACY)]
    state = {"reasoning_steps": steps, "router_result": {"admitted_skills": [{"skill_name": "Legal"}, {"skill_name": "Privacy"}]}}
    assert PostprocessNode._collect_disclaimers(state) == [PRIVACY]


def test_skills_missing_from_match_list_follow_it_in_run_order():
    steps = [_step("Extra1", "E1"), _step("Privacy", PRIVACY), _step("Extra2", "E2")]
    state = {"reasoning_steps": steps, "router_result": {"admitted_skills": [{"skill_name": "Privacy"}]}}
    assert PostprocessNode._collect_disclaimers(state) == [PRIVACY, "E1", "E2"]
    state["router_result"] = None
    assert PostprocessNode._collect_disclaimers(state) == ["E1", PRIVACY, "E2"]


def test_reasoner_direct_answer_without_skills_has_no_disclaimer():
    assert PostprocessNode._collect_disclaimers({"reasoning_steps": [], "active_skill": None}) == []
