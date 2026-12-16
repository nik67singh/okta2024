"""A `needs_clarification` turn is answered by the dataset, not by a second LLM.

``prepare_hr_case`` is itself an LLM. While a Bedrock stand-in employee answered the
clarification turns, a wrong form was unattributable — the router may have mis-described
its options, or the stand-in may have mis-read them — and the two evals disagreed about
the same row. The oracle makes the user side ground truth, matching
``evals/hr_case/src/runner.py`` in servicenow-mcp.

These tests pin the two halves: the pick itself (which must mirror the tool-level rule,
``options[0]`` fallback included), and that the driver sends the picked form's name rather
than calling the filling agent.

Run: ``./.venv/bin/pytest evals/mcp/servicenow/hr_case/tests/test_clarification_oracle.py``
"""
from __future__ import annotations

import json

from evals.mcp.servicenow.hr_case.src.core.clarification_oracle import (
    PICK_EXPECTED,
    PICK_FIRST,
    choose_option,
    expected_form_ids,
)
from evals.mcp.servicenow.hr_case.src.core.conversation import run_one_row
from evals.mcp.servicenow.hr_case.src.core.grading import extract_prepare_options
from evals.mcp.servicenow.src.core.hitl import resume_command_for_interrupt
from evals.mcp.servicenow.hr_case.src.core.models import Row

# Deliberately ordered so the expected form is NOT first: a fallback that quietly
# returned options[0] would still look correct if it were.
_OPTIONS = [
    {"form_id": "form-relocation", "form_name": "Onboarding Relocation"},
    {"form_id": "form-onboarding", "form_name": "Onboarding Inquiry"},
]


def _row(**kwargs) -> Row:
    base = dict(
        snow_form_exists="TRUE",
        question="My start date moved and I need to sort out onboarding.",
        expected_ids=["form-onboarding"],
    )
    base.update(kwargs)
    return Row(**base)


# ── The pick ─────────────────────────────────────────────────────────────────
def test_expected_form_on_the_menu_is_picked_regardless_of_its_position():
    option, action = choose_option(_row(), _OPTIONS)
    assert option["form_id"] == "form-onboarding"
    assert action == PICK_EXPECTED


def test_expected_form_absent_falls_back_to_the_first_option():
    """Mirrors the tool-level eval's `next(..., out.options[0])`.

    The action label is what separates this from a real match, so a row that only
    passed because options[0] happened to be right stays visible in the trace.
    """
    option, action = choose_option(_row(expected_ids=["form-not-offered"]), _OPTIONS)
    assert option["form_id"] == "form-relocation"
    assert action == PICK_FIRST


def test_people_portal_rows_take_their_expected_form_from_original_id():
    """These rows have empty expected_ids because no ticket is created."""
    row = _row(
        expected_ids=[], expected_status="redirect_to_people_portal",
        original_id="form-onboarding",
    )
    assert expected_form_ids(row) == {"form-onboarding"}
    option, action = choose_option(row, _OPTIONS)
    assert option["form_id"] == "form-onboarding"
    assert action == PICK_EXPECTED


def test_no_options_means_nothing_to_choose():
    assert choose_option(_row(), []) is None


# ── Reading the options off the tool's own payload ───────────────────────────
def _state_with_options(options) -> dict:
    return {"skill_messages": [{
        "type": "tool", "name": "prepare_hr_case",
        "content": json.dumps({"status": "needs_clarification", "options": options}),
    }]}


def test_options_come_from_the_tool_payload_not_the_agent_prose():
    assert extract_prepare_options(_state_with_options(_OPTIONS)) == _OPTIONS


def test_malformed_or_missing_options_degrade_to_empty():
    assert extract_prepare_options(_state_with_options("not-a-list")) == []
    assert extract_prepare_options({}) == []
    # An entry without a form_id can't be answered with, so it is dropped.
    assert extract_prepare_options(_state_with_options([{"form_name": "No id"}])) == []


# ── The interrupt path ───────────────────────────────────────────────────────
def test_oracle_answer_resolves_an_ask_user_pause_without_the_filling_agent():
    def _never(*args, **kwargs):  # noqa: ANN002, ANN003, ARG001
        raise AssertionError("filling agent must not be consulted for a form choice")

    cmd, _, out = resume_command_for_interrupt(
        {"type": "ask_user", "tool_call_id": "call-1", "question": "Which one?"},
        _never, "q", "last answer", oracle_answer="Onboarding Inquiry",
    )
    assert cmd == {"resume": {"answer": "Onboarding Inquiry", "tool_call_id": "call-1"}}
    assert out == "Onboarding Inquiry"


def test_submit_gate_is_still_rejected_even_with_an_oracle_answer():
    cmd, _, _ = resume_command_for_interrupt(
        {"type": "tool_approval", "tool_name": "submit_hr_case", "tool_call_id": "call-2"},
        None, "q", "last", oracle_answer="Onboarding Inquiry",
    )
    assert cmd == {"resume": {"decision": "reject", "tool_call_id": "call-2"}}


