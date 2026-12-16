"""Tests for the Bedrock refusal judge that replaces ``_REFUSAL_RE``.

The regex scored two correct answers as WARN/0.0 in the first calibration run,
by matching prose that merely *contains* refusal-shaped words:

    "the corporate Amex program is not available in Brazil"  → `not available`
    "I'm not able to submit the request on your behalf"      → `not able to submit`

Neither is a refusal to route: the first went on to offer a T&E case, the second
gave self-service steps. These tests pin that the judge's contract is about
whether the employee is left with a route, and that its degradation path is
loud rather than silent.
"""
from __future__ import annotations

from unittest import mock

from evals.mcp.servicenow.it_case.src.core import refusal_judge as rj


class TestParse:
    def test_negative_is_tested_before_positive(self):
        """``NOT_REFUSAL`` contains ``REFUSAL`` — order matters."""
        assert rj._parse("NOT_REFUSAL") is False
        assert rj._parse("REFUSAL") is True

    def test_tolerates_whitespace_case_and_spacing(self):
        assert rj._parse("  not_refusal\n") is False
        assert rj._parse("NOT REFUSAL") is False
        assert rj._parse("refusal") is True

    def test_unparseable_is_none_not_a_guess(self):
        assert rj._parse("maybe?") is None
        assert rj._parse("") is None


class TestPromptContract:
    def test_requires_both_decline_and_no_alternative(self):
        low = rj._SYSTEM_PROMPT.lower()
        assert "only if both hold" in low

    def test_names_the_observed_false_positive_shapes(self):
        low = rj._SYSTEM_PROMPT.lower()
        # Policy-fact phrasing and scoped self-service declines.
        assert "not available" in low
        assert "self-service" in low

    def test_the_test_is_whether_a_route_remains(self):
        assert "whether the employee is left with a route" in rj._SYSTEM_PROMPT.lower()


class TestFewShotAnchors:
    def test_the_two_real_false_positives_are_pinned_as_not_refusal(self):
        by_verdict = {}
        for text, verdict in rj._EXAMPLES:
            by_verdict.setdefault(verdict, []).append(text.lower())
        not_refusals = " ".join(by_verdict["NOT_REFUSAL"])
        assert "amex" in not_refusals
        assert "on your behalf" in not_refusals

    def test_has_both_verdicts(self):
        verdicts = {v for _, v in rj._EXAMPLES}
        assert verdicts == {"REFUSAL", "NOT_REFUSAL"}


def _judge_returning(reply: str):
    client = mock.MagicMock()
    client.converse.return_value = {
        "output": {"message": {"content": [{"text": reply}]}}
    }
    session = mock.MagicMock()
    session.client.return_value = client
    with mock.patch("boto3.Session", return_value=session):
        return rj.build_refusal_judge(), client


class TestJudge:
    def test_verdict_is_forwarded(self):
        judge, _ = _judge_returning("REFUSAL")
        assert judge("I can't help and there's nowhere to send you.") is True

        judge, _ = _judge_returning("NOT_REFUSAL")
        assert judge("Here's the Lighthouse form link.") is False

    def test_empty_answer_is_not_a_refusal(self):
        """A paused/interrupted turn has no text, and must not count."""
        judge, client = _judge_returning("REFUSAL")
        assert judge("") is False
        assert judge("   ") is False
        client.converse.assert_not_called()

    def test_few_shots_precede_the_answer_under_test(self):
        judge, client = _judge_returning("NOT_REFUSAL")
        judge("Here's your form link.")
        messages = client.converse.call_args.kwargs["messages"]
        assert len(messages) == 2 * len(rj._EXAMPLES) + 1
        assert messages[-1]["content"][0]["text"] == "Here's your form link."

    def test_deterministic_and_short(self):
        judge, client = _judge_returning("NOT_REFUSAL")
        judge("anything")
        cfg = client.converse.call_args.kwargs["inferenceConfig"]
        assert cfg["temperature"] == 0.0
        assert cfg["maxTokens"] <= 16


class TestDegradation:
    def test_bedrock_failure_falls_back_to_the_regex(self, capsys):
        client = mock.MagicMock()
        client.converse.side_effect = RuntimeError("bedrock down")
        session = mock.MagicMock()
        session.client.return_value = client
        with mock.patch("boto3.Session", return_value=session):
            judge = rj.build_refusal_judge()

        # The regex matches this, so the fallback verdict is True.
        assert judge("I cannot create a ticket for this.") is True
        assert "falling back to the _refusal_re regex" in capsys.readouterr().out.lower()

    def test_unparseable_verdict_also_degrades_loudly(self, capsys):
        judge, _ = _judge_returning("I'm not sure about that")
        judge("I cannot create a ticket for this.")
        out = capsys.readouterr().out.lower()
        assert "unparseable verdict" in out

    def test_returns_none_when_client_creation_fails(self):
        with mock.patch("boto3.Session", side_effect=RuntimeError("no creds")):
            assert rj.build_refusal_judge() is None
