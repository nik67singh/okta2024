from __future__ import annotations

from datetime import date

import structlog
from fastmcp import FastMCP
from pydantic import BaseModel, Field

from app.auth.context import resolve_caller
from app.services import WorkdayClient
from app.soap import ChangeHomeContactInformation
from app.tools._errors import ToolErrorResponse, handle_tool_errors

logger = structlog.get_logger(__name__)


# ── Pydantic models ───────────────────────────────────────────────────────

class ChangeHomeAddressParams(BaseModel):
    """Inputs for `change_home_address`
    (Workday Human_Resources → Change_Home_Contact_Information).

    Replaces the worker's primary home address. Country region (state /
    province) is optional in the Workday schema but REQUIRED by Workday
    for several countries (US, India, Canada, …); pass `region` as a
    Country_Region_ID in those cases.
    """

    country_code: str = Field(
        min_length=2,
        max_length=2,
        description=(
            "ISO 3166-1 alpha-2 country code. Auto-uppercased server-side, "
            "but pass uppercase for clarity."
        ),
        examples=["US", "PL", "DE", "IN", "CA", "GB"],
    )
    address_line_1: str = Field(
        min_length=1,
        max_length=255,
        description="Street address (first line).",
        examples=["1 Market Street", "ul. Marszałkowska 1"],
    )
    municipality: str = Field(
        min_length=1,
        max_length=100,
        description="City or municipality.",
        examples=["San Francisco", "Warsaw", "Bengaluru"],
    )
    postal_code: str = Field(
        min_length=1,
        max_length=20,
        description="Postal / ZIP code.",
        examples=["94105", "00-001", "560001"],
    )
    region: str | None = Field(
        default=None,
        description=(
            "State / province as a Workday Country_Region_ID (NOT a free-text "
            "name). Format: '<ISO3>-<region>', e.g. 'USA-CA', 'USA-NY', "
            "'IND-KA', 'CAN-ON'. Required by Workday for US, India, Canada, "
            "and several other countries; optional otherwise."
        ),
        examples=["USA-CA", "USA-NY", "IND-KA", "CAN-ON"],
    )
    effective_date: date = Field(
        default_factory=date.today,
        description=(
            "When the address change takes effect. ISO format YYYY-MM-DD. "
            "Defaults to today if omitted."
        ),
        examples=["2026-06-01"],
    )


class ChangeHomeAddressResponse(BaseModel):
    """Result of `change_home_address`."""

    status: str = Field(
        default="success",
        description="Always 'success' — discriminator distinguishing this from a ToolErrorResponse.",
    )
    changed_for_email: str = Field(
        description="Email of the worker the change was submitted for (the authenticated caller).",
        examples=["alice@example.com"],
    )
    event_wid: str | None = Field(
        default=None,
        description="Workday WID of the Change_Home_Contact_Information business-process event.",
        examples=["1a2b3c4d5e6f7890abcdef1234567890"],
    )
    event_id: str | None = Field(
        default=None,
        description="Workday Business_Process_Event_ID (when returned by the tenant).",
        examples=["BPE-12345"],
    )


# ── Tool class ────────────────────────────────────────────────────────────

class ChangeHomeAddressTool:
    def __init__(self, client: WorkdayClient) -> None:
        self.client = client

    def register(self, mcp: FastMCP) -> None:
        mcp.tool(self.change_home_address)

    @handle_tool_errors
    def change_home_address(
        self, params: ChangeHomeAddressParams
    ) -> ChangeHomeAddressResponse | ToolErrorResponse:
        """Replace the authenticated worker's primary home address in Workday.

        Initiates the Change_Home_Contact_Information business process.
        For countries that require a region (US, India, Canada, etc.),
        `region` MUST be a Country_Region_ID like 'USA-CA' — Workday will
        reject a missing or free-text region with a validation error.

        WHEN TO USE
            - The worker is updating their own primary home address.

        WHEN NOT TO USE
            - Adding a secondary address — not supported by this tool.
            - Updating another worker's address — not supported.

        AUTHENTICATION
            The worker is always the authenticated caller.

        RETURNS
            ChangeHomeAddressResponse: { changed_for_email, event_wid, event_id }
        """
        employee_id, user_email = resolve_caller(self.client)

        logger.info(
            "change_home_address",
            email=user_email,
            employee_id=employee_id,
            country=params.country_code,
            municipality=params.municipality,
            effective_date=str(params.effective_date),
        )

        op = ChangeHomeContactInformation(
            employee_id=employee_id,
            country_code=params.country_code,
            address_line_1=params.address_line_1,
            municipality=params.municipality,
            postal_code=params.postal_code,
            region=params.region,
            event_effective_date=params.effective_date,
        )
        result = self.client.execute(op)

        return ChangeHomeAddressResponse(
            changed_for_email=user_email,
            event_wid=result.get("event_wid"),
            event_id=result.get("event_id"),
        )
