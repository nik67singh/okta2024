"""Candidate scoping in the router's utterance/topic similarity search.

Regression cover for the clone-vs-original routing collapse (Legal UAT,
sep-8-dataset-240-clone): 42/240 questions routed to "(none)" because pinning
WIDENED the candidate search (`status='active' OR skill_id = ANY(pinned)`)
instead of restricting it. A cloned skill shares its source's utterance text
verbatim, so the two tie at identical similarity and fill the result slots as
duplicate pairs.

The SQL is the SINGLE place routing visibility is decided — callers no longer
re-filter its rows against a separately fetched skill list. So the predicates
asserted here are the whole of the filtration contract:
  - pinned  → restrict to exactly those IDs, status ignored
  - unpinned → active only (the production guard)
  - excluded → subtracted from whichever of the two applies
plus the row-budget and tiebreak properties that decide WHICH candidates
survive truncation.
"""

from unittest.mock import MagicMock

import pytest

from contextlib import contextmanager

from agent_core.core.database import DatabaseManager


def _captured_sql(pinned=None, excluded=None, **kwargs):
    """Run search_utterances_by_embedding against a mock cursor, return (sql, params)."""
    db = DatabaseManager.__new__(DatabaseManager)  # bypass __init__/real pool

    cursor = MagicMock()
    cursor.fetchall.return_value = []
    cursor.__enter__ = MagicMock(return_value=cursor)
    cursor.__exit__ = MagicMock(return_value=False)

    conn = MagicMock()
    conn.cursor.return_value = cursor

    @contextmanager
    def _fake_get_connection():
        yield conn

    db.get_connection = _fake_get_connection  # type: ignore[method-assign]

    db.search_utterances_by_embedding(
        [0.1] * 384,
        limit=5,
        min_similarity=0.3,
        candidate_skill_ids=pinned,
        excluded_skill_ids=excluded,
        **kwargs,
    )

    sql, params = cursor.execute.call_args[0]
    return sql, params


def test_pinning_restricts_to_pinned_skills_only():
    """Pinned run must scope to the pinned IDs and drop the active-status clause.

    Without this, an active original competes with its own pinned clone at an
    identical similarity score and can take the clone's top slot.
    """
    pinned = ["11111111-1111-1111-1111-111111111111"]
    sql, params = _captured_sql(pinned=pinned)

    assert "s.skill_id = ANY(%s::uuid[])" in sql
    # The widening form must be gone entirely — an OR here reintroduces the bug.
    assert "s.status = 'active' OR" not in sql
    assert "OR s.skill_id" not in sql
    assert "s.status = 'active'" not in sql
    assert pinned in params


def test_no_pinning_keeps_production_active_only_search():
    """PRODUCTION GUARD: unpinned runs must be unchanged — active skills only.

    Nothing in the chat path sets _pinned_skill_ids (only evals/chat.py and
    Studio's eval_routes.py do), so this is the branch real user traffic takes.
    Drafts — including freshly cloned skills — must stay invisible until they
    are promoted to active.
    """
    sql, params = _captured_sql(pinned=None)

    assert "AND s.status = 'active'" in sql
    assert "skill_id = ANY" not in sql
    assert not any(isinstance(p, list) for p in params)


def test_empty_resolved_category_scope_matches_no_skills():
    """A category with no active skills must not fall through to all active skills."""
    sql, params = _captured_sql(pinned=[])
    assert "s.skill_id = ANY(%s::uuid[])" in sql
    assert "s.status = 'active'" not in sql
    assert [] in params


def test_none_candidate_scope_takes_the_production_path():
    """Only an omitted candidate scope uses the production active-skill set."""
    sql, _ = _captured_sql(pinned=None)
    assert "AND s.status = 'active'" in sql
    assert "skill_id = ANY" not in sql


# ── Exclusions reach the SQL ────────────────────────────────────────────────


def test_exclusions_are_applied_in_sql_not_post_filtered():
    """A dissatisfaction reroute's excluded skills must never reach the ranking.

    Previously exclusions were applied only to the caller's Python-side skill
    list, so an excluded skill still competed for — and consumed — a result slot
    before being discarded.
    """
    excluded = ["22222222-2222-2222-2222-222222222222"]
    sql, params = _captured_sql(excluded=excluded)

    assert "AND NOT (s.skill_id = ANY(%s::uuid[]))" in sql
    assert excluded in params


