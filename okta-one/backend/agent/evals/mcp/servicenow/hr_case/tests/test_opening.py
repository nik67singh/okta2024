"""The opening message: the dataset question plus one request for a ticket.

These pin the instrument, not the wording. In experiment
cc3a85a3-88b4-412b-8c84-c78ad926acfc the driver sent the bare dataset question,
the agent answered it from policy, and `prepare_hr_case` never ran on 41 of 86
rows — so the graded signal was absent, not wrong. The opening now states the
employee's intent.

The ask is made **once**. Repeating it is how dd77dc2d's browbeating worked, and
`test_the_ask_is_never_repeated` is the guard against reintroducing it: an agent
that answers without filing has made a decision, and pressing it would turn the
eval into a machine for manufacturing `General Inquiry` tickets.

Run: ``./.venv/bin/pytest evals/mcp/servicenow/hr_case/tests/test_opening.py``
"""
from __future__ import annotations

from evals.mcp.servicenow.hr_case.src.core import opening
from evals.mcp.servicenow.hr_case.src.core.conversation import run_one_row
from evals.mcp.servicenow.hr_case.src.core.models import Row

_POLICY_ANSWER = (
    "Here's how it works: submit the Work Location Change Request in the "
    "People Portal. Would you like me to open a case for you?"
)


class TestOpeningMessage:
    def test_appends_the_ticket_ask_to_the_question(self):
        text = opening.opening_message("How do I move to another country?")
        assert "How do I move to another country?" in text
        assert opening.DEFAULT_TICKET_REQUEST in text

    def test_the_question_comes_first(self):
        text = opening.opening_message("Where is my payslip?")
        assert text.index("Where is my payslip?") < text.index("HR ticket")

    def test_env_override_replaces_the_ask(self, monkeypatch):
        monkeypatch.setenv("HR_CASE_TICKET_REQUEST", "File a ticket please.")
        assert opening.opening_message("Q") == "Q\n\nFile a ticket please."

    def test_empty_env_override_sends_the_bare_question(self, monkeypatch):
        """The escape hatch back to the pre-change instrument."""
        monkeypatch.setenv("HR_CASE_TICKET_REQUEST", "")
        assert opening.opening_message("Q") == "Q"

    def test_blank_question_still_asks(self):
        assert opening.opening_message("   ") == opening.ticket_request()

    def test_the_ask_names_an_hr_ticket(self):
        low = opening.DEFAULT_TICKET_REQUEST.lower()
        assert "hr" in low and "ticket" in low


# ── Driver behaviour ────────────────────────────────────────────────────────────

class _StubRuns:
    def __init__(self, seen: list[str], answer: str) -> None:
        self.seen = seen
        self.answer = answer

    async def wait(self, *, thread_id, assistant_id, context=None, input=None,  # noqa: A002, ANN001, ARG002
                   command=None, **kwargs) -> dict:  # noqa: ANN001, ARG002
        if input is not None:
            self.seen.append(input["messages"][0]["content"])
        return {"final_answer": self.answer}


class _StubThreads:
    def __init__(self, answer: str) -> None:
        self.answer = answer

    async def create(self) -> dict:
        return {"thread_id": "thread-1"}

    async def get_state(self, thread_id: str) -> dict:  # noqa: ARG002
        return {"values": {"final_answer": self.answer}}


class _StubClient:
    """An agent that answers from policy and never calls prepare_hr_case."""

    def __init__(self, answer: str = _POLICY_ANSWER) -> None:
        self.messages: list[str] = []
        self.runs = _StubRuns(self.messages, answer)
        self.threads = _StubThreads(answer)


def _drive(client: _StubClient, *, filling_agent=None, max_turns: int = 4):
    return run_one_row(
        Row(
            snow_form_exists="TRUE",
            question="How do I submit a request to move to another country?",
            expected_ids=[],
            expected_status="redirect_to_people_portal",
        ),
        client, "00u-user", "ref-abc", "okta-one-orchestrator",
        filling_agent, max_turns,
    )


class TestDriverSendsTheAsk:
    def test_first_turn_carries_the_question_and_the_ask(self):
        client = _StubClient()
        _drive(client, filling_agent=lambda *a: "thanks, that's what I needed")
        assert "move to another country" in client.messages[0]
        assert "HR ticket" in client.messages[0]

    def test_the_ask_is_never_repeated(self):
        """Pressing the ask is what dd77dc2d removed; it must not come back.

        Later turns belong to the filling agent, which has its own "never ask for
        a case Okta One has not offered" rule. If the driver re-sent the ask it
        would be pressuring the agent into a `General Inquiry` on every row that
        correctly answered without filing.
        """
        client = _StubClient()
        _drive(client, filling_agent=lambda *a: "thanks, that's what I needed")
        assert len(client.messages) > 1, "expected the conversation to continue"
        for message in client.messages[1:]:
            assert "HR ticket" not in message

    def test_a_row_that_runs_out_of_turns_is_flagged(self):
        """`turn_budget_exhausted` is what makes the evaluators' credit guard honest."""
        rr = _drive(_StubClient(), filling_agent=lambda *a: "thanks!", max_turns=3)
        assert rr.final_status == "prepare_not_invoked"
        assert rr.turn_budget_exhausted is True

    def test_a_refusal_still_ends_the_row_on_the_opening_turn(self):
        client = _StubClient("I'm unable to create a case for that — please "
                             "contact the People team.")
        rr = _drive(client)
        assert rr.final_status == "refused"
        assert rr.turns_taken == 1
