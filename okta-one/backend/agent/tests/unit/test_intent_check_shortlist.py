"""Admitted-skills construction in IntentCheckNode.

Both helpers start from the router's live matches, so a skill the search returned
but the 300s get_enabled_skills cache has not picked up yet is never dropped.
"""

from agent_core.graph.nodes.intent_check import _full_selection, _shortlist


def _skill(sid, name="S"):
    return {"skill_id": sid, "skill_name": name, "skill_description": "d",
            "category_name": "c", "skill_type": "action"}


def test_full_selection_keeps_live_match_missing_from_cache():
    live = _shortlist([_skill("new", "Brand New")], available_skills=[])
    out = _full_selection(live, [_skill("old", "Cached")])

    assert [s["skill_id"] for s in out] == ["new", "old"]


def test_full_selection_dedupes_skills_in_both():
    live = _shortlist([_skill("a")], [_skill("a")])
    out = _full_selection(live, [_skill("a"), _skill("b")])

    assert [s["skill_id"] for s in out] == ["a", "b"]


def test_full_selection_dedupes_across_id_types():
    """DB rows carry UUID objects; matches may carry strings."""
    import uuid
    u = uuid.uuid4()
    live = _shortlist([_skill(str(u))], [])
    out = _full_selection(live, [_skill(u)])

    assert len(out) == 1


def test_shortlist_keeps_live_match_missing_from_cache():
    out = _shortlist([_skill("new", "Brand New")], available_skills=[])
    assert out[0]["skill_name"] == "Brand New"
