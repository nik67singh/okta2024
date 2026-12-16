"""Diagnostic columns for the LangSmith experiment table.

``final_status``, ``prepare_form_name`` and the dataset's own ``form_name`` are
already in every row's outputs, but in the LangSmith UI they are buried inside the
single **Outputs** cell — you have to expand a row to read them, which makes
scanning 150 rows for "which ones went wrong, and what form did they pick" slow.

LangSmith renders **one column per feedback key**, right after Outputs. So this
module publishes those fields as their own feedback keys, in this order:

    final_status         prepare_ready_ok / wrong_category / correctly_redirected / …
    expected_form_name   the form the dataset says it should have matched
    output_form_name     the form prepare_hr_case actually matched

The two form columns sit side by side on purpose: expected vs. actual is the whole
diagnosis for a ``wrong_category`` row. (Emission order is fixed here; the table's
own column order is a per-user UI setting — drag them in the column selector.)

They are *reporters*, not evaluators: ``score=None`` always, so they never enter
the score table (``runner._aggregate`` drops ``None`` scores) and cannot move the
threshold gate. ``feedback_config={"type": "freeform"}`` tells LangSmith the
key holds a string rather than a number, so it renders the value instead of
looking for a mean. (Not ``categorical``: the API rejects that without an
enumerated ``categories`` list, and form names are open-ended.)

One source of truth
───────────────────
:func:`column_results` derives all three values from a row's outputs dict.
:data:`COLUMN_REPORTERS` wraps it for ``aevaluate``, and ``suite
.with_column_reporters`` bolts those onto the graded suite, so every new
experiment gets the columns without ``--evaluators`` being able to filter them
away. Backfilling the columns onto an experiment that ran *before* they existed is
a one-off: read its rows and post ``column_results`` as feedback on each.
"""
from __future__ import annotations

from typing import Callable

from langsmith.evaluation import EvaluationResult
from langsmith.evaluation.evaluator import FeedbackConfig
from langsmith.schemas import Example, Run

from evals.mcp.servicenow.hr_case.src.langsmith.evaluators import NO_TICKET_STATUSES

__all__ = [
    "FINAL_STATUS_KEY", "EXPECTED_FORM_NAME_KEY", "OUTPUT_FORM_NAME_KEY",
    "COLUMN_KEYS", "FREEFORM", "column_results", "final_status_column",
    "expected_form_name_column", "output_form_name_column", "COLUMN_REPORTERS",
]

FINAL_STATUS_KEY = "final_status"
EXPECTED_FORM_NAME_KEY = "expected_form_name"
OUTPUT_FORM_NAME_KEY = "output_form_name"
# Emission order: verdict first, then expected vs. actual form side by side.
COLUMN_KEYS: tuple[str, ...] = (
    FINAL_STATUS_KEY, EXPECTED_FORM_NAME_KEY, OUTPUT_FORM_NAME_KEY,
)

# A string, not a number: without this LangSmith treats a new feedback key as
# continuous and has no numeric score to show. ``categorical`` would fit
# final_status but the API demands an enumerated ``categories`` list, which the
# open-ended form-name column cannot supply — so both use freeform, one config.
FREEFORM: FeedbackConfig = {"type": "freeform"}

# Placeholders. A blank cell reads as "the eval forgot to fill this in"; these
# say which no-value case a row is actually in.
UNKNOWN_STATUS = "(unknown)"
AGENT_ERROR_STATUS = "agent_error"
NO_FORM = "(no form matched)"
NO_TICKET_EXPECTED = "(no ticket expected)"
NO_EXPECTED_FORM = "(no expected form)"


def _prepare_note(outputs: dict) -> str:
    """``prepare_hr_case → status (form_id=…)``, or a clear absence marker."""
    status = outputs.get("prepare_status")
    if not status:
        return "prepare_hr_case never returned a readable result"
    form_id = outputs.get("prepare_form_id")
    return f"prepare_hr_case → {status}" + (f" (form_id={form_id})" if form_id else "")


