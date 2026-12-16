"""IT-case binding of the shared per-row execution mechanism.

``build_client_factory``/``build_ref_id_holder`` are re-exported unchanged from
``evals.mcp.servicenow.src.core.execution``; ``run_one_row_with_retry`` here
binds that shared retry wrapper to IT's own conversation driver
(``core.conversation.run_one_row``) and its ``RowResult`` error constructor.
"""
from __future__ import annotations

from evals.mcp.servicenow.src.core.execution import (
    build_client_factory,
    build_ref_id_holder,
)
from evals.mcp.servicenow.src.core.execution import (
    run_one_row_with_retry as _shared_run_one_row_with_retry,
)
from evals.mcp.servicenow.it_case.src.core.conversation import run_one_row
from evals.mcp.servicenow.it_case.src.core.models import Row, RowResult

__all__ = ["build_client_factory", "build_ref_id_holder", "run_one_row_with_retry"]


def _make_error_result(row: Row, error_text: str) -> RowResult:
    return RowResult(
        ticket_type=row.ticket_type,
        question=row.question,
        expected_ids=row.expected_ids,
        expected_status=row.expected_status,
        form_name=row.form_name,
        category=row.category,
        subcategory=row.subcategory,
        ambiguous_question=row.ambiguous_question,
        status="ERROR",
        error=error_text,
    )


def run_one_row_with_retry(
    row: Row,
    get_client_fn,
    user_id: str,
    ref_id: str,
    assistant_id: str,
    filling_agent,
    max_turns: int,
    ensure_auth_token_fn=None,
    max_retries: int = 1,
    claim_judge=None,
    refusal_judge=None,
    user_meta: dict | None = None,
) -> RowResult:
    return _shared_run_one_row_with_retry(
        row, get_client_fn, user_id, ref_id, assistant_id, filling_agent, max_turns,
        run_one_row_fn=run_one_row,
        make_error_result=_make_error_result,
        ensure_auth_token_fn=ensure_auth_token_fn,
        max_retries=max_retries,
        claim_judge=claim_judge,
        refusal_judge=refusal_judge,
        user_meta=user_meta,
    )
