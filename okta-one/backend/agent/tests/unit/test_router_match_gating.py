"""The router's single post-search filtration point (``_to_matches``).

Two properties matter here:

1. Rows are scored from the row's OWN fields, never by joining back to a
   separately fetched skill list. ``get_enabled_skills`` is LRU-cached for 300s
   while the search query is live, so a skill activated inside that window is
   returned by the search but absent from the cache — the old join dropped it and
   logged "no matches after filtering to available skills".

2. ``_to_matches`` does not gate. The SQL floors (UTTERANCE_MIN_SIMILARITY and
   TOPIC_MIN_SIMILARITY) are the only similarity gates, and there is no
   per-skill override.
"""

import importlib.util
import inspect
from unittest.mock import MagicMock

import pytest

from agent_core.services.skills import router as router_module
from agent_core.services.skills.router import SkillRouter


def _row(skill_id, name, similarity, **overrides):
    row = {
        "skill_id": skill_id,
        "skill_name": name,
        "similarity": similarity,
        "category_name": "Legal",
        "matched_utterance": "is this clause enforceable",
        "match_count": 3,
        "updated_at": None,
        "skill_description": "handles legal questions",
        "skill_type": "action",
    }
    row.update(overrides)
    return row


def _to_matches(rows, *, source="utterance"):
    router = SkillRouter.__new__(SkillRouter)  # no DB/embedding deps needed
    return router._to_matches(rows, source=source)


# ── No re-filter against a cached skill list ────────────────────────────────


def test_row_is_scored_without_any_available_skills_lookup():
    """A just-activated skill absent from the 300s cache must still route.

    _to_matches takes no skill list at all — the regression is structurally
    impossible rather than merely untested.
    """
    out = _to_matches([_row("brand-new-skill", "Legal", 0.85)])

    assert len(out) == 1
    assert out[0]["skill_id"] == "brand-new-skill"
    assert out[0]["category_name"] == "Legal"


def test_category_name_comes_from_the_row():
    out = _to_matches([_row("s1", "Legal", 0.85, category_name="Compliance")])
    assert out[0]["category_name"] == "Compliance"


def test_null_category_name_becomes_empty_string():
    """The LEFT JOIN on skill_category yields NULL for an uncategorised skill."""
    out = _to_matches([_row("s1", "Legal", 0.85, category_name=None)])
    assert out[0]["category_name"] == ""


# ── The SQL floor is the only gate ──────────────────────────────────────────


def test_to_matches_keeps_every_row_it_gets():
    """The SQL floor already removed weak rows, so none are dropped here."""
    out = _to_matches([
        _row("high", "Legal", 0.95),
        _row("low", "Expenses", 0.10),
    ])
    assert [m["skill_id"] for m in out] == ["high", "low"]


def test_to_matches_takes_no_floor_argument():
    params = inspect.signature(SkillRouter._to_matches).parameters
    assert "min_confidence_floor" not in params


@pytest.mark.asyncio
async def test_utterance_route_gates_only_with_the_sql_floor():
    router = SkillRouter.__new__(SkillRouter)
    router._config = router_module.RouterConfig()
    db = MagicMock()
    db.search_utterances_by_embedding.return_value = [_row("s1", "Legal", 0.85)]
    router._db = db

    out = await router._route_by_utterance([0.1] * 384)

    assert [m["skill_id"] for m in out] == ["s1"]
    _, kwargs = db.search_utterances_by_embedding.call_args
    assert kwargs["min_similarity"] == router._config.UTTERANCE_MIN_SIMILARITY
    assert "enforce_min_confidence" not in kwargs


def test_utterance_floor_defaults_to_0_70(monkeypatch):
    """Load a private copy of the module so the shared one is not touched."""
    monkeypatch.delenv("ROUTER_UTTERANCE_MIN_SIMILARITY", raising=False)
    spec = importlib.util.spec_from_file_location(
        "_router_default_probe", router_module.__file__
    )
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)

    assert probe.RouterConfig().UTTERANCE_MIN_SIMILARITY == 0.70


# ── Emitted shape ───────────────────────────────────────────────────────────


def test_source_label_is_recorded():
    out = _to_matches([_row("s1", "Legal", 0.85)], source="topic")
    assert out[0]["source"] == "topic"