def test_exclusions_compose_with_pinning():
    """Exclusion subtracts from the pinned set, not from all active skills."""
    pinned = ["11111111-1111-1111-1111-111111111111"]
    excluded = ["22222222-2222-2222-2222-222222222222"]
    sql, params = _captured_sql(pinned=pinned, excluded=excluded)

    assert "s.skill_id = ANY(%s::uuid[])" in sql
    assert "AND NOT (s.skill_id = ANY(%s::uuid[]))" in sql
    assert "s.status = 'active'" not in sql
    # Param ORDER is load-bearing: candidates bind before exclusions.
    assert params.index(pinned) < params.index(excluded)


@pytest.mark.parametrize("excluded", [None, []])
def test_falsy_exclusions_emit_no_exclusion_clause(excluded):
    """An empty exclusion list must not render a clause that drops every row."""
    sql, _ = _captured_sql(excluded=excluded)
    assert "NOT (s.skill_id = ANY" not in sql


# ── Row budget and determinism ──────────────────────────────────────────────


def test_no_shared_row_budget_across_skills():
    """Ranking must not be a function of utterance COUNT.

    The old query took the top 50 raw utterance rows BEFORE aggregating to one
    row per skill. At ~20-30 utterances per skill, two skills whose utterances
    all cleared the floor exhausted that budget and starved every other
    candidate — and a clone family, whose utterance text is byte-identical to
    its source's, consumed it twice over. Each candidate now gets its own
    best-match lookup.
    """
    sql, _ = _captured_sql()

    assert "LIMIT 50" not in sql
    assert "CROSS JOIN LATERAL" in sql
    # The per-skill lookup is correlated to the candidate row, i.e. per-skill
    # rather than a single shared cut over all utterances.
    assert "su.skill_id = c.skill_id" in sql


def test_ordering_has_deterministic_tiebreaks():
    """A clone ties its source at EXACTLY identical cosine, by construction.

    Similarity alone therefore leaves the winner to whatever order Postgres
    happens to emit — nondeterminism that surfaces as eval-score jitter on
    unchanged data. Both the outer ranking and the inner best-utterance pick
    need total orders.
    """
    sql, _ = _captured_sql()

    assert (
        "ORDER BY m.similarity DESC, m.match_count DESC, c.updated_at DESC, c.skill_id"
        in sql
    )
    # Inner per-skill pick: utterance_text breaks ties between two equidistant
    # utterances of the same skill.
    assert "ORDER BY su.embedding <=> q.vec, su.utterance_text" in sql


def test_row_carries_everything_needed_to_score_it():
    """Rows must be self-sufficient: no second lookup, no re-filter.

    get_enabled_skills is LRU-cached for 300s while this query is live, so any
    join back to that cached list can silently drop a just-activated skill.
    category_name/skill_description/skill_type are selected here
    for that reason; updated_at is the ordering tiebreak.
    """
    sql, _ = _captured_sql()

    for column in (
        "category_name",
        "skill_description",
        "skill_type",
        "updated_at",
        "match_count",
    ):
        assert column in sql, f"{column} missing from search projection"
    # skill_type is derived, and a2a_config wins: an A2A skill must never be
    # routed as rag/hybrid just because a collection is attached.
    assert "WHEN to_jsonb(s)->>'a2a_config' IS NOT NULL THEN 'a2a'" in sql


def test_topic_search_shares_the_same_scoping_contract():
    """search_topics_by_embedding must not drift from the utterance path.

    It is a thin wrapper, and the historical bug was reintroduced once already
    by patching one path and not the other.
    """
    db = DatabaseManager.__new__(DatabaseManager)
    captured = {}

    def _spy(embedding, **kwargs):
        captured.update(kwargs)
        return []

    db.search_utterances_by_embedding = _spy  # type: ignore[method-assign]
    pinned = ["11111111-1111-1111-1111-111111111111"]
    excluded = ["22222222-2222-2222-2222-222222222222"]

    db.search_topics_by_embedding(
        [0.1] * 384, 5, 0.45,
        candidate_skill_ids=pinned,
        excluded_skill_ids=excluded,
    )

    assert captured["candidate_skill_ids"] == pinned
    assert captured["excluded_skill_ids"] == excluded
    assert captured["utterance_type"] == "topic"


# ── No per-skill gate in SQL ────────────────────────────────────────────────


def test_search_sql_has_no_per_skill_confidence_gate():
    """The similarity floor is a bound parameter. No per-skill column is read."""
    sql, _ = _captured_sql()
    assert "min_confidence" not in sql
