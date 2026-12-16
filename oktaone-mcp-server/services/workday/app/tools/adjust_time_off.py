from __future__ import annotations

from datetime import date

import structlog
from fastmcp import FastMCP
from pydantic import BaseModel, Field

from app.auth.context import resolve_caller
from app.services import WorkdayClient
from app.tools._errors import ToolErrorResponse, handle_tool_errors
from app.utils.time_off_shared import (
    expand_dates,
    resolve_absence_type,
    resolve_reason,
    submit_time_off,
)

logger = structlog.get_logger(__name__)


# ── Pydantic models ───────────────────────────────────────────────────────

class AdjustTimeOffParams(BaseModel):
    """Inputs for `adjust_time_off`.

    Replaces the worker's existing time-off entries for the specified dates
    with the new values. Workday's Enter_Time_Off is an upsert keyed on
    (worker, date), so this effectively overwrites whatever was submitted
    before — but only while the request is still pending (not yet approved).

    For approved time off a correction must be initiated through the Workday
    UI or a dedicated correction workflow.
    """

    start_date: date = Field(
        description="First day of the time-off period to adjust (inclusive). ISO YYYY-MM-DD.",
        examples=["2026-06-10"],
    )
    end_date: date = Field(
        description="Last day of the time-off period to adjust (inclusive). ISO YYYY-MM-DD.",
        examples=["2026-06-12"],
    )
    time_off_type: str = Field(
        description=(
            "Absence type descriptor for the existing entry, e.g. 'POL Vacation(Hours) Time Off'. "
            "Use the same type as the entry already on record — infer from conversation "
            "context rather than asking the user again. Must match an eligible type (case-insensitive)."
        ),
        examples=["POL Vacation(Hours) Time Off", "POL Sick(Hours) Time Off"],
    )
    daily_hours: float | None = Field(
        default=None,
        description=(
            "New hours per day. Defaults to the absence type's "
            "dailyDefaultQuantity. Override for partial days."
        ),
        examples=[8.0, 4.0],
    )
    reason: str | None = Field(
        default=None,
        description=(
            "Reason descriptor — required only for types that mandate one. "
            "An error listing valid reasons is returned if it is required but omitted."
        ),
        examples=["Death of a Close family member"],
    )
    comment: str | None = Field(
        default=None,
        description="Optional comment explaining the adjustment, visible to the approver.",
        examples=["Changing from vacation to sick leave"],
    )
    skip_weekends: bool = Field(
        default=True,
        description="Exclude Saturday/Sunday from the generated entries (default true).",
    )


class AdjustTimeOffResponse(BaseModel):
    """Result of `adjust_time_off`."""

    status: str = Field(
        default="success",
        description="Always 'success' — discriminator distinguishing this from a ToolErrorResponse.",
    )
    adjusted_for_email: str = Field(
        description="Email of the worker whose time off was adjusted.",
    )
    time_off_type: str = Field(
        description="Descriptor of the absence type that was applied.",
    )
    dates: list[str] = Field(
        description="ISO dates of the adjusted entries.",
    )
    daily_hours: float = Field(
        description="Hours per day that were submitted.",
    )
    event_wid: str | None = Field(
        default=None,
        description="Workday WID of the resulting time-off event (when returned).",
    )
    comment: str | None = Field(default=None)


# ── Tool class ────────────────────────────────────────────────────────────

class AdjustTimeOffTool:
    def __init__(self, client: WorkdayClient) -> None:
        self.client = client

    def register(self, mcp: FastMCP) -> None:
        mcp.tool(self.adjust_time_off)

    @handle_tool_errors
    def adjust_time_off(
        self, params: AdjustTimeOffParams
    ) -> AdjustTimeOffResponse | ToolErrorResponse:
        """Replace existing pending time-off entries with new values.

        WHAT IT DOES
            1. Fetches the worker's eligible absence types from the Workday
               REST absenceManagement API.
            2. Resolves the human-readable `time_off_type` descriptor to its
               internal WID.
            3. Expands the date range to individual calendar days (skipping
               weekends by default).
            4. Calls Enter_Time_Off (an upsert keyed on worker+date), which
               replaces any existing entries for those dates.

        WHEN TO USE
            - The worker already has pending (not-yet-approved) time-off entries
              for the specified dates and wants to change the type, hours, or
              reason.
            - Use `enter_time_off` instead when no entries exist yet.

        LIMITATION
            Enter_Time_Off can only modify PENDING entries. If the time off has
            already been approved, Workday will return a fault — in that case
            the worker must retract the approved request via the Workday UI
            before resubmitting.

        AUTHENTICATION
            The worker is always the authenticated caller. Cannot adjust another
            worker's time off.

        RETURNS
            AdjustTimeOffResponse: {adjusted_for_email, time_off_type, dates,
            daily_hours, event_wid, comment}
        """
        employee_id, user_email = resolve_caller(self.client)

        logger.info(
            "adjust_time_off",
            email=user_email,
            employee_id=employee_id,
            start=str(params.start_date),
            end=str(params.end_date),
            type=params.time_off_type,
        )

        eligible = self.client.get_eligible_absence_types(employee_id)
        absence_type = resolve_absence_type(eligible, params.time_off_type)
        reason_wid = resolve_reason(absence_type, params.reason)
        dates = expand_dates(params.start_date, params.end_date, params.skip_weekends)

        daily_hours = params.daily_hours if params.daily_hours is not None else float(
            absence_type.get("dailyDefaultQuantity") or 8
        )

        result = submit_time_off(
            client=self.client,
            employee_id=employee_id,
            absence_type=absence_type,
            dates=dates,
            daily_hours=daily_hours,
            reason_wid=reason_wid,
            comment=params.comment,
        )

        return AdjustTimeOffResponse(
            adjusted_for_email=user_email,
            time_off_type=absence_type.get("descriptor", params.time_off_type),
            dates=[d.isoformat() for d in dates],
            daily_hours=daily_hours,
            event_wid=result.get("event_wid"),
            comment=params.comment,
        )
