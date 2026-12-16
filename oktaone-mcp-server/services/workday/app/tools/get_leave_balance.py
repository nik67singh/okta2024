from __future__ import annotations

import structlog
from fastmcp import FastMCP
from pydantic import BaseModel, Field

from app.auth.context import resolve_caller
from app.services import WorkdayClient
from app.tools._errors import ToolErrorResponse, handle_tool_errors

logger = structlog.get_logger(__name__)


# ── Pydantic models ───────────────────────────────────────────────────────

class GetLeaveBalanceParams(BaseModel):
    pass


class TimeOffPlanBalance(BaseModel):
    """One row in the balance response."""

    descriptor: str | None = Field(
        default=None,
        description="Human-readable absence type name from Workday (e.g. 'Global VTO (Hours)').",
        examples=["Global VTO (Hours)", "POL Vacation(Hours) Time Off"],
    )
    balance: str | None = Field(
        default=None,
        description=(
            "Remaining balance as a string — kept verbatim from Workday "
            "to avoid losing precision (e.g. '40', '7.5')."
        ),
        examples=["40", "7.5"],
    )
    unit_of_time: str | None = Field(
        default=None,
        description="Unit_of_Time_ID for the balance (e.g. 'HOURS', 'DAYS').",
        examples=["HOURS", "DAYS"],
    )
    plan_wid: str | None = Field(
        default=None,
        description="Workday WID for the plan (internal reference).",
    )


class GetLeaveBalanceResponse(BaseModel):
    """Result of `get_leave_balance`."""

    status: str = Field(
        default="success",
        description="Always 'success' — discriminator distinguishing this from a ToolErrorResponse.",
    )
    checked_for_email: str = Field(
        description="Email of the worker the balance was retrieved for (the authenticated caller).",
        examples=["alice@example.com"],
    )
    balances: list[TimeOffPlanBalance] = Field(
        default_factory=list,
        description="One entry per time-off plan the worker is enrolled in.",
    )


# ── Tool class ────────────────────────────────────────────────────────────

class GetLeaveBalanceTool:
    def __init__(self, client: WorkdayClient) -> None:
        self.client = client

    def register(self, mcp: FastMCP) -> None:
        mcp.tool(self.get_leave_balance)

    @handle_tool_errors
    def get_leave_balance(
        self, params: GetLeaveBalanceParams
    ) -> GetLeaveBalanceResponse | ToolErrorResponse:
        """Get the authenticated worker's time-off plan balances from Workday.

        Calls the absenceManagement REST API and returns one row per
        enrolled plan with balance and unit-of-time. Read-only.

        WHEN TO USE
            - The worker (the caller) wants to see how much PTO / sick
              leave / other time-off they have available.

        WHEN NOT TO USE
            - Reading another worker's balances — not supported.
            - Submitting a time-off request — different operation, not
              exposed by this MCP.

        AUTHENTICATION
            The worker is always the authenticated caller, derived from
            the inbound Okta JWT.

        RETURNS
            GetLeaveBalanceResponse: { checked_for_email,
            balances: [{ descriptor, balance, unit_of_time, plan_wid }] }
        """
        employee_id, user_email = resolve_caller(self.client)

        logger.info("get_leave_balance", email=user_email, employee_id=employee_id)

        # Single REST call to absenceManagement/balances — descriptor + quantity.
        plans = self.client.get_time_off_balances(employee_id)

        balances = [
            TimeOffPlanBalance(
                descriptor=p.get("descriptor"),
                balance=str(p["balance"]) if p.get("balance") is not None else None,
                unit_of_time=p.get("unit_of_time"),
                plan_wid=p.get("plan_wid"),
            )
            for p in plans
        ]

        return GetLeaveBalanceResponse(
            checked_for_email=user_email,
            balances=balances,
        )
