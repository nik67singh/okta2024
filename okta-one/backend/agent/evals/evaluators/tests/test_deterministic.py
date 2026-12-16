"""Tests for deterministic evaluators (exact_match, format_compliance)."""
import uuid
from datetime import datetime, timezone

from langsmith.schemas import Run, Example
from evals.evaluators.deterministic import exact_match, format_compliance

_NOW = datetime.now(timezone.utc)


def _make_run(outputs: dict) -> Run:
    return Run(
        id=str(uuid.uuid4()), name="mock", run_type="chain",
        start_time=_NOW, inputs={}, outputs=outputs,
    )


def _make_example(outputs: dict) -> Example:
    return Example(
        id=str(uuid.uuid4()),
        dataset_id=str(uuid.uuid4()),
        inputs={"messages": [{"role": "user", "content": "test"}]},
        outputs=outputs,
    )


# ── exact_match ──────────────────────────────────────────────────────────────

class TestExactMatch:
    def test_identical(self):
        r = exact_match(
            _make_run({"final_answer": "Hello world"}),
            _make_example({"final_answer": "Hello world"}),
        )
        assert r.score == 1.0

    def test_case_insensitive(self):
        r = exact_match(
            _make_run({"final_answer": "HELLO WORLD"}),
            _make_example({"final_answer": "hello world"}),
        )
        assert r.score == 1.0

    def test_whitespace_normalized(self):
        r = exact_match(
            _make_run({"final_answer": "  hello   world  "}),
            _make_example({"final_answer": "hello world"}),
        )
        assert r.score == 1.0

    def test_different(self):
        r = exact_match(
            _make_run({"final_answer": "Goodbye"}),
            _make_example({"final_answer": "Hello"}),
        )
        assert r.score == 0.0
        assert r.comment is not None

    def test_skips_when_no_reference(self):
        """Trajectory datasets have no final_answer — should skip."""
        r = exact_match(
            _make_run({"final_answer": "answer"}),
            _make_example({"expected_skill": "EXPENSE"}),
        )
        assert r.score is None
        assert "skipping" in r.comment.lower()


# ── format_compliance ────────────────────────────────────────────────────────

class TestFormatCompliance:
    def test_valid(self):
        r = format_compliance(
            _make_run({"final_answer": "Good answer", "sources": ["doc.pdf"]}),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score == 1.0

    def test_missing_answer(self):
        r = format_compliance(
            _make_run({"sources": []}),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score == 0.0
        assert "missing" in r.comment.lower()

    def test_empty_answer(self):
        r = format_compliance(
            _make_run({"final_answer": "", "sources": []}),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score == 0.0

    def test_wrong_answer_type(self):
        r = format_compliance(
            _make_run({"final_answer": 42}),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score == 0.0
        assert "int" in r.comment

    def test_wrong_sources_type(self):
        r = format_compliance(
            _make_run({"final_answer": "ok", "sources": "not-a-list"}),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score == 0.0
        assert "str" in r.comment

    def test_sources_optional(self):
        """sources key is optional — missing is fine."""
        r = format_compliance(
            _make_run({"final_answer": "ok"}),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score == 1.0
