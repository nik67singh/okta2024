from unittest.mock import MagicMock

import pytest

from app.catalog import Category, CategoryCache
from app.discovery import (
    Candidate,
    DiscoveryOutcome,
    FormClassification,
    FormOption,
    discover,
)

GEN = "27c78de49f331200d9011977677fcfb3"
BADGE = "f686522347898e905448f597536d43fd"

_CATS = [
    Category(id=GEN, name="General Inquiry", short_description="Ask a general question"),
    Category(id=BADGE, name="Badge Request", short_description="For badge requests"),
]


def _cache():
    return CategoryCache(config=MagicMock(ttl_seconds=86400), fetch_fn=lambda _c: _CATS)


def _runnable(verdict):
    r = MagicMock()
    if verdict is not None:
        r.invoke.return_value = verdict
    return r


def test_exact_match_returns_matched_high_and_skips_model():
    r = _runnable(None)
    out = discover(r, _cache(), "I need a Badge Request please")
    assert out.status == "matched"
    assert out.selected.form_id == BADGE
    assert out.confidence == "high"
    r.invoke.assert_not_called()


def test_partial_word_does_not_exact_match_and_uses_model():
    r = _runnable(FormClassification(status="matched", selected_form_id=BADGE, confidence="medium",
                                     clarifying_question="Did you mean Badge Request?"))
    out = discover(r, _cache(), "badge")
    r.invoke.assert_called_once()
    assert out.status == "needs_clarification"


def test_matched_high():
    out = discover(_runnable(FormClassification(status="matched", selected_form_id=GEN, confidence="high")),
                   _cache(), "xyz")
    assert out.status == "matched" and out.selected.form_id == GEN


def test_matched_medium_needs_clarification():
    out = discover(_runnable(FormClassification(status="matched", selected_form_id=GEN, confidence="medium",
                                                clarifying_question="Confirm?")), _cache(), "xyz")
    assert out.status == "needs_clarification"
    assert any(o.form_id == GEN for o in out.options)


def test_ambiguous_needs_clarification():
    out = discover(_runnable(FormClassification(status="ambiguous", confidence="low",
                   candidates=[Candidate(form_id=GEN, reason="a"), Candidate(form_id=BADGE, reason="b")],
                   clarifying_question="Which?")), _cache(), "xyz")
    assert out.status == "needs_clarification"
    assert {o.form_id for o in out.options} == {GEN, BADGE}


def test_no_match_with_suggestions():
    out = discover(_runnable(FormClassification(status="no_match", confidence="low")), _cache(), "xyz")
    assert out.status == "no_match"
    assert any("General Inquiry" in s and GEN in s for s in out.suggestions)


def test_unknown_selected_id_downgrades_to_no_match():
    out = discover(_runnable(FormClassification(status="matched", selected_form_id="nope", confidence="high")),
                   _cache(), "xyz")
    assert out.status == "no_match"


def test_unknown_candidates_dropped():
    out = discover(_runnable(FormClassification(status="ambiguous", confidence="low",
                   candidates=[Candidate(form_id=GEN, reason="r"), Candidate(form_id="bogus", reason="r")],
                   clarifying_question="?")), _cache(), "xyz")
    assert {o.form_id for o in out.options} == {GEN}


def test_ambiguous_all_unknown_maps_to_no_match():
    out = discover(_runnable(FormClassification(status="ambiguous", confidence="low",
                   candidates=[Candidate(form_id="x", reason="r"), Candidate(form_id="y", reason="r")],
                   clarifying_question="?")), _cache(), "xyz")
    assert out.status == "no_match"


def test_runnable_errors_propagate():
    r = MagicMock()
    r.invoke.side_effect = RuntimeError("bedrock down")
    with pytest.raises(RuntimeError, match="bedrock down"):
        discover(r, _cache(), "no exact match here")
