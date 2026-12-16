from __future__ import annotations

from datetime import date, timedelta

import structlog
from fastmcp import FastMCP
from pydantic import BaseModel, Field, model_validator

from app.auth.context import resolve_caller
from app.services import WorkdayClient
from app.soap import GetExpenseReports
from app.tools._errors import ToolErrorResponse, handle_tool_errors

logger = structlog.get_logger(__name__)


def _default_from_date() -> date:
    return date.today() - timedelta(days=90)


# ── Pydantic models ───────────────────────────────────────────────────────

class GetExpenseStatusParams(BaseModel):
    """Inputs for `get_expense_status`
    (Workday Resource_Management → Get_Expense_Reports).

    Read-only lookup. Returns the authenticated worker's expense
    reports filed within `[from_date, to_date]`. The worker is always
    derived from the inbound Okta JWT — this tool cannot read another
    worker's expense reports.
    """

    from_date: date = Field(
        default_factory=_default_from_date,
        description=(
            "Start of the report-date window (inclusive). ISO format "
            "YYYY-MM-DD. Defaults to 90 days before today if omitted."
        ),
        examples=["2026-03-01"],
    )
    to_date: date = Field(
        default_factory=date.today,
        description=(
            "End of the report-date window (inclusive). ISO format "
            "YYYY-MM-DD. Defaults to today if omitted."
        ),
        examples=["2026-06-01"],
    )

    @model_validator(mode="after")
    def _check_date_range(self) -> "GetExpenseStatusParams":
        if self.from_date > self.to_date:
            raise ValueError("from_date must not be after to_date")
        return self


class ExpenseReportSummary(BaseModel):
    """One row in the expense-status response."""

    report_number: str | None = Field(
        default=None,
        description="Workday Expense_Report_Number (display ID).",
        examples=["EX-00548598"],
    )
    memo: str | None = Field(
        default=None,
        description="Memo / description the worker put on the report.",
        examples=["Polish DREAMIN Event 26 (20/03/2026)"],
    )
    report_date: str | None = Field(
        default=None,
        description="Expense_Report_Date — the date the report was filed.",
        examples=["2026-03-23"],
    )
    amount: str | None = Field(
        default=None,
        description=(
            "Expense_Report_Total_Reimbursement_Amount — kept as a string "
            "to preserve precision (e.g. '736.77')."
        ),
        examples=["736.77"],
    )
    status: str | None = Field(
        default=None,
        description=(
            "Expense_Report_Status — Workday workflow state "
            "(e.g. 'In Progress', 'Approved')."
        ),
        examples=["Approved", "In Progress"],
    )


class GetExpenseStatusResponse(BaseModel):
    """Result of `get_expense_status`."""

    status: str = Field(
        default="success",
        description="Always 'success' — discriminator distinguishing this from a ToolErrorResponse.",
    )
    checked_for_email: str = Field(
        description="Email of the worker the reports were retrieved for (the authenticated caller).",
        examples=["alice@example.com"],
    )
    from_date: date = Field(
        description="Start of the report-date window the results cover.",
        examples=["2026-03-01"],
    )
    to_date: date = Field(
        description="End of the report-date window the results cover.",
        examples=["2026-06-01"],
    )
    expense_reports: list[ExpenseReportSummary] = Field(
        default_factory=list,
        description="One entry per expense report filed in the window.",
    )


# ── Tool class ────────────────────────────────────────────────────────────

class GetExpenseStatusTool:
    def __init__(self, client: WorkdayClient) -> None:
        self.client = client

    def register(self, mcp: FastMCP) -> None:
        mcp.tool(self.get_expense_status)

    @handle_tool_errors
    def get_expense_status(
        self, params: GetExpenseStatusParams
    ) -> GetExpenseStatusResponse | ToolErrorResponse:
        """Get the authenticated worker's expense reports from Workday.

        Calls the Resource_Management → Get_Expense_Reports SOAP
        operation and returns one row per report filed in
        `[from_date, to_date]` with the five status fields a worker
        usually wants to see: report number, memo, report date,
        reimbursement amount, and workflow status. Read-only — does
        not mutate any Workday state.

        WHEN TO USE
            - The worker (the caller) wants to see the status / amount
              of expense reports they've filed.

        WHEN NOT TO USE
            - Reading another worker's expense reports — not supported.
            - Submitting or editing an expense report — different
              operation, not exposed by this MCP.

        AUTHENTICATION
            The worker is always the authenticated caller, derived
            from the inbound Okta JWT.

        RETURNS
            GetExpenseStatusResponse: { checked_for_email, from_date,
            to_date, expense_reports: [{ report_number, memo,
            report_date, amount, status }] }
        """
        employee_id, user_email = resolve_caller(self.client)

        logger.info(
            "get_expense_status",
            email=user_email,
            employee_id=employee_id,
            from_date=str(params.from_date),
            to_date=str(params.to_date),
        )

        op = GetExpenseReports(
            employee_id=employee_id,
            from_date=params.from_date,
            to_date=params.to_date,
        )
        result = self.client.execute(op)

        reports = [
            ExpenseReportSummary(**row)
            for row in result.get("expense_reports", [])
        ]

        return GetExpenseStatusResponse(
            checked_for_email=user_email,
            from_date=params.from_date,
            to_date=params.to_date,
            expense_reports=reports,
        )