def test_reasoning_includes_the_matched_utterance_and_count():
    out = _to_matches([_row("s1", "Legal", 0.85)])
    assert "is this clause enforceable" in out[0]["reasoning"]
    assert "count=3" in out[0]["reasoning"]


@pytest.mark.parametrize("rows", [[], None])
def test_empty_input_yields_empty_output(rows):
    assert _to_matches(rows or []) == []


# ── Metadata carried for the reasoner's admitted-skills shortlist ───────────


def test_match_carries_admitted_fields():
    """The shortlist is built from the match, so it must be self-sufficient.

    Intersecting matches with the cached available_skills list instead would drop
    a skill the live search returned but the 300s cache has not picked up.
    """
    out = _to_matches([_row("s1", "Legal", 0.85,
                            skill_description="contract review", skill_type="a2a")])

    assert out[0]["skill_description"] == "contract review"
    assert out[0]["skill_type"] == "a2a"


def test_missing_metadata_becomes_empty_string():
    row = _row("s1", "Legal", 0.85)
    row.pop("skill_description", None)
    row.pop("skill_type", None)
    out = _to_matches([row])

    assert out[0]["skill_description"] == ""
    assert out[0]["skill_type"] == ""


# ── A clone is an independent skill, not a version of its source ────────────


def test_clone_and_source_both_survive_as_separate_candidates():
    """A clone has its own lifecycle; it must not be collapsed into its source.

    Cloned skills share their source's utterance text verbatim, so they tie at
    identical similarity. The fix for that is the per-candidate search budget in
    SQL (so neither starves the other, nor any third skill) — NOT picking a
    winner between them. Dropping either is the bug this work exists to remove.
    """
    out = _to_matches([
        _row("source-1", "Legal", 1.0),
        _row("clone-1", "Legal (copy)", 1.0, source_skill_id="source-1"),
    ])

    assert [m["skill_id"] for m in out] == ["source-1", "clone-1"]


def test_clone_lineage_is_not_exposed_on_matches():
    """Provenance is a Studio/design-time concern, not a routing signal."""
    out = _to_matches([_row("clone-1", "Legal (copy)", 0.85, source_skill_id="source-1")])

    assert not any(k.startswith("_") for k in out[0])
    assert "source_skill_id" not in out[0]


# ── Empty classifier list must not block the live search ────────────────────


@pytest.mark.asyncio
async def test_empty_available_skills_still_runs_similarity_search():
    """A stale-empty cache must not stop the live search finding a new skill."""
    from unittest.mock import AsyncMock, MagicMock
    import numpy as np

    router = SkillRouter.__new__(SkillRouter)
    router._config = MagicMock(
        ENABLE_TOPIC_ROUTING=False, ENABLE_UTTERANCE_ROUTING=True,
        ENABLE_LLM_FALLBACK=True, ADJUDICATION_CONFIDENCE=0.70,
    )
    router._embedding_service = MagicMock(encode_batch=MagicMock(return_value=np.zeros((1, 384))))
    router._db = MagicMock()
    router._route_by_utterance = AsyncMock(return_value=[
        {"skill_id": "new", "skill_name": "Brand New", "confidence": 0.9, "source": "utterance"},
    ])
    router._route_by_llm = AsyncMock()

    out = await router.route("q", available_skills=[])

    assert [m["skill_id"] for m in out] == ["new"]
    router._route_by_llm.assert_not_called()


@pytest.mark.asyncio
async def test_empty_available_skills_skips_llm_rescue():
    """With no similarity hit and nothing to prompt with, return empty — no LLM call."""
    from unittest.mock import AsyncMock, MagicMock
    import numpy as np

    router = SkillRouter.__new__(SkillRouter)
    router._config = MagicMock(
        ENABLE_TOPIC_ROUTING=False, ENABLE_UTTERANCE_ROUTING=True,
        ENABLE_LLM_FALLBACK=True, ADJUDICATION_CONFIDENCE=0.70,
    )
    router._embedding_service = MagicMock(encode_batch=MagicMock(return_value=np.zeros((1, 384))))
    router._db = MagicMock()
    router._route_by_utterance = AsyncMock(return_value=[])
    router._route_by_llm = AsyncMock()

    assert await router.route("q", available_skills=[]) == []
    router._route_by_llm.assert_not_called()
