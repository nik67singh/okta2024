from __future__ import annotations

from datetime import date

import structlog
from fastmcp import FastMCP
from pydantic import BaseModel, Field

from app.auth.context import resolve_caller
from app.services import WorkdayClient
from app.soap import ChangeBusinessTitle
from app.tools._errors import ToolErrorResponse, handle_tool_errors

logger = structlog.get_logger(__name__)


# ── Pydantic models ───────────────────────────────────────────────────────

class ChangeBusinessTitleParams(BaseModel):
    """Inputs for `change_business_title`
    (Workday Human_Resources → Change_Business_Title).
    """

    proposed_title: str = Field(
        min_length=1,
        max_length=255,
        description=(
            "New business title to set on the worker. Free text, "
            "tenant-specific length limits typically apply."
        ),
        examples=["Senior Software Engineer", "Staff Engineer", "Director of Product"],
    )
    effective_date: date = Field(
        default_factory=date.today,
        description=(
            "When the title change takes effect. ISO format YYYY-MM-DD. "
            "Defaults to today if omitted."
        ),
        examples=["2026-07-01"],
    )


class ChangeBusinessTitleResponse(BaseModel):
    """Result of `change_business_title`."""

    status: str = Field(
        default="success",
        description="Always 'success' — discriminator distinguishing this from a ToolErrorResponse.",
    )
    new_title: str = Field(
        description="The proposed business title that was submitted.",
        examples=["Staff Engineer"],
    )
    changed_for_email: str = Field(
        description="Email of the worker the change was submitted for (the authenticated caller).",
        examples=["alice@example.com"],
    )
    event_wid: str | None = Field(
        default=None,
        description="Workday WID of the Business_Title_Change business-process event.",
        examples=["1a2b3c4d5e6f7890abcdef1234567890"],
    )
    event_id: str | None = Field(
        default=None,
        description="Workday Business_Process_Event_ID (when returned by the tenant).",
        examples=["BPE-12345"],
    )


# ── Tool class ────────────────────────────────────────────────────────────

class ChangeBusinessTitleTool:
    def __init__(self, client: WorkdayClient) -> None:
        self.client = client

    def register(self, mcp: FastMCP) -> None:
        mcp.tool(self.change_business_title)

    @handle_tool_errors
    def change_business_title(
        self, params: ChangeBusinessTitleParams
    ) -> ChangeBusinessTitleResponse | ToolErrorResponse:
        """Change the authenticated worker's business title in Workday.

        Initiates the Change_Business_Title business process for the
        authenticated worker. May route through manager/HR approval
        depending on the tenant's BP configuration.

        WHEN TO USE
            - The worker (the caller) wants to update their own title.

        WHEN NOT TO USE
            - Changing another worker's title — not supported via this tool.

        AUTHENTICATION
            The worker is always the authenticated caller, derived from
            the inbound Okta JWT.

        RETURNS
            ChangeBusinessTitleResponse: { new_title, changed_for_email, event_wid, event_id }
        """
        employee_id, user_email = resolve_caller(self.client)

        logger.info(
            "change_business_title",
            email=user_email,
            employee_id=employee_id,
            new_title=params.proposed_title,
            effective_date=str(params.effective_date),
        )

        op = ChangeBusinessTitle(
            employee_id=employee_id,
            proposed_title=params.proposed_title,
            event_effective_date=params.effective_date,
        )
        result = self.client.execute(op)

        return ChangeBusinessTitleResponse(
            new_title=params.proposed_title,
            changed_for_email=user_email,
            event_wid=result.get("event_wid"),
            event_id=result.get("event_id"),
        )
