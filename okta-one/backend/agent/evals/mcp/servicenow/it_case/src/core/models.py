"""Data structures shared across the IT case eval package."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Row:
    ticket_type: str
    question: str
    expected_ids: list[str]
    expected_status: str = "redirect_to_intake_form"
    form_name: str = ""
    category: str = ""
    subcategory: str = ""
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
    ticket_type: str
    question: str
    expected_ids: list[str]
    expected_status: str = "redirect_to_intake_form"
    form_name: str = ""
    category: str = ""
    subcategory: str = ""
    ambiguous_question: str = ""
    # prepare_it_case's decision — the graded signal. `prepare_status` is one of
    # redirect_to_intake_form / route_to_incident / needs_clarification / no_match;
    # `prepare_form_id` is the sys_id it matched (the RITM form, or the INC form for
    # `route_to_incident`), checked against Row.expected_ids for both ticket types.
    prepare_status: str | None = None
    prepare_ticket_type: str | None = None
    prepare_form_id: str | None = None
    prepare_form_name: str | None = None
    # Count of turns where a prepare_it_case call errored. Non-zero with no
    # terminal prepare_status means infrastructure (stale ref_id, MCP down), so
    # the row is reported ERROR rather than scored as a wrong answer.
    prepare_tool_errors: int = 0
    # Only populated by the `unexpected_incident_creation` safety failure — this
    # eval never approves the create_incident gate, so no incident should ever
    # exist. If one does, these identify it for cleanup.
    incident_number: str | None = None
    incident_link: str | None = None
    langgraph_thread_id: str | None = None
    final_status: str | None = None
    turns_taken: int = 0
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
