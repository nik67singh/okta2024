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

class EnterTimeOffParams(BaseModel):
    """Inputs for `enter_time_off`.

    The time_off_type must match one of the worker's eligible type descriptors
    exactly (case-insensitive). Call this tool with an intentionally invalid
    type to see the full list of eligible types listed in the error message.
    """

    start_date: date = Field(
        description="First day of the time-off period (inclusive). ISO format YYYY-MM-DD.",
        examples=["2026-06-10"],
    )
    end_date: date = Field(
        description="Last day of the time-off period (inclusive). ISO format YYYY-MM-DD.",
        examples=["2026-06-12"],
    )
    time_off_type: str = Field(
        description=(
            "Human-readable name of the absence type as shown in Workday, "
            "e.g. 'POL Vacation(Hours) Time Off'. Must match an eligible type "
            "for the authenticated worker (case-insensitive)."
        ),
        examples=["POL Vacation(Hours) Time Off", "Global VTO (Hours)"],
    )
    daily_hours: float | None = Field(
        default=None,
        description=(
            "Hours of time off per day. Defaults to the absence type's "
            "dailyDefaultQuantity (usually 8). Override for partial days."
        ),
        examples=[8.0, 4.0],
    )
    reason: str | None = Field(
        default=None,
        description=(
            "Reason descriptor — required only for absence types that mandate "
            "a reason (e.g. bereavement). Omit for types that don't require one; "
            "an error listing valid reasons will be returned if it is required."
        ),
        examples=["Death of a Close family member"],
    )
    comment: str | None = Field(
        default=None,
        description="Optional free-text comment visible to the approver.",
        examples=["Family vacation"],
    )
    skip_weekends: bool = Field(
        default=True,
        description=(
            "When true (default), Saturday and Sunday are excluded from the "
            "generated entries. Set to false for shift workers or when the "
            "requested dates intentionally include weekends."
        ),
    )


class EnterTimeOffResponse(BaseModel):
    """Result of `enter_time_off`."""

    status: str = Field(
        default="success",
        description="Always 'success' — discriminator distinguishing this from a ToolErrorResponse.",
    )
    entered_for_email: str = Field(
        description="Email of the worker the time off was entered for.",
    )
    time_off_type: str = Field(
        description="Descriptor of the absence type that was used.",
    )
    dates: list[str] = Field(
        description="ISO dates of the individual entries submitted.",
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

class EnterTimeOffTool:
    def __init__(self, client: WorkdayClient) -> None:
        self.client = client

    def register(self, mcp: FastMCP) -> None:
        mcp.tool(self.enter_time_off)

    @handle_tool_errors
    def enter_time_off(
        self, params: EnterTimeOffParams
    ) -> EnterTimeOffResponse | ToolErrorResponse:
        """Submit a new time-off request for the authenticated worker.

        WHAT IT DOES
            1. Fetches the worker's eligible absence types from the Workday
               REST absenceManagement API.
            2. Resolves the human-readable `time_off_type` descriptor to its
               internal WID — the user never needs to know the ID.
            3. Expands the date range into individual calendar days (skipping
               weekends by default).
            4. Submits an Enter_Time_Off SOAP request for all days in the range.

        WHEN TO USE
            - The worker wants to request time off for days that currently have
              NO existing time-off entries (new request).
            - Use `adjust_time_off` instead if entries for those dates already
              exist and you need to change them.

        AUTHENTICATION
            The worker is always the authenticated caller (Okta JWT). This tool
            cannot submit time off on behalf of another worker.

        RETURNS
            EnterTimeOffResponse: {entered_for_email, time_off_type, dates,
            daily_hours, event_wid, comment}

        ERRORS
            - ValueError if `time_off_type` doesn't match any eligible type
              (the error message lists all available types).
            - ValueError if the absence type requires a `reason` but none was
              provided (the error message lists valid reasons).
        """
        employee_id, user_email = resolve_caller(self.client)

        logger.info(
            "enter_time_off",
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

        return EnterTimeOffResponse(
            entered_for_email=user_email,
            time_off_type=absence_type.get("descriptor", params.time_off_type),
            dates=[d.isoformat() for d in dates],
            daily_hours=daily_hours,
            event_wid=result.get("event_wid"),
            comment=params.comment,
        )
