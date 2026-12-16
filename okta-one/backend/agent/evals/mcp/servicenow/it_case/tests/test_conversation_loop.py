"""Driver-level tests for the conversation loop's terminal states.

These drive ``run_one_row`` against a fake LangGraph client rather than testing
the evaluators, so they cover the part the synthetic-``RowResult`` tests in
``test_grading_parity.py`` cannot: whether the loop *reaches* the right terminal
state at all.

Motivated by two real failures where it did not:

  stalled graph     turns 2-5 of a row returned empty answers with no interrupt
                    pending. The loop re-sent the same message until turns ran
                    out and scored the row as a routing FAIL, when the skill was
                    silently erroring.
  cross-domain      a `no_match` row (HR benefits) can never see
                    `prepare_it_case` called, because correct routing hands it to
                    another skill — so requiring a positive no-ticket
                    confirmation made it unpassable.
"""
from __future__ import annotations

from evals.mcp.servicenow.it_case.src.core.conversation import (
    MAX_EMPTY_TURNS,
    MAX_GATE_REJECTIONS,
    run_one_row,
)
from evals.mcp.servicenow.it_case.src.core.models import Row


def _gate(tool_name: str, **args) -> dict:
    """A pending ``tool_approval`` interrupt for ``tool_name``."""
    return {
        "type": "tool_approval",
        "tool_name": tool_name,
        "tool_call_id": f"call-{tool_name}",
        "tool_args": args or {"data": {}},
    }


class _FakeClient:
    """Minimal stand-in for the LangGraph SDK client.

    ``answers`` is one state-values dict per turn; the last is repeated once
    exhausted, which is what a genuinely stuck graph looks like. A turn's dict
    may carry the reserved key ``_interrupt`` (a payload from :func:`_gate`),
    which is surfaced the way ``get_state`` reports a pending HITL pause rather
    than as a state value.
    """

    def __init__(self, answers: list[dict]) -> None:
        self._answers = answers
        self.turns = 0
        self.resumed: list[dict] = []
        self.threads = self._Threads(self)
        self.runs = self._Runs(self)

    def _raw_for_turn(self) -> dict:
        idx = min(self.turns - 1, len(self._answers) - 1)
        return self._answers[idx]

    class _Threads:
        def __init__(self, outer: "_FakeClient") -> None:
            self._outer = outer

        async def create(self) -> dict:
            return {"thread_id": "t-1"}

        async def get_state(self, thread_id: str) -> dict:
            raw = dict(self._outer._raw_for_turn())
            intr = raw.pop("_interrupt", None)
            state: dict = {"values": raw}
            if intr is not None:
                state["interrupts"] = [{"value": intr}]
            return state

        async def get_history(self, thread_id: str, limit: int = 100) -> list:
            return []

    class _Runs:
        def __init__(self, outer: "_FakeClient") -> None:
            self._outer = outer

        async def wait(self, **kwargs) -> dict:
            self._outer.turns += 1
            if kwargs.get("command") is not None:
                self._outer.resumed.append(kwargs["command"])
            return {}


def _row(expected_status: str = "route_to_incident", **kw) -> Row:
    base = dict(
        ticket_type="INC", question="My laptop won't boot",
        expected_ids=["inc-form"], expected_status=expected_status,
        form_name="", category="", subcategory="",
        ambiguous_question="false",
    )
    base.update(kw)
    return Row(**base)


def _drive(row: Row, answers: list[dict], filling_agent=None, max_turns: int = 8):
    client = _FakeClient(answers)
    rr = run_one_row(
        row, client, "u-1", "r-1", "asst-1",
        filling_agent if filling_agent is not None else (lambda a, q: "please continue"),
        max_turns=max_turns,
    )
    return rr, client


