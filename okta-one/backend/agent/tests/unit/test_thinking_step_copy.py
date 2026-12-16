"""Unit tests for the team-framed thinking-step copy helpers.

The reasoner emits the "open" ("Checking with Finance team…") and
retrieval_executor / followup_check emit the "close". Because the user reads both
halves in one transcript, they have to agree on how the other party is named — a
skill-slugged close beside a team-named open reads as two different operations.
These tests pin that agreement and the team-less fallback.
"""
import pytest

from agent_core.graph.nodes.followup_check import (
    _RECHECK_TEAM_VARIANTS,
    _RECHECK_UNTEAMED_VARIANTS,
    _recheck_step,
)
from agent_core.graph.nodes.reasoner import (
    _TEAM_DISPATCH_VARIANTS,
    _UNTEAMED_DISPATCH_VARIANTS,
    _dispatch_step,
    _team_labels,
)
from agent_core.graph.nodes.retrieval_executor import (
    _HEARD_BACK_TEAM_VARIANTS,
    _HEARD_BACK_UNTEAMED_VARIANTS,
    _NOTHING_BACK_TEAM_VARIANTS,
    _NOTHING_BACK_UNTEAMED_VARIANTS,
    _heard_back_step,
    _nothing_back_step,
)


def _pending(*skill_ids):
    return [{"router_result": {"skill_id": sid}} for sid in skill_ids]


# ── _team_labels ─────────────────────────────────────────────────────────────

class TestTeamLabels:
    def test_maps_skills_to_their_owning_team(self):
        labels = _team_labels(
            _pending("expense"),
            [{"skill_id": "expense", "category_name": "Finance"}],
        )
        assert labels == ["Finance team"]

    def test_two_skills_in_one_category_collapse_to_one_team(self):
        labels = _team_labels(
            _pending("expense", "invoice"),
            [
                {"skill_id": "expense", "category_name": "Finance"},
                {"skill_id": "invoice", "category_name": "Finance"},
            ],
        )
        assert labels == ["Finance team"]

    def test_preserves_dispatch_order(self):
        labels = _team_labels(
            _pending("laptop", "expense"),
            [
                {"skill_id": "expense", "category_name": "Finance"},
                {"skill_id": "laptop", "category_name": "IT"},
            ],
        )
        assert labels == ["IT team", "Finance team"]

    def test_categoryless_skills_contribute_nothing(self):
        # No category_name is seeded today, so this is the common path. Naming the
        # skill slug instead would put "Checking with ask-bt…" in front of a user.
        assert _team_labels(_pending("ask-bt"), [{"skill_id": "ask-bt"}]) == []

    def test_unknown_skill_id_is_skipped(self):
        assert _team_labels(_pending("ghost"), []) == []


# ── Open / close copy ────────────────────────────────────────────────────────

class TestDispatchStep:
    def test_team_framed_when_teams_known(self):
        assert _dispatch_step(["Finance team"]) in [
            v.format(team="Finance team") for v in _TEAM_DISPATCH_VARIANTS
        ]

    def test_joins_multiple_teams(self):
        step = _dispatch_step(["Finance team", "IT team"])
        assert "Finance team, IT team" in step

    def test_falls_back_to_teamless_copy(self):
        assert _dispatch_step([]) in _UNTEAMED_DISPATCH_VARIANTS


class TestCloseSteps:
    @pytest.mark.parametrize(
        "step_fn,team_variants,unteamed_variants",
        [
            (_heard_back_step, _HEARD_BACK_TEAM_VARIANTS, _HEARD_BACK_UNTEAMED_VARIANTS),
            (_nothing_back_step, _NOTHING_BACK_TEAM_VARIANTS, _NOTHING_BACK_UNTEAMED_VARIANTS),
            (_recheck_step, _RECHECK_TEAM_VARIANTS, _RECHECK_UNTEAMED_VARIANTS),
        ],
    )
    def test_team_framed_when_team_known(self, step_fn, team_variants, unteamed_variants):
        assert step_fn("Finance team") in [
            v.format(team="Finance team") for v in team_variants
        ]

    @pytest.mark.parametrize(
        "step_fn,team_variants,unteamed_variants",
        [
            (_heard_back_step, _HEARD_BACK_TEAM_VARIANTS, _HEARD_BACK_UNTEAMED_VARIANTS),
            (_nothing_back_step, _NOTHING_BACK_TEAM_VARIANTS, _NOTHING_BACK_UNTEAMED_VARIANTS),
            (_recheck_step, _RECHECK_TEAM_VARIANTS, _RECHECK_UNTEAMED_VARIANTS),
        ],
    )
    def test_falls_back_to_teamless_copy(self, step_fn, team_variants, unteamed_variants):
        assert step_fn("") in unteamed_variants


class TestNoConsultingWording:
    """Confluence review: "don't use consulting" — enforce it so it can't creep back."""

    def test_no_variant_says_consulting(self):
        all_variants = (
            _TEAM_DISPATCH_VARIANTS
            + _UNTEAMED_DISPATCH_VARIANTS
            + _HEARD_BACK_TEAM_VARIANTS
            + _HEARD_BACK_UNTEAMED_VARIANTS
            + _NOTHING_BACK_TEAM_VARIANTS
            + _NOTHING_BACK_UNTEAMED_VARIANTS
            + _RECHECK_TEAM_VARIANTS
            + _RECHECK_UNTEAMED_VARIANTS
        )
        offenders = [v for v in all_variants if "consult" in v.lower()]
        assert offenders == []
