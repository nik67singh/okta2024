"""Oracle that answers a `needs_clarification` turn from the dataset's expected form.

The tool under test is an LLM. Putting a second LLM on the employee's side of a
clarification turn makes a failure unattributable — a wrong form could be the router
mis-describing its options or the stand-in employee mis-reading them. The oracle removes
that ambiguity: the user side is ground truth, so a failure is the router's.

Mirrors `evals/hr_case/src/runner.py` in servicenow-mcp (the tool-level eval) so the two
report the same number for the same row: pick the offered option whose `form_id` is
expected, else fall back to the first option.

Only form-choice turns are oracled. `needs_info` field values have no ground truth in the
dataset, so those stay with the filling agent.
"""
from __future__ import annotations

from evals.mcp.servicenow.hr_case.src.core.models import Row

# Matches the tool-level labels so traces from both evals read the same.
PICK_EXPECTED = "pick_expected_match"
PICK_FIRST = "pick_first_option"


def expected_form_ids(row: Row) -> set[str]:
    """The form ids that count as correct for this row.

    `redirect_to_people_portal` rows carry empty `expected_ids` (no ticket is created),
    so their expected form lives in `original_id`.
    """
    ids = {i for i in (row.expected_ids or []) if i}
    if row.expected_status == "redirect_to_people_portal" and row.original_id:
        ids.add(row.original_id)
    return ids


def choose_option(row: Row, options: list[dict]) -> tuple[dict, str] | None:
    """Return (chosen_option, action_label), or None when there is nothing to choose.

    `action_label` records whether the expected form was actually on the menu, which is
    the difference between the router asking a fair question and asking an unanswerable
    one.
    """
    if not options:
        return None
    expected = expected_form_ids(row)
    for option in options:
        if option.get("form_id") in expected:
            return option, PICK_EXPECTED
    return options[0], PICK_FIRST