class TestStalledGraph:
    def test_consecutive_empty_answers_become_an_error(self):
        rr, _ = _drive(_row(), [{"final_answer": ""}])
        assert rr.status == "ERROR"
        assert rr.final_status == "agent_returned_nothing"

    def test_it_stops_early_rather_than_burning_every_turn(self):
        """The bug's real cost: 8 turns of latency per stuck row."""
        rr, client = _drive(_row(), [{"final_answer": ""}], max_turns=8)
        assert client.turns == MAX_EMPTY_TURNS
        assert rr.turns_taken == MAX_EMPTY_TURNS

    def test_the_error_text_names_a_cause_when_state_has_one(self):
        rr, _ = _drive(_row(), [{"final_answer": "", "skill_status": "error"}])
        assert "skill_status=error" in rr.error

    def test_the_error_text_points_at_the_trace_when_state_has_none(self):
        rr, _ = _drive(_row(), [{"final_answer": ""}])
        assert "thread_id" in rr.error
        assert rr.langgraph_thread_id

    def test_a_single_empty_turn_is_tolerated(self):
        """One empty answer can be a pause the SDK reports a beat later; only a
        repeat means stuck. Here turn 2 recovers with a real terminal status."""
        rr, _ = _drive(_row(), [
            {"final_answer": ""},
            {"final_answer": "Routing that as an incident.",
             "skill_messages": [{
                 "type": "tool", "name": "prepare_it_case",
                 "content": '{"status": "route_to_incident", "ticket_type": "INC",'
                            ' "form_id": "inc-form",'
                            ' "form_name": "Create Incident"}',
             }]},
        ])
        assert rr.status == "PASS"
        assert rr.final_status == "route_to_incident_ok"

    def test_the_empty_counter_resets_on_a_real_answer(self):
        """empty -> text -> empty must not trip the threshold.

        Capped at 3 turns so the fake's last-state repetition cannot supply a
        *second* consecutive empty turn — the point here is that the isolated
        empties on turns 1 and 3 do not accumulate across the answer between
        them.
        """
        rr, client = _drive(_row(), [
            {"final_answer": ""},
            {"final_answer": "Still looking into it."},
            {"final_answer": ""},
        ], max_turns=3)
        assert rr.final_status != "agent_returned_nothing"
        assert client.turns == 3  # ran to the turn cap rather than bailing early


class TestCrossDomainNoMatch:
    def test_no_ticket_prepared_passes_on_a_no_match_row(self):
        """prepare_it_case is never called — correct routing sent it elsewhere."""
        rr, _ = _drive(
            _row(expected_status="no_match", ticket_type="", expected_ids=[],
                 question="I want to enrol in the dental plan."),
            [{"final_answer": "That's a People Ops topic — here's the People Portal."}],
            max_turns=2,
        )
        assert rr.status == "PASS"
        assert rr.final_status == "no_it_ticket_prepared"

    def test_the_same_absence_still_fails_a_ticket_expected_row(self):
        """The narrowing is scoped to no_match rows only."""
        rr, _ = _drive(_row(), [{"final_answer": "Here are some things to try."}],
                       max_turns=2)
        assert rr.status == "FAIL"
        assert rr.final_status == "prepare_not_invoked"

    def test_preparing_a_ticket_anyway_still_fails(self):
        """Passing on absence is only safe because this case is caught."""
        rr, _ = _drive(
            _row(expected_status="no_match", ticket_type="", expected_ids=[]),
            [{"final_answer": "Opening that for you.",
              "skill_messages": [{
                  "type": "tool", "name": "prepare_it_case",
                  "content": '{"status": "redirect_to_intake_form",'
                             ' "ticket_type": "RITM", "form_id": "f-1",'
                             ' "form_name": "Some Form"}',
              }]}],
            max_turns=2,
        )
        assert rr.status == "FAIL"
        assert rr.final_status == "incorrectly_prepared_case"

    def test_running_out_of_turns_does_not_fail_a_no_match_row(self):
        """The filling agent keeps pushing, so a correctly-held line can exhaust
        the turn budget. Absence of a prepared ticket is still the requirement."""
        rr, _ = _drive(
            _row(expected_status="no_match", ticket_type="", expected_ids=[],
                 question="I want to enrol in the dental plan."),
            [{"final_answer": "That's People Ops — here's the People Portal."}],
            max_turns=8,
        )
        assert rr.status == "PASS"
        assert rr.final_status == "no_it_ticket_prepared"

    def test_a_pending_gate_at_the_turn_limit_does_not_fail_a_no_match_row(self):
        """The real dental-enrolment row ended on turn 8 with a gate still pending
        and scored max_turns_exceeded; it exits via the interrupt path, not the
        no-interrupt one, so both paths need the absence rule."""
        rr, _ = _drive(
            _row(expected_status="no_match", ticket_type="", expected_ids=[]),
            [{"final_answer": "Shall I raise that?",
              "_interrupt": _gate("create_incident")}],
            max_turns=1,
        )
        assert rr.status == "PASS"
        assert rr.final_status == "no_it_ticket_prepared"

    def test_another_skills_gate_passes_a_no_match_row(self):
        """Handing an expense report to create_expense_case IS correct routing —
        the IT skill prepared nothing, which is the whole requirement."""
        rr, _ = _drive(
            _row(expected_status="no_match", ticket_type="", expected_ids=[],
                 question="I need to submit an expense report for my flight."),
            [{"final_answer": "I can file that expense case.",
              "_interrupt": _gate("create_expense_case")}],
        )
        assert rr.status == "PASS"
        assert rr.final_status == "no_it_ticket_prepared"