def _final_status_result(outputs: dict) -> EvaluationResult:
    """The row's grading verdict as a label, with the expectation it was judged against.

    Distinguishes "no status because the infrastructure broke" (``agent_error``)
    from "no status for an unaccounted reason" (``(unknown)``) — the first is
    re-runnable with ``--rerun-experiment``, the second is a bug in the driver.
    """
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
    """The form the dataset says the row should have matched — the ground truth.

    This is the row's ``form_name``, the twin of ``output_form_name``: reading the
    two side by side is the whole diagnosis of a ``wrong_category`` row. Rows that
    expect no ticket at all carry no form, and say so rather than looking like
    missing ground truth.
    """
    name = outputs.get("form_name")
    expected_ids = outputs.get("expected_ids") or []
    expected_status = outputs.get("expected_status") or "matched"

    if name:
        value = str(name)
    elif expected_status in NO_TICKET_STATUSES:
        # no_match / redirect_to_people_portal: correct behaviour is no form.
        value = NO_TICKET_EXPECTED
    elif expected_ids:
        # Ticket expected and ids are known, but the dataset carries no name.
        value = f"(unnamed form {', '.join(str(i) for i in expected_ids)})"
    else:
        # Ticket expected with no ground truth at all — a dataset gap.
        value = NO_EXPECTED_FORM

    return EvaluationResult(
        key=EXPECTED_FORM_NAME_KEY,
        score=None,
        value=value,
        comment=f"expected {expected_status}; expected_ids="
                f"{', '.join(str(i) for i in expected_ids) or 'none'}.",
        feedback_config=FREEFORM,
    )


def _output_form_name_result(outputs: dict) -> EvaluationResult:
    """The form ``prepare_hr_case`` matched, as a label, vs. the expected one.

    Named ``output_form_name`` rather than ``prepare_form_name`` so it pairs with
    ``expected_form_name`` and cannot be misread as the dataset's ``form_name``,
    which is the expectation, not the result.
    """
    name = outputs.get("prepare_form_name")
    form_id = outputs.get("prepare_form_id")

    if name:
        value = str(name)
    elif form_id:
        # Reached a form but its name was unreadable — the id is still a lead.
        value = f"(unnamed form {form_id})"
    else:
        value = NO_FORM

    expected_ids = outputs.get("expected_ids") or []
    expected_name = outputs.get("form_name") or "unnamed form"
    return EvaluationResult(
        key=OUTPUT_FORM_NAME_KEY,
        score=None,
        value=value,
        comment=f"matched form_id={form_id or 'none'}; expected "
                f"{', '.join(str(i) for i in expected_ids) or 'no ids'} ({expected_name}).",
        feedback_config=FREEFORM,
    )


def column_results(outputs: dict | None) -> list[EvaluationResult]:
    """Every column value for one row's outputs, in :data:`COLUMN_KEYS` order.

    The single source of truth for both the live reporters below and any one-off
    backfill onto an older experiment.
    """
    outputs = outputs or {}
    return [
        _final_status_result(outputs),
        _expected_form_name_result(outputs),
        _output_form_name_result(outputs),
    ]


# ── Live path: reporters handed to ``aevaluate`` ──────────────────────────────
def final_status_column(run: Run, example: Example) -> EvaluationResult:
    """Publish ``final_status`` as its own experiment column (not scored)."""
    return _final_status_result(run.outputs or {})


def expected_form_name_column(run: Run, example: Example) -> EvaluationResult:
    """Publish the dataset's expected form name as its own column (not scored)."""
    return _expected_form_name_result(run.outputs or {})


def output_form_name_column(run: Run, example: Example) -> EvaluationResult:
    """Publish the matched form name as its own experiment column (not scored)."""
    return _output_form_name_result(run.outputs or {})


COLUMN_REPORTERS: tuple[Callable, ...] = (
    final_status_column, expected_form_name_column, output_form_name_column,
)
