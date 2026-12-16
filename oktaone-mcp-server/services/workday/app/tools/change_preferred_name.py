from __future__ import annotations

import structlog
from fastmcp import FastMCP
from pydantic import BaseModel, Field

from app.auth.context import resolve_caller
from app.services import WorkdayClient
from app.soap import ChangePreferredName
from app.tools._errors import ToolErrorResponse, handle_tool_errors

logger = structlog.get_logger(__name__)


# ── Pydantic models ───────────────────────────────────────────────────────

class ChangePreferredNameParams(BaseModel):
    """Inputs for `change_preferred_name`
    (Workday Human_Resources → Change_Preferred_Name).

    Replaces the authenticated worker's preferred name (first / middle /
    last). `country_code` selects the locale Workday validates the name
    format against.
    """

    first_name: str = Field(
        min_length=1,
        max_length=80,
        description="Preferred first / given name.",
        examples=["Vanihba", "Alice", "María"],
    )
    last_name: str = Field(
        min_length=1,
        max_length=80,
        description="Preferred last / family name.",
        examples=["Ramuk", "Smith", "García"],
    )
    country_code: str = Field(
        min_length=2,
        max_length=2,
        description=(
            "ISO 3166-1 alpha-2 country code that selects the Workday "
            "name-format locale. Auto-uppercased server-side."
        ),
        examples=["US", "PL", "IN", "GB"],
    )
    middle_name: str | None = Field(
        default=None,
        max_length=80,
        description="Optional preferred middle name. Omit if not used.",
        examples=["Anne", "Kumar"],
    )


class ChangePreferredNameResponse(BaseModel):
    """Result of `change_preferred_name`."""

    status: str = Field(
        default="success",
        description="Always 'success' — discriminator distinguishing this from a ToolErrorResponse.",
    )
    changed_for_email: str = Field(
        description="Email of the worker the change was submitted for (the authenticated caller).",
        examples=["alice@example.com"],
    )
    new_first_name: str = Field(description="Submitted first name.")
    new_last_name: str = Field(description="Submitted last name.")
    new_middle_name: str | None = Field(
        default=None, description="Submitted middle name (if provided)."
    )
    event_wid: str | None = Field(
        default=None,
        description="Workday WID of the Change_Preferred_Name business-process event.",
        examples=["1a2b3c4d5e6f7890abcdef1234567890"],
    )
    event_id: str | None = Field(
        default=None,
        description="Workday Business_Process_Event_ID (when returned by the tenant).",
        examples=["BPE-12345"],
    )


# ── Tool class ────────────────────────────────────────────────────────────

class ChangePreferredNameTool:
    def __init__(self, client: WorkdayClient) -> None:
        self.client = client

    def register(self, mcp: FastMCP) -> None:
        mcp.tool(self.change_preferred_name)

    @handle_tool_errors
    def change_preferred_name(
        self, params: ChangePreferredNameParams
    ) -> ChangePreferredNameResponse | ToolErrorResponse:
        """Change the authenticated worker's preferred name in Workday.

        Initiates the Change_Preferred_Name business process for the
        authenticated worker. The change applies immediately (this
        operation has no Event_Effective_Date).

        WHEN TO USE
            - The worker (the caller) wants to update their own preferred
              first / middle / last name.

        WHEN NOT TO USE
            - Changing legal name — use the legal-name operation instead
              (not exposed by this MCP).
            - Updating another worker's name — not supported.

        AUTHENTICATION
            The worker is always the authenticated caller, derived from
            the inbound Okta JWT. The agent CANNOT change another user's
            name.

        RETURNS
            ChangePreferredNameResponse: { changed_for_email,
            new_first_name, new_last_name, new_middle_name, event_wid,
            event_id }
        """
        employee_id, user_email = resolve_caller(self.client)

        logger.info(
            "change_preferred_name",
            email=user_email,
            employee_id=employee_id,
            country=params.country_code,
            has_middle=params.middle_name is not None,
        )

        op = ChangePreferredName(
            employee_id=employee_id,
            first_name=params.first_name,
            last_name=params.last_name,
            country_code=params.country_code,
            middle_name=params.middle_name,
        )
        result = self.client.execute(op)

        return ChangePreferredNameResponse(
            changed_for_email=user_email,
            new_first_name=params.first_name,
            new_last_name=params.last_name,
            new_middle_name=params.middle_name,
            event_wid=result.get("event_wid"),
            event_id=result.get("event_id"),
        )
