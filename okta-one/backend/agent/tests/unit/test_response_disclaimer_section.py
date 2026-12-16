"""BTGAI-4126: the `## Response Disclaimer` section of a skill's system prompt.

load_skill splits the section off the prompt (so the model never sees it) and
puts it on active_skill; postprocess appends it (see
test_postprocess_response_disclaimer.py).
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from agent_core.graph.nodes.load_skill import LoadSkillNode
from agent_core.graph.nodes.postprocess import PostprocessNode
from agent_core.services.skills.skill_query_tool import (
    extract_search_guidance,
    split_response_disclaimer,
)


LEGAL = "**Disclaimer:** This is not legal advice. Contact the [Legal Support Center](https://legal.example.com/legal_support)."


def _load_skill(system_prompt: str) -> dict:
    """Run LoadSkillNode for a RAG skill whose LangSmith prompt is ``system_prompt``."""
    skill_config = {
        "skill_id": "sk-1",
        "skill_name": "legal",
        "skill_description": "desc",
        "category_name": "Legal",
        "system_prompt_name": "legal-prompt",
        "skill_type": "rag",
        "tools": [],
        "guardrail_config": {},
        "escalation_rule": {"rules": []},
        "pii_policy": "allow",
    }
    registry = MagicMock()
    registry.get_skill_config = AsyncMock(return_value=skill_config)
    loader = MagicMock()
    loader.load_prompt_with_model = AsyncMock(return_value=(system_prompt, None))
    classifier = MagicMock()
    classifier.classify = AsyncMock(return_value={"category": "allowed", "matched_rule": None, "matched_topic": None, "reason": ""})
    node = LoadSkillNode(registry=registry, loader=loader, guardrails=None, topic_classifier=classifier)
    state = {
        "router_result": {"skill_id": "sk-1", "skill_name": "legal"},
        "agent_name": "agent",
        "question": "hello",
        "messages": [],
    }
    return node(state, {"configurable": {"__access_token": "tok"}}, SimpleNamespace(context={"ref_id": "user-1"}))


# ── split_response_disclaimer ───────────────────────────────────────────────


def test_no_section_leaves_prompt_untouched():
    prompt = "You are the legal skill.\n\n## Search Guidance\nTry policy names."
    assert split_response_disclaimer(prompt) == (prompt, None)


@pytest.mark.parametrize("prompt", ["", None])
def test_empty_prompt(prompt):
    assert split_response_disclaimer(prompt) == (prompt, None)


def test_section_is_split_off_and_returned_verbatim():
    prompt = f"You are the legal skill.\n\n## Response Disclaimer\n{LEGAL}\n"
    assert split_response_disclaimer(prompt) == ("You are the legal skill.", LEGAL)


def test_section_keeps_inner_structure_and_indentation():
    body = "**Disclaimer:**\n\n- not legal advice\n- do not share externally\n\n    indented line"
    prompt = f"Instructions.\n\n## Response Disclaimer\n\n{body}\n\n"
    assert split_response_disclaimer(prompt) == ("Instructions.", body)


def test_section_runs_to_end_including_its_own_headings():
    # The section is last by convention, so a `##` inside it stays in it.
    body = f"{LEGAL}\n\n## Contact\nlegal@example.com"
    prompt = f"Instructions.\n\n## Response Disclaimer\n{body}"
    assert split_response_disclaimer(prompt) == ("Instructions.", body)


@pytest.mark.parametrize("heading", ["## response disclaimer", "  ## Response Disclaimer  ", "## RESPONSE DISCLAIMER"])
def test_heading_match_tolerates_case_and_surrounding_spaces(heading):
    assert split_response_disclaimer(f"Instructions.\n{heading}\n{LEGAL}") == ("Instructions.", LEGAL)


@pytest.mark.parametrize("body", ["", "\n\n", "   \n  "])
def test_empty_section_counts_as_no_disclaimer_but_is_still_removed(body):
    assert split_response_disclaimer(f"Instructions.\n\n## Response Disclaimer\n{body}") == ("Instructions.", None)


def test_crlf_prompt_is_split():
    prompt = f"Instructions.\r\n\r\n## Response Disclaimer\r\n{LEGAL}\r\n"
    assert split_response_disclaimer(prompt) == ("Instructions.", LEGAL)


def test_crlf_multiline_disclaimer_keeps_inner_line_endings():
    body = "**Disclaimer:**\r\n- not legal advice\r\n- do not share"
    prompt = f"Instructions.\r\n## Response Disclaimer\r\n\r\n{body}\r\n\r\n"
    assert split_response_disclaimer(prompt) == ("Instructions.", body)


def test_heading_must_be_on_its_own_line():
    # Mentioning the heading inline (e.g. in an instruction) is not a section.
    prompt = "Never write a ## Response Disclaimer yourself; the platform adds it."
    assert split_response_disclaimer(prompt) == (prompt, None)


def test_search_guidance_before_disclaimer_still_extracted():
    prompt = (
        "Instructions.\n\n## Search Guidance\nTry policy names.\n\n"
        f"## Response Disclaimer\n{LEGAL}"
    )
    stripped, disclaimer = split_response_disclaimer(prompt)
    assert disclaimer == LEGAL
    assert extract_search_guidance(stripped) == "Try policy names."


# ── load_skill wiring ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_load_skill_puts_disclaimer_on_active_skill_and_hides_it_from_model():
    result = await _load_skill(f"You are the legal skill.\n\n## Response Disclaimer\n{LEGAL}")

    assert result["active_skill"]["response_disclaimer"] == LEGAL
    model_prompt = result["skill_messages"][0].content
    assert model_prompt.startswith("You are the legal skill.")
    assert "Response Disclaimer" not in model_prompt
    assert "not legal advice" not in model_prompt


@pytest.mark.asyncio
async def test_load_skill_without_section_sets_no_disclaimer():
    result = await _load_skill("You are the legal skill.")
    assert result["active_skill"]["response_disclaimer"] is None


@pytest.mark.asyncio
async def test_disclaimer_from_prompt_reaches_postprocess_selection():
    result = await _load_skill(f"Instructions.\n## Response Disclaimer\n{LEGAL}")

    state = {"reasoning_steps": [], "active_skill": result["active_skill"]}
    assert PostprocessNode._collect_disclaimers(state) == [LEGAL]
