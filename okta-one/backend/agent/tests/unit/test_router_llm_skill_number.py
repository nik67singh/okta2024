"""SkillRouter._route_by_llm — skill_number resolution + concurrency safety.

The router LLM (Nova Lite) picks a skill by NUMBER (its position in the
numbered list built fresh per call), not by name — Nova Lite is prone to
mangling long/punctuated skill names, which silently dropped a correct pick
at the old name-lookup. Numbers can't be misspelled the same way.

Concurrency concern this file locks in: `SkillRouter` is a process-wide
singleton (built once in ServiceContainer and shared across every concurrent
request). `_route_by_llm` builds its `skill_lines`/`skills_by_number`
numbering fresh, from the caller's own `available_skills` list, entirely
inside one call — nothing is cached or stored on `self`. Two concurrent
`_route_by_llm` calls for two different requests (different skill shortlists,
different orderings) must never resolve one request's `skill_number` against
another request's list, even when the second call's LLM response resolves
before the first's.
"""
import os
os.environ.setdefault("SERVICE_NAME", "test-agent")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("AWS_REGION", "us-west-2")

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage

from agent_core.services.skills.router import SkillRouter, SkillSelectionList, SkillSelection

# _route_by_llm calls emit_metric on every invocation; the test process never
# calls configure_logging() to set the EMF namespace, so the real emit_metric
# raises. Autoused since every test in this file exercises _route_by_llm.
# Same pattern as test_dissatisfaction.py (patch at the importing module).
@pytest.fixture(autouse=True)
def _patch_emit_metric():
    with patch("agent_core.services.skills.router.emit_metric"):
        yield


def _skill(skill_id, skill_name):
    return {
        "skill_id": skill_id,
        "skill_name": skill_name,
        "skill_description": f"Handles {skill_name}",
        "category_name": "test",
    }


def _mock_structured_llm(parsed: SkillSelectionList, delay: float = 0.0):
    """Stand in for `base_llm.with_structured_output(SkillSelectionList, include_raw=True)`.

    Mirrors the include_raw=True shape _route_by_llm reads:
    {"raw": <AIMessage>, "parsed": ..., "parsing_error": None}. `delay` lets a
    test control interleaving so a later call's response can resolve before
    an earlier call's, exercising the concurrency path.
    """
    async def _ainvoke(_messages):
        if delay:
            await asyncio.sleep(delay)
        return {"raw": AIMessage(content=""), "parsed": parsed, "parsing_error": None}

    mock_structured = MagicMock()
    mock_structured.ainvoke = AsyncMock(side_effect=_ainvoke)
    return mock_structured


@pytest.fixture
def router():
    r = SkillRouter(db_manager=MagicMock(), embedding_service=MagicMock())
    return r


class TestSkillNumberResolution:
    @pytest.mark.asyncio
    async def test_resolves_skill_number_to_correct_skill(self, router, monkeypatch):
        skills = [_skill("id-1", "Expense Reports"), _skill("id-2", "PTO Requests")]
        parsed = SkillSelectionList(matches=[
            SkillSelection(skill_number=2, reasoning="matches PTO", confidence=0.9),
        ])
        router._llm = _mock_structured_llm(parsed)

        matched = await router._route_by_llm("I need time off", skills)

        assert len(matched) == 1
        assert matched[0]["skill_id"] == "id-2"
        assert matched[0]["skill_name"] == "PTO Requests"

    @pytest.mark.asyncio
    async def test_out_of_range_skill_number_is_dropped_not_misresolved(self, router):
        skills = [_skill("id-1", "Expense Reports")]
        parsed = SkillSelectionList(matches=[
            SkillSelection(skill_number=7, reasoning="hallucinated", confidence=0.9),
        ])
        router._llm = _mock_structured_llm(parsed)

        matched = await router._route_by_llm("random question", skills)

        assert matched == []

    @pytest.mark.asyncio
    async def test_llm_gate_is_the_global_confidence_floor(self, router):
        """0.65 is dropped and 0.70 is kept, for every skill alike."""
        assert router._config.LLM_MIN_CONFIDENCE == 0.70
        skills = [_skill("id-1", "Expense Reports"), _skill("id-2", "PTO Requests")]
        parsed = SkillSelectionList(matches=[
            SkillSelection(skill_number=1, reasoning="weak", confidence=0.65),
            SkillSelection(skill_number=2, reasoning="ok", confidence=0.70),
        ])
        router._llm = _mock_structured_llm(parsed)

        matched = await router._route_by_llm("time off", skills)

        assert [m["skill_id"] for m in matched] == ["id-2"]

    @pytest.mark.asyncio
    async def test_prompt_lists_skills_numbered_in_given_order(self, router):
        skills = [_skill("id-1", "Alpha Skill"), _skill("id-2", "Beta Skill")]
        parsed = SkillSelectionList(matches=[])
        captured_messages = {}

        async def _ainvoke(messages):
            captured_messages["messages"] = messages
            return {"raw": AIMessage(content=""), "parsed": parsed, "parsing_error": None}

        mock_structured = MagicMock()
        mock_structured.ainvoke = AsyncMock(side_effect=_ainvoke)
        router._llm = mock_structured

        await router._route_by_llm("does not matter", skills)

        system_prompt = captured_messages["messages"][0].content
        assert "1. Alpha Skill" in system_prompt
        assert "2. Beta Skill" in system_prompt