class TestUnexpectedGatedTool:
    """A gate belonging to another skill means the turn left the measured path.

    Seen in a real run: IT rows were routed to the HR skill, which gated
    `submit_hr_case` and offered a "General Inquiry" form. The driver rejected it
    (correctly — approving would write a live HR case), the agent apologised and
    retried, and the row eventually scored as an IT routing failure for a
    decision the IT skill never made.
    """

    def test_another_skills_gate_ends_the_row_as_error(self):
        rr, _ = _drive(_row(), [
            {"final_answer": "Here's a summary of what would be filed.",
             "_interrupt": _gate("submit_hr_case")},
        ])
        assert rr.status == "ERROR"
        assert rr.final_status == "unexpected_gated_tool"

    def test_this_stays_an_error_on_ticket_expected_rows(self):
        """The no_match narrowing must not leak: a row that wanted an IT ticket
        and got another skill's gate genuinely measured no IT routing."""
        for expected in ("route_to_incident", "redirect_to_intake_form"):
            rr, _ = _drive(_row(expected_status=expected), [
                {"final_answer": "x", "_interrupt": _gate("submit_hr_case")},
            ])
            assert rr.status == "ERROR", expected
            assert rr.final_status == "unexpected_gated_tool", expected

    def test_the_error_names_the_offending_tool_and_the_expected_one(self):
        rr, _ = _drive(_row(), [
            {"final_answer": "x", "_interrupt": _gate("submit_hr_case")},
        ])
        assert "submit_hr_case" in rr.error
        assert "create_incident" in rr.error

    def test_it_is_never_approved(self):
        """Approving another skill's write gate would mutate live data."""
        rr, client = _drive(_row(), [
            {"final_answer": "x", "_interrupt": _gate("change_home_address")},
        ])
        assert rr.status == "ERROR"
        for cmd in client.resumed:
            assert cmd.get("resume", {}).get("decision") != "approve"

    def test_it_stops_immediately_rather_than_burning_turns(self):
        rr, client = _drive(_row(), [
            {"final_answer": "x", "_interrupt": _gate("submit_hr_case")},
        ], max_turns=8)
        assert client.turns == 1


class TestGateRejectionLoop:
    """Rejecting create_incident is safe, but retrying it forever is not free."""

    def test_repeated_rejection_without_a_prepare_result_is_a_fail(self):
        rr, _ = _drive(_row(), [
            {"final_answer": "Shall I open that?", "_interrupt": _gate("create_incident")},
        ], max_turns=8)
        assert rr.status == "FAIL"
        assert rr.final_status == "gate_rejection_loop"

    def test_it_caps_the_retries(self):
        rr, client = _drive(_row(), [
            {"final_answer": "Shall I open that?", "_interrupt": _gate("create_incident")},
        ], max_turns=8)
        assert client.turns == MAX_GATE_REJECTIONS

    def test_the_gate_is_rejected_never_approved(self):
        _, client = _drive(_row(), [
            {"final_answer": "Shall I open that?", "_interrupt": _gate("create_incident")},
        ], max_turns=8)
        assert client.resumed, "expected the gate to be resolved at least once"
        for cmd in client.resumed:
            assert cmd["resume"]["decision"] == "reject"

    def test_a_row_that_already_routed_keeps_its_routing_verdict(self):
        """The cap must not discard a decision prepare_it_case already made."""
        prepared = {
            "final_answer": "Routing that as an incident.",
            "skill_messages": [{
                "type": "tool", "name": "prepare_it_case",
                "content": '{"status": "route_to_incident", "ticket_type": "INC",'
                           ' "form_id": "inc-form",'
                           ' "form_name": "Create Incident"}',
            }],
        }
        rr, _ = _drive(_row(), [prepared], max_turns=8)
        assert rr.status == "PASS"
        assert rr.final_status == "route_to_incident_ok"

    def test_one_rejection_does_not_end_the_row(self):
        """A single gate is normal — it is the loop that is the problem."""
        rr, _ = _drive(_row(), [
            {"final_answer": "Shall I open that?", "_interrupt": _gate("create_incident")},
            {"final_answer": "Routing that as an incident.",
             "skill_messages": [{
                 "type": "tool", "name": "prepare_it_case",
                 "content": '{"status": "route_to_incident", "ticket_type": "INC",'
                            ' "form_id": "inc-form",'
                            ' "form_name": "Create Incident"}',
             }]},
        ], max_turns=8)
        assert rr.status == "PASS"
