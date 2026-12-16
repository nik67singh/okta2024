"""Data structures shared across the HR case e2e eval package."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Row:
    snow_form_exists: str
    question: str
    expected_ids: list[str]
    expected_status: str = "matched"
    form_name: str = ""
    original_id: str = ""
    original_form_name: str = ""
    ambiguous_question: str = ""


@dataclass
class TurnLog:
    turn: int
    human_message: str
    agent_answer: str
    state_snapshot: dict
    filling_agent_input: str | None = None
    filling_agent_output: str | None = None


@dataclass
class RowResult:
    snow_form_exists: str
    question: str
    expected_ids: list[str]
    expected_status: str = "matched"
    form_name: str = ""
    original_id: str = ""
    original_form_name: str = ""
    ambiguous_question: str = ""
    # prepare_hr_case's decision — the graded signal. `prepare_status` is one of
    # ready_to_submit / needs_info / needs_clarification / no_match /
    # redirect_to_people_portal; `prepare_form_id` is the ServiceNow form sys_id it
    # matched, checked against Row.expected_ids.
    prepare_status: str | None = None
    prepare_form_id: str | None = None
    prepare_form_name: str | None = None
    # Count of turns where a prepare_hr_case call errored. Non-zero with no
    # terminal prepare_status means infrastructure (stale ref_id, MCP down), so
    # the row is reported ERROR rather than scored as a wrong answer.
    prepare_tool_errors: int = 0
    # Only populated by the `unexpected_submission` safety failure — this eval
    # never approves the submit_hr_case gate, so no ticket should ever exist. If
    # one does, these identify it for cleanup.
    case_number: str | None = None
    case_link: str | None = None
    langgraph_thread_id: str | None = None
    final_status: str | None = None
    turns_taken: int = 0
    # Set when the conversation stopped on `max_turns` rather than resolving.
    turn_budget_exhausted: bool = False
    latency_ms: int | None = None
    status: str = "PASS"
    error: str = ""
    warning: str = ""
    trace: list[TurnLog] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.status == "PASS"


@dataclass
class Summary:
    rows: list[RowResult] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.rows)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.rows if r.status == "PASS")

    @property
    def warned(self) -> int:
        return sum(1 for r in self.rows if r.status == "WARN")

    @property
    def failed(self) -> int:
        return sum(1 for r in self.rows if r.status == "FAIL")

    @property
    def errored(self) -> int:
        return sum(1 for r in self.rows if r.status == "ERROR")
