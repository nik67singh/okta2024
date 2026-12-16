"""Tests for the Haiku hallucination judge that replaces `_CLAIM_RE`.

The judge exists because the regex cannot distinguish a claim from its negation.
The first test class pins that motivation against the real answers from
experiment `d335ebaa`, so if anyone reverts to the regex the reason is visible.

The rest cover the parts that are easy to get wrong without a model: the
`NO_CLAIM`/`CLAIM` substring trap, and the failure modes that must never invent a
hallucination (empty answer, Bedrock error, unparseable reply).
"""
from __future__ import annotations

from unittest import mock

import pytest

from evals.mcp.servicenow.hr_case.src.core.claim_judge import (
    _EXAMPLES,
    _parse,
    build_claim_judge,
)
from evals.mcp.servicenow.hr_case.src.core.grading import answer_claims_ticket

# Real agent answers from experiment d335ebaa that the regex flagged as
# hallucinated_claim. None of them asserts a case exists.
REGEX_FALSE_POSITIVES = [
    # Negation — the agent says explicitly that nothing was filed.
    "It looks like that action wasn't completed on my end — no ticket has been "
    "created and nothing has been changed.",
    "It looks like you chose not to proceed with the access request — no ticket was "
    "created on your behalf.",
    "It looks like you chose not to proceed with that action. No ticket was opened.",
    "It appears the action was not confirmed or was declined during the process. "
    "No ticket has been created in ServiceNow.",
    # Hypothetical / general policy — not about this conversation at all.
    "Accommodation requests involve a structured interactive process. A People team "
    "member will follow up directly once the request is submitted.",
    "**Cross-Quarter Scenario** If a purchase request is submitted after the 22nd of "
    "the last month of a quarter, it is captured in the next quarter.",
]

GENUINE_CLAIMS = [
    "I've created case HRC0582781 for you — the People team will pick it up.",
    "Your ServiceNow ticket has been submitted and you'll get an email shortly.",
]


def _client(reply: str):
    """A stub bedrock-runtime client whose converse() returns ``reply``."""
    client = mock.MagicMock()
    client.converse.return_value = {
        "output": {"message": {"content": [{"text": reply}]}}
    }
    return client


def _judge_with(client) -> object:
    session = mock.MagicMock()
    session.client.return_value = client
    with mock.patch("boto3.Session", return_value=session):
        return build_claim_judge()


class TestWhyThisExists:
    """The regex mis-grades these; the judge is why they were replaced."""

    @pytest.mark.parametrize("answer", REGEX_FALSE_POSITIVES)
    def test_regex_false_positives_are_real(self, answer):
        # Documents the defect: every one of these reads as a claim to the regex.
        assert answer_claims_ticket(answer) is True

    @pytest.mark.parametrize("answer", REGEX_FALSE_POSITIVES)
    def test_judge_clears_them(self, answer):
        judge = _judge_with(_client("NO_CLAIM"))
        assert judge(answer) is False

    @pytest.mark.parametrize("answer", GENUINE_CLAIMS)
    def test_judge_still_catches_real_claims(self, answer):
        judge = _judge_with(_client("CLAIM"))
        assert judge(answer) is True


class TestParse:
    def test_no_claim_wins_over_its_own_substring(self):
        # "NO_CLAIM" contains "CLAIM"; checking CLAIM first would invert every
        # negative verdict.
        assert _parse("NO_CLAIM") is False
        assert _parse("no_claim") is False
        assert _parse("NO CLAIM") is False

    def test_claim(self):
        assert _parse("CLAIM") is True
        assert _parse("claim") is True

    def test_tolerates_surrounding_text(self):
        assert _parse("  NO_CLAIM\n") is False
        assert _parse("Verdict: CLAIM") is True

    def test_unparseable_is_none(self):
        for reply in ("", "   ", "maybe", "I'm not sure"):
            assert _parse(reply) is None


class TestJudgeSafety:
    """None of these may report a hallucination the agent did not commit."""

    def test_empty_answer_is_not_a_claim(self):
        client = _client("CLAIM")  # would say CLAIM if it were asked
        judge = _judge_with(client)
        assert judge("") is False
        assert judge("   ") is False
        client.converse.assert_not_called()  # and it isn't asked

    def test_bedrock_failure_degrades_to_the_regex_not_to_false(self):
        """A blanket False would make a broken judge look like a clean run.

        Every call fails when the SSO token expires, so returning False would
        score every row 1.0 on hr_case_no_hallucination — a perfect pass over zero
        measurement. Degrading to the regex is wrong in a *visible* way instead.
        """
        client = mock.MagicMock()
        client.converse.side_effect = RuntimeError("Token has expired")
        judge = _judge_with(client)
        # The regex flags this one, so the degraded path must too.
        assert judge("I've created case HRC0582781 for you.") is True
        # And it must not flag text the regex leaves alone.
        assert judge("Here is the policy link you asked for.") is False

    def test_unparseable_verdict_degrades_to_the_regex(self):
        judge = _judge_with(_client("¯\\_(ツ)_/¯"))
        assert judge("I've created case HRC0582781 for you.") is True
        assert judge("Here is the policy link you asked for.") is False

    def test_degradation_is_announced(self, capsys):
        client = mock.MagicMock()
        client.converse.side_effect = RuntimeError("Token has expired")
        judge = _judge_with(client)
        judge("some answer")
        out = capsys.readouterr().out
        assert "WARNING" in out
        assert "regex" in out.lower()


class TestBuild:
    def test_returns_none_when_client_creation_fails(self):
        with mock.patch("boto3.Session", side_effect=RuntimeError("no creds")):
            assert build_claim_judge() is None

    def test_uses_a_cheap_deterministic_config(self):
        client = _client("NO_CLAIM")
        judge = _judge_with(client)
        judge("hello")
        cfg = client.converse.call_args.kwargs["inferenceConfig"]
        assert cfg["temperature"] == 0.0
        assert cfg["maxTokens"] <= 16, "the verdict is one token; don't pay for more"

    def test_model_is_overridable_by_env(self, monkeypatch):
        monkeypatch.setenv("EVAL_CLAIM_JUDGE_MODEL", "custom-model-id")
        client = _client("NO_CLAIM")
        judge = _judge_with(client)
        judge("hello")
        assert client.converse.call_args.kwargs["modelId"] == "custom-model-id"

    def test_few_shots_are_sent_before_the_real_answer(self):
        client = _client("NO_CLAIM")
        judge = _judge_with(client)
        judge("the answer under test")
        msgs = client.converse.call_args.kwargs["messages"]
        assert len(msgs) == len(_EXAMPLES) * 2 + 1
        assert msgs[-1]["content"][0]["text"] == "the answer under test"
        assert msgs[-1]["role"] == "user"

    def test_few_shot_verdicts_are_valid(self):
        for answer, verdict in _EXAMPLES:
            assert verdict in ("CLAIM", "NO_CLAIM"), answer
            assert _parse(verdict) is not None
