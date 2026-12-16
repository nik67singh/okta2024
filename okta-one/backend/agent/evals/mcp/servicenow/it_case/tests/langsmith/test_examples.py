"""Tests for the ``--exclude-ambiguous`` row filter.

The flagged rows are the ones where ``prepare_it_case`` returned the same answer
standalone and inside the agent while disagreeing with the dataset label — so the
label is the open question, not the model (see ai-agents-2
``evals/it_case/reports/07_it_label_review_round2_20260921.md``). Two properties
matter and are pinned here: the flag is read out of a CSV *string* rather than a
bool, and filtering happens BEFORE ``--limit`` samples, so a capped run still
yields ``limit`` gradeable rows instead of silently fewer.
"""
from __future__ import annotations

from types import SimpleNamespace

from evals.mcp.servicenow.it_case.src.langsmith.examples import (
    drop_ambiguous,
    is_ambiguous,
    load_examples,
)


def _ex(flag, name="q"):
    return SimpleNamespace(id=name, inputs={"ambiguous_question": flag, "question": name})


class TestIsAmbiguous:
    def test_truthy_strings_are_flagged(self):
        for value in ("true", "TRUE", " true ", "yes", "1"):
            assert is_ambiguous(_ex(value)), value

    def test_falsey_and_absent_values_are_not(self):
        for value in ("false", "FALSE", "", "no", "0", None):
            assert not is_ambiguous(_ex(value)), value

    def test_a_missing_key_or_absent_inputs_is_not_flagged(self):
        assert not is_ambiguous(SimpleNamespace(inputs={}))
        assert not is_ambiguous(SimpleNamespace(inputs=None))


class TestDropAmbiguous:
    def test_it_keeps_only_unflagged_rows(self):
        kept = drop_ambiguous(
            [_ex("true", "a"), _ex("false", "b"), _ex(None, "c")], log=lambda _m: None
        )
        assert [e.id for e in kept] == ["b", "c"]

    def test_a_v1_style_dataset_is_left_untouched(self):
        rows = [_ex("false", str(i)) for i in range(5)]
        assert len(drop_ambiguous(rows, log=lambda _m: None)) == 5

    def test_it_says_when_nothing_was_flagged(self):
        """A silent no-op would hide that the dataset predates the flag."""
        lines: list[str] = []
        drop_ambiguous([_ex("false")], log=lines.append)
        assert any("no rows carry" in line for line in lines)


class TestLoadExamplesOrdering:
    """Filtering must precede sampling, or --limit returns fewer gradeable rows."""

    @staticmethod
    def _patched(monkeypatch, rows):
        """Stand in for the shared loader, honouring ``limit`` the way it really
        does — otherwise the ordering assertion below passes either way."""
        def _fake(_name, limit=None, _seed=42, **_kw):
            out = list(rows)
            return out if limit is None else out[:limit]
        monkeypatch.setattr(
            "evals.mcp.servicenow.it_case.src.langsmith.examples._shared_load_examples",
            _fake,
        )

    def test_limit_is_applied_after_the_filter(self, monkeypatch):
        # Flagged row first: filtering second would spend the limit on it and
        # return 1 gradeable row instead of 2.
        rows = [_ex("true", "a"), _ex("false", "b"), _ex("false", "c")]
        self._patched(monkeypatch, rows)
        got = load_examples("ds", 2, 42, exclude_ambiguous=True, log=lambda _m: None)
        assert [e.id for e in got] == ["b", "c"]

    def test_the_filter_is_off_by_default(self, monkeypatch):
        rows = [_ex("true", "a"), _ex("false", "b")]
        self._patched(monkeypatch, rows)
        assert len(load_examples("ds", None, 42, log=lambda _m: None)) == 2

    def test_sampling_stays_reproducible_for_a_given_seed(self, monkeypatch):
        rows = [_ex("false", str(i)) for i in range(20)]
        self._patched(monkeypatch, rows)
        kw = {"exclude_ambiguous": True, "log": lambda _m: None}
        first = [e.id for e in load_examples("ds", 5, 7, **kw)]
        assert first == [e.id for e in load_examples("ds", 5, 7, **kw)]
