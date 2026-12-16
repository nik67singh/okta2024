from dataclasses import dataclass

import structlog
from pydantic import BaseModel, Field
from fastmcp import FastMCP
from jose import jwt

from app.auth.context import request_auth

logger = structlog.get_logger(__name__)


# ── Table registry ─────────────────────────────────────────────────────────────
# Single source of truth for which HR tables get swept. `user_field` defaults to
# `subject_person` (verified to reference sys_user directly), overridable per table
# in case Employee Relations / Lifecycle Events use a different field name.

@dataclass(frozen=True)
class HrTable:
    table: str
    label: str
    user_field: str = "subject_person"


HR_CASE_TABLES: list[HrTable] = [
    HrTable("sn_hr_core_case", "HR Case"),
    HrTable("sn_hr_core_case_payroll", "HR Payroll Case"),
    HrTable("sn_hr_core_case_talent_management", "HR Talent Management Case"),
    HrTable("sn_hr_core_case_relations", "HR Employee Relations Case"),
    HrTable("sn_hr_er_case", "Employee Relations Case"),
    HrTable("sn_hr_le_case", "HR Lifecycle Events Case"),
]


# ── Models (LLM-facing) ─────────────────────────────────────────────────────────

class HrCaseRecord(BaseModel):
    number: str = Field(description="HR case number e.g. HRC0001234")
    sys_id: str = Field(description="ServiceNow internal ID")
    table: str = Field(description="Table the case lives in (sys_class_name)")
    short_description: str = Field(description="Brief summary of the case")
    state: str = Field(description="Current state, human-readable")


class HrCasesResponse(BaseModel):
    user_sys_id: str = Field(description="sys_user sys_id whose cases were retrieved")
    count: int = Field(description="Total open HR cases found across all tables")
    cases: list[HrCaseRecord] = Field(description="Open HR cases for the user")
    errors: list[str] = Field(description="Tables that could not be queried (non-fatal)")


# ── Helpers ─────────────────────────────────────────────────────────────────────

def _display(field: dict | str | None) -> str | None:
    """Extract display_value from a ServiceNow field object, or return as-is."""
    if isinstance(field, dict):
        return field.get("display_value")
    return field


def _value(field: dict | str | None) -> str | None:
    """Extract value from a ServiceNow field object, or return as-is."""
    if isinstance(field, dict):
        return field.get("value")
    return field


# ── Tool ────────────────────────────────────────────────────────────────────────

class HrCaseTools:
    def __init__(self, client) -> None:
        self.client = client

    def register(self, mcp: FastMCP) -> None:
        mcp.tool(self.get_user_open_hr_cases)

    def _resolve_user_sys_id(self, email: str | None) -> str:
        """Resolve a sys_user sys_id from an explicit email, or the authenticated caller."""
        if not email:
            ctx = request_auth.get()
            if not ctx or not ctx.okta_token:
                raise ValueError(
                    "No email provided and no authenticated user in request context"
                )
            try:
                claims = jwt.get_unverified_claims(ctx.okta_token)
                email = claims.get("sub")
            except Exception as error:
                logger.error("Failed to extract email from token", error=str(error))
                raise ValueError(f"Cannot extract user email from token: {error}")
            if not email:
                raise ValueError("Token missing 'sub' claim")

        email = str(email).strip()
        import re
        if not re.match(r"^[^@\s^|&]+@[^@\s^|&]+\.[^@\s^|&]+$", email):
            raise ValueError(f"Invalid email format: {email}")

        result = self.client.retrieve_records(
            "sys_user",
            {
                "sysparm_query": f"email={email}",
                "sysparm_fields": "sys_id,email,name",
                "sysparm_limit": "1",
            },
        )
        records = result.get("result", [])
        if not records:
            raise ValueError(f"No ServiceNow user found with email: {email}")

        return _value(records[0]["sys_id"])

    def get_user_open_hr_cases(self, email: str | None = None) -> HrCasesResponse:
        """Retrieves a user's open (active) HR cases across all HR case tables.

        Resolves the user by email — or, if omitted, the authenticated caller from the
        request token — then queries each HR table for active cases where the user is the
        subject_person. A table that fails to query is recorded in `errors` and the sweep
        continues, so a single bad table never fails the whole call.
        """
        user_sys_id = self._resolve_user_sys_id(email)
        logger.info("get_user_open_hr_cases", user_sys_id=user_sys_id, email=email)

        cases: list[HrCaseRecord] = []
        errors: list[str] = []
        seen: set[str] = set()  # dedup by sys_id — base tables return child-class

        for hr_table in HR_CASE_TABLES:
            try:
                result = self.client.retrieve_records(
                    hr_table.table,
                    {
                        "sysparm_query": f"{hr_table.user_field}={user_sys_id}^active=true",
                        "sysparm_fields": "number,sys_id,short_description,state,sys_class_name",
                        "sysparm_display_value": "all",
                        "sysparm_limit": "50",
                    },
                )
            except Exception as error:
                logger.warning("HR table query failed", table=hr_table.table, error=str(error))
                errors.append(f"{hr_table.label} [{hr_table.table}]: {error}")
                continue

            for record in result.get("result", []):
                sys_id = _value(record.get("sys_id")) or ""
                # A child-class case (e.g. payroll) is returned both by its own table
                # and by the sn_hr_core_case base query via table inheritance. Skip dups.
                if sys_id and sys_id in seen:
                    continue
                seen.add(sys_id)
                cases.append(
                    HrCaseRecord(
                        number=_value(record.get("number")) or "",
                        sys_id=sys_id,
                        table=_display(record.get("sys_class_name")) or hr_table.table,
                        short_description=_display(record.get("short_description")) or "",
                        state=_display(record.get("state")) or "",
                    )
                )

        logger.info("get_user_open_hr_cases done", count=len(cases), errors=len(errors))
        return HrCasesResponse(
            user_sys_id=user_sys_id,
            count=len(cases),
            cases=cases,
            errors=errors,
        )
