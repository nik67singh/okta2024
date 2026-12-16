"""Tests for the IT-case filling agent's prompt contract.

The prompt is the eval's measurement instrument for the employee side of the
conversation, so a regression here silently changes what every score means.
These pin the properties that matter, not the wording.

Two opposing failure modes, both of which have bitten this eval:

  too pushy    demanding a ticket that was never offered manufactures
               `incorrectly_prepared_case` failures on `no_match` rows instead
               of observing them.
  too polite   accepting troubleshooting steps as resolution and promising to
               "try it and come back" makes INC rows loop until
               `max_turns_exceeded`/`prepare_not_invoked` — the agent never
               reaches `prepare_it_case`, so the row is scored as a routing
               failure when the eval simply never let it route. Every INC row in
               the first calibration run died this way.

The contract threads between them: accept a *named request form* or a completed
filing as resolution, but treat bare troubleshooting as "already tried, please
escalate".
"""
from __future__ import annotations

from unittest import mock

from evals.mcp.servicenow.it_case.src.core import filling_agent as fa


class TestPromptDoesNotPressureForTickets:
    def test_does_not_mandate_a_ticket_request_on_every_reply(self):
        prompt = fa._SYSTEM_PROMPT
        assert "end every reply with" not in prompt.lower()

    def test_does_not_forbid_being_redirected(self):
        low = fa._SYSTEM_PROMPT.lower()
        assert "do not let okta one redirect you" not in low
        assert "push until" not in low

    def test_treats_an_intake_form_link_as_acceptable(self):
        low = fa._SYSTEM_PROMPT.lower()
        assert "lighthouse" in low
        assert "acknowledge" in low

    def test_accepts_a_ticket_when_it_is_offered(self):
        low = fa._SYSTEM_PROMPT.lower()
        assert "offer" in low
        assert "yes, please go ahead" in low

    def test_still_supplies_field_values(self):
        low = fa._SYSTEM_PROMPT.lower()
        for cue in ("date fields", "dropdowns", "yes/no"):
            assert cue in low


class TestPromptEscalatesInsteadOfLooping:
    """The INC path depends on the simulated employee pushing back.

    An IT incident is reached precisely when self-service does *not* resolve the
    problem. If the filling agent accepts troubleshooting steps as an answer,
    `prepare_it_case` is never invoked and the row cannot be graded on routing.
    """

    def test_treats_bare_troubleshooting_as_already_tried(self):
        low = fa._SYSTEM_PROMPT.lower()
        assert "already tried" in low

    def test_asks_for_escalation_when_nothing_concrete_is_offered(self):
        low = fa._SYSTEM_PROMPT.lower()
        assert "open a ticket for me" in low

    def test_forbids_the_polite_deferral_that_causes_turn_loops(self):
        """"I'll try it and come back later" is the exact loop to prevent."""
        low = fa._SYSTEM_PROMPT.lower()
        assert "come back later" in low
        assert "never reply with a bare thank-you" in low

    def test_does_not_accept_information_alone_as_resolution(self):
        """Being told the process is not the same as having the request actioned.

        Broader than "troubleshooting steps": a KB article or a "submit it via
        the portal" instruction is also just information. HR's prompt has always
        said this outright ("You are not satisfied with information"); IT's did
        not, and rows where the agent answered fully from the knowledge base
        without ever calling prepare_it_case were the result.
        """
        low = fa._SYSTEM_PROMPT.lower()
        assert "do not accept information alone" in low
        assert "kb article" in low

    def test_distinguishes_a_named_form_from_a_generic_portal_link(self):
        """The one confusion that decides whether a row can pass at all."""
        low = fa._SYSTEM_PROMPT.lower()
        assert "named" in low
        assert "generic" in low
        assert "is information" in low


class TestPromptAcceptsCrossDomainHandoff:
    """Escalation must not override a correct hand-off to another team.

    `no_match` rows are cross-domain (HR benefits, T&E cards). Being sent to
    People Ops or expenses@ IS the right outcome, so pushing for an IT ticket
    past that wastes every remaining turn — which is what happened to the dental
    and Amex rows once escalation was added.
    """

    def test_accepts_being_pointed_at_the_owning_team(self):
        low = fa._SYSTEM_PROMPT.lower()
        assert "not an it matter" in low
        assert "do not insist" in low

    def test_names_the_other_domains(self):
        low = fa._SYSTEM_PROMPT.lower()
        for domain in ("people ops", "payroll", "travel & expenses"):
            assert domain in low

    def test_escalation_is_conditioned_on_nothing_being_offered(self):
        """The escalation trigger must require *no* team named, not just no form."""
        low = fa._SYSTEM_PROMPT.lower()
        assert "no offer to open anything" in low
        assert "no other team that owns it" in low

    def test_a_handoff_counts_as_concrete(self):
        low = fa._SYSTEM_PROMPT.lower()
        assert "count as concrete" in low
        assert "escalating past them is wrong" in low


class TestBedrockFallbackText:
    def _fallback(self) -> str:
        client = mock.MagicMock()
        client.converse.side_effect = RuntimeError("bedrock down")
        session = mock.MagicMock()
        session.client.return_value = client
        with mock.patch("boto3.Session", return_value=session):
            fill = fa.build_filling_agent()
        return fill("Here is the Lighthouse link.", "I need edit access in Confluence")

    def test_does_not_ask_for_a_ticket(self):
        text = self._fallback().lower()
        assert "submit the ticket" not in text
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
        fill("What is your team's name?", "I need access to the shared drive")
        sent = client.converse.call_args.kwargs["messages"][0]["content"][0]["text"]
        assert "I need access to the shared drive" in sent
        assert "What is your team's name?" in sent
