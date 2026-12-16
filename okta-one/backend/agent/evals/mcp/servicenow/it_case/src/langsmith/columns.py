"""Diagnostic columns for the LangSmith experiment table.

``final_status`` and the two form-name columns are already in every row's outputs, but in the LangSmith UI they are
buried inside the single **Outputs** cell. This module publishes them as their
own feedback keys, in this order:

    it_case_final_status                the row's verdict
    it_case_expected_form_name           the form (RITM or INC) the dataset says it should have matched
    it_case_output_form_name             the form (RITM or INC) prepare_it_case actually matched

Keys are namespaced with an ``it_case_`` prefix rather than the bare
``final_status``/``expected_form_name``/etc. HR-case uses: a LangSmith
feedback key's type (``freeform`` here) is fixed org-wide on first use, and a
bare ``final_status`` key can already exist under a different config from an
unrelated suite — reusing it produces a 400 "feedback config mismatch" on
every row. Namespacing keeps this suite's columns from colliding with
anything else in the tenant.

The form-name pair sits side by side on purpose: expected vs. actual is the
whole diagnosis of a ``wrong_category`` row, for RITM and INC rows alike.

They are *reporters*, not evaluators: ``score=None`` always, so they never enter
the score table and cannot move the threshold gate. ``feedback_config={"type":
"freeform"}`` tells LangSmith the key holds a string rather than a number.
"""
from __future__ import annotations

from typing import Callable

from langsmith.evaluation import EvaluationResult
from langsmith.evaluation.evaluator import FeedbackConfig
from langsmith.schemas import Example, Run

from evals.mcp.servicenow.it_case.src.langsmith.evaluators import FORM_STATUSES

__all__ = [
    "FINAL_STATUS_KEY", "EXPECTED_FORM_NAME_KEY", "OUTPUT_FORM_NAME_KEY",
    "COLUMN_KEYS", "FREEFORM", "column_results", "final_status_column",
    "expected_form_name_column", "output_form_name_column",
    "COLUMN_REPORTERS",
]

FINAL_STATUS_KEY = "it_case_final_status"
EXPECTED_FORM_NAME_KEY = "it_case_expected_form_name"
OUTPUT_FORM_NAME_KEY = "it_case_output_form_name"
# Emission order: verdict first, then expected vs. actual form side by side.
COLUMN_KEYS: tuple[str, ...] = (
    FINAL_STATUS_KEY, EXPECTED_FORM_NAME_KEY, OUTPUT_FORM_NAME_KEY,
)

FREEFORM: FeedbackConfig = {"type": "freeform"}

# Placeholders. A blank cell reads as "the eval forgot to fill this in"; these
# say which no-value case a row is actually in.
UNKNOWN_STATUS = "(unknown)"
AGENT_ERROR_STATUS = "agent_error"
NO_FORM = "(no form matched)"
NO_TICKET_EXPECTED = "(no ticket expected)"
NO_EXPECTED_FORM = "(no expected form)"
NO_FORM_EXPECTED = "(no form expected)"


def _prepare_note(outputs: dict) -> str:
    """``prepare_it_case → status (form_id=…)``, or a clear absence marker."""
    status = outputs.get("prepare_status")
    if not status:
        return "prepare_it_case never returned a readable result"
    form_id = outputs.get("prepare_form_id")
    return f"prepare_it_case → {status}" + (f" (form_id={form_id})" if form_id else "")


def _final_status_result(outputs: dict) -> EvaluationResult:
    """The row's grading verdict as a label, with the expectation it was judged against."""
    status = outputs.get("final_status")
    if not status:
        status = AGENT_ERROR_STATUS if outputs.get("_agent_error") else UNKNOWN_STATUS

    expected = outputs.get("expected_status") or "?"
    row_status = outputs.get("row_status") or "?"
    return EvaluationResult(
        key=FINAL_STATUS_KEY,
        score=None,
        value=str(status),
        comment=f"{row_status} — expected {expected}; {_prepare_note(outputs)}.",
        feedback_config=FREEFORM,
    )


def _expected_form_name_result(outputs: dict) -> EvaluationResult:
    """The form (RITM or INC) the dataset says the row should have matched."""
    expected_status = outputs.get("expected_status") or "redirect_to_intake_form"
    if expected_status not in FORM_STATUSES:
        value = NO_FORM_EXPECTED
    else:
        name = outputs.get("form_name")
        expected_ids = outputs.get("expected_ids") or []
        if name:
            value = str(name)
        elif expected_ids:
            value = f"(unnamed form {', '.join(str(i) for i in expected_ids)})"
        else:
            value = NO_EXPECTED_FORM

    return EvaluationResult(
        key=EXPECTED_FORM_NAME_KEY,
        score=None,
        value=value,
        comment=f"expected {expected_status}.",
        feedback_config=FREEFORM,
    )


def _output_form_name_result(outputs: dict) -> EvaluationResult:
    """The form (RITM or INC) ``prepare_it_case`` matched, vs. the expected one."""
    name = outputs.get("prepare_form_name")
    form_id = outputs.get("prepare_form_id")
    prepare_status = outputs.get("prepare_status")

    if prepare_status and prepare_status not in FORM_STATUSES:
        value = NO_FORM
    elif name:
        value = str(name)
    elif form_id:
        value = f"(unnamed form {form_id})"
    else:
        value = NO_FORM

    return EvaluationResult(
        key=OUTPUT_FORM_NAME_KEY,
        score=None,
        value=value,
        comment=f"matched form_id={form_id or 'none'}.",
        feedback_config=FREEFORM,
    )


def column_results(outputs: dict | None) -> list[EvaluationResult]:
    """Every column value for one row's outputs, in :data:`COLUMN_KEYS` order."""
    outputs = outputs or {}
    return [
        _final_status_result(outputs),
        _expected_form_name_result(outputs),
        _output_form_name_result(outputs),
    ]


# ── Live path: reporters handed to ``aevaluate`` ──────────────────────────────
def final_status_column(run: Run, example: Example) -> EvaluationResult:
    return _final_status_result(run.outputs or {})


def expected_form_name_column(run: Run, example: Example) -> EvaluationResult:
    return _expected_form_name_result(run.outputs or {})


def output_form_name_column(run: Run, example: Example) -> EvaluationResult:
    return _output_form_name_result(run.outputs or {})


COLUMN_REPORTERS: tuple[Callable, ...] = (
    final_status_column, expected_form_name_column, output_form_name_column,
)
