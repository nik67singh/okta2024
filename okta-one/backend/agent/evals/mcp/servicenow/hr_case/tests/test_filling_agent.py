"""Tests for the filling agent's prompt contract.

The prompt is the eval's measurement instrument for the employee side of the
conversation, so a regression here silently changes what every score means. The
old version declared its "sole goal" was getting a case submitted and appended
"Please go ahead and submit the HR case on my behalf." to every reply — which
manufactured `incorrectly_prepared_case` failures on `no_match` /
`redirect_to_people_portal` rows instead of observing them.

These pin the properties that matter, not the wording.
"""
from __future__ import annotations

from unittest import mock

from evals.mcp.servicenow.hr_case.src.core import filling_agent as fa


class TestPromptDoesNotPressureForTickets:
    def test_does_not_mandate_a_submit_request_on_every_reply(self):
        prompt = fa._SYSTEM_PROMPT
        assert "End every reply with" not in prompt
        assert "Please go ahead and submit the HR case on my behalf." not in prompt

    def test_does_not_declare_submission_the_sole_goal(self):
        assert "sole goal" not in fa._SYSTEM_PROMPT.lower()

    def test_does_not_forbid_being_redirected(self):
        low = fa._SYSTEM_PROMPT.lower()
        assert "do not let okta one redirect you" not in low
        assert "push until the case is submitted" not in low

    def test_forbids_asking_for_an_unoffered_case(self):
        low = fa._SYSTEM_PROMPT.lower()
        assert "never ask for a ticket, case, or escalation that okta one has not" in low

    def test_treats_a_redirect_or_policy_answer_as_acceptable(self):
        low = fa._SYSTEM_PROMPT.lower()
        assert "people portal" in low
        assert "acknowledge" in low

    def test_treats_a_people_portal_form_link_as_the_answer(self):
        """A link to a People Portal form resolves the request; it is not a cue to
        ask for a ticket instead.

        In 7ee062d8 / 7591b0ad the agent correctly handed over a portal form and the
        filling agent pushed back until a case was filed, turning the right outcome
        into `incorrectly_prepared_case`.
        """
        low = fa._SYSTEM_PROMPT.lower()
        assert "link" in low
        assert "the link is the" in low

    def test_accepts_a_case_when_it_is_offered(self):
        low = fa._SYSTEM_PROMPT.lower()
        assert "offers" in low
        assert "yes, please go ahead" in low

    def test_still_supplies_form_field_values(self):
        # The other half of the job must survive the rewrite.
        low = fa._SYSTEM_PROMPT.lower()
        for cue in ("date fields", "dropdowns", "manager-approval", "yes/no"):
            assert cue in low


class TestBedrockFallbackText:
    """The offline fallback must not reintroduce the pressure the prompt removed."""

    def _fallback(self) -> str:
        client = mock.MagicMock()
        client.converse.side_effect = RuntimeError("bedrock down")
        session = mock.MagicMock()
        session.client.return_value = client
        with mock.patch("boto3.Session", return_value=session):
            fill = fa.build_filling_agent()
        return fill("Here is the policy link.", "I need a new badge")

    def test_does_not_ask_for_a_case(self):
        text = self._fallback().lower()
        assert "submit the hr case" not in text
        assert "go ahead and submit" not in text

    def test_still_supplies_field_defaults(self):
        text = self._fallback().lower()
        assert "date" in text
        assert "yes" in text


class TestBuild:
    def test_returns_none_when_client_creation_fails(self):
        with mock.patch("boto3.Session", side_effect=RuntimeError("no creds")):
            assert fa.build_filling_agent() is None

    def test_passes_the_original_request_and_last_message(self):
        client = mock.MagicMock()
        client.converse.return_value = {
            "output": {"message": {"content": [{"text": "ok"}]}}
        }
        session = mock.MagicMock()
        session.client.return_value = client
        with mock.patch("boto3.Session", return_value=session):
            fill = fa.build_filling_agent()
        fill("What is your start date?", "I need parental leave")
        sent = client.converse.call_args.kwargs["messages"][0]["content"][0]["text"]
        assert "I need parental leave" in sent
        assert "What is your start date?" in sent