# ── The driver, end to end over a stub LangGraph client ──────────────────────
class _StubClient:
    """Asks for clarification on turn 1, then reports ready_to_submit on turn 2.

    Records the human messages it receives so the test can assert the oracle's
    answer — not a filling-agent invention — is what got sent back.
    """

    def __init__(self) -> None:
        self.turn = 0
        self.human_messages: list[str] = []
        client = self

        class _Runs:
            async def wait(self, *, thread_id, assistant_id, **kwargs):  # noqa: ANN001, ANN202, ARG002
                payload = kwargs.get("input") or {}
                for msg in payload.get("messages") or []:
                    client.human_messages.append(msg.get("content", ""))
                client.turn += 1
                return {}

        class _Threads:
            async def create(self):  # noqa: ANN202
                return {"thread_id": "thread-1"}

            async def get_state(self, thread_id):  # noqa: ANN001, ANN202, ARG002
                if client.turn == 1:
                    tool_payload = {"status": "needs_clarification", "options": _OPTIONS,
                                    "clarifying_question": "Which of these?"}
                    answer = "Are you asking about relocation or general onboarding?"
                else:
                    tool_payload = {"status": "ready_to_submit",
                                    "form_id": "form-onboarding",
                                    "form_name": "Onboarding Inquiry"}
                    answer = "I can prepare that for you."
                return {"values": {
                    "final_answer": answer,
                    "skill_messages": [{"type": "tool", "name": "prepare_hr_case",
                                        "content": json.dumps(tool_payload)}],
                }}

            async def get_history(self, thread_id, limit=100):  # noqa: ANN001, ANN202, ARG002
                return []

        self.runs = _Runs()
        self.threads = _Threads()


class _ReMatchClient:
    """Matches one form on turn 1, then a different one on turn 2.

    Reproduces the shape that produced a mismatched name/id pair: the row ends on
    the second form, so both reported fields must describe that form.
    """

    def __init__(self) -> None:
        self.turn = 0
        client = self

        class _Runs:
            async def wait(self, *, thread_id, assistant_id, **kwargs):  # noqa: ANN001, ANN202, ARG002
                client.turn += 1
                return {}

        class _Threads:
            async def create(self):  # noqa: ANN202
                return {"thread_id": "thread-1"}

            async def get_state(self, thread_id):  # noqa: ANN001, ANN202, ARG002
                if client.turn == 1:
                    payload = {"status": "needs_info", "form_id": "form-first",
                               "form_name": "First Form",
                               "missing_fields": [{"name": "when"}]}
                    answer = "Which date works?"
                else:
                    payload = {"status": "ready_to_submit", "form_id": "form-second",
                               "form_name": "Second Form"}
                    answer = "Ready to file."
                return {"values": {
                    "final_answer": answer,
                    "skill_messages": [{"type": "tool", "name": "prepare_hr_case",
                                        "content": json.dumps(payload)}],
                }}

            async def get_history(self, thread_id, limit=100):  # noqa: ANN001, ANN202, ARG002
                return []

        self.runs = _Runs()
        self.threads = _Threads()


def test_form_name_and_id_always_describe_the_same_result():
    """The id was overwritten each turn while the name kept only its first value.

    Grading reads the id, so a row that re-matched mid-conversation reported the
    earlier name against the later id — in 7ee062d8 that surfaced as
    "Recruiting Coordination" paired with the General Inquiry id and scored
    wrong_category, which reads as a routing miss rather than a harness bug.
    """
    rr = run_one_row(_row(expected_ids=["form-second"]), _ReMatchClient(),
                     "00u-user", "ref-abc", "okta-one-orchestrator",
                     lambda answer, question: "today", 4)

    assert rr.prepare_form_id == "form-second"
    assert rr.prepare_form_name == "Second Form"
    assert rr.status == "PASS"


def test_driver_answers_a_clarification_with_the_expected_form_name():
    def _never(*args, **kwargs):  # noqa: ANN002, ANN003, ARG001
        raise AssertionError("filling agent must not be consulted for a form choice")

    client = _StubClient()
    rr = run_one_row(_row(), client, "00u-user", "ref-abc", "okta-one-orchestrator",
                     _never, 4)

    assert "Onboarding Inquiry" in client.human_messages[1:]
    assert rr.status == "PASS"
    assert rr.prepare_form_id == "form-onboarding"

    picks = [t.state_snapshot.get("clarification_pick") for t in rr.trace
             if t.state_snapshot.get("clarification_pick")]
    assert picks and picks[0]["action"] == PICK_EXPECTED
    assert picks[0]["selected_form_name"] == "Onboarding Inquiry"