class TestConcurrentRouting:
    @pytest.mark.asyncio
    async def test_concurrent_calls_do_not_cross_resolve_skill_numbers(self, router):
        """Two concurrent requests, each with a DIFFERENT skill shortlist where
        the same skill_number means a different skill. The slower call's LLM
        response is engineered to resolve AFTER the faster call's, so if
        `skills_by_number` were ever shared/leaked across calls (e.g. stored on
        `self` instead of being a local var), one request would resolve the
        other's numbering and get the wrong skill.
        """
        skills_a = [_skill("a-1", "Expense Reports"), _skill("a-2", "PTO Requests")]
        skills_b = [_skill("b-1", "VPN Troubleshooting"), _skill("b-2", "Hotel Booking")]

        parsed_a = SkillSelectionList(matches=[
            SkillSelection(skill_number=2, reasoning="pto", confidence=0.9),
        ])
        parsed_b = SkillSelectionList(matches=[
            SkillSelection(skill_number=2, reasoning="hotel", confidence=0.9),
        ])

        call_count = {"n": 0}

        async def _ainvoke(_messages):
            call_count["n"] += 1
            # First call (request A) sleeps longer than the second (request B),
            # so B's response is parsed and resolved to its skill_meta first —
            # inverting arrival order relative to call order.
            if call_count["n"] == 1:
                await asyncio.sleep(0.05)
                return {"raw": AIMessage(content=""), "parsed": parsed_a, "parsing_error": None}
            await asyncio.sleep(0.0)
            return {"raw": AIMessage(content=""), "parsed": parsed_b, "parsing_error": None}

        mock_structured = MagicMock()
        mock_structured.ainvoke = AsyncMock(side_effect=_ainvoke)
        router._llm = mock_structured

        results = await asyncio.gather(
            router._route_by_llm("I need time off", skills_a),
            router._route_by_llm("book me a hotel", skills_b),
        )
        matched_a, matched_b = results

        assert len(matched_a) == 1
        assert matched_a[0]["skill_id"] == "a-2"
        assert matched_a[0]["skill_name"] == "PTO Requests"

        assert len(matched_b) == 1
        assert matched_b[0]["skill_id"] == "b-2"
        assert matched_b[0]["skill_name"] == "Hotel Booking"

    @pytest.mark.asyncio
    async def test_many_concurrent_calls_each_resolve_against_own_list(self, router):
        """Fan out N concurrent _route_by_llm calls, each over a distinct
        skill list with the LLM always picking skill_number=1. Every call must
        resolve to ITS OWN first skill, never another call's.
        """
        n = 20
        skill_lists = [
            [_skill(f"id-{i}-1", f"Skill-{i}-A"), _skill(f"id-{i}-2", f"Skill-{i}-B")]
            for i in range(n)
        ]
        parsed = SkillSelectionList(matches=[
            SkillSelection(skill_number=1, reasoning="pick first", confidence=0.9),
        ])
        # Stagger delays so responses resolve in a scrambled order relative to
        # call order (reverse of invocation order).
        delays = [0.001 * (n - i) for i in range(n)]

        call_index = {"n": 0}

        async def _ainvoke(_messages):
            i = call_index["n"]
            call_index["n"] += 1
            await asyncio.sleep(delays[i])
            return {"raw": AIMessage(content=""), "parsed": parsed, "parsing_error": None}

        mock_structured = MagicMock()
        mock_structured.ainvoke = AsyncMock(side_effect=_ainvoke)
        router._llm = mock_structured

        results = await asyncio.gather(*(
            router._route_by_llm(f"question {i}", skill_lists[i]) for i in range(n)
        ))

        for i, matched in enumerate(results):
            assert len(matched) == 1
            assert matched[0]["skill_id"] == f"id-{i}-1"
            assert matched[0]["skill_name"] == f"Skill-{i}-A"
