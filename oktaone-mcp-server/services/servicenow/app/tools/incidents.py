import re
from enum import Enum

import structlog
from pydantic import BaseModel, Field
from fastmcp import FastMCP
from jose import jwt

from app.auth.context import request_auth

logger = structlog.get_logger(__name__)

LIGHTHOUSE_URL_TEMPLATE = (
    "https://{instance}.service-now.com/lighthouse?id=ticket&table=incident&sys_id={sys_id}"
)


class IncidentTicketStates(Enum):
    OPEN = "-5"
    ASSESS = "-4"
    IN_PROGRESS = "-3"
    HOLD = "3"
    RESOLVED = "6"


# ── Pydantic models (LLM-facing) ──────────────────────────────────────────────

class IncidentParams(BaseModel):
    short_description: str = Field(description="Brief summary of the issue")
    description: str = Field(description="Full description of the issue")
    assignment_group: str = Field(
        default="",
        description="Assignment group sys_id. Leave empty to use default routing based on category."
    )
    category: str = Field(
        description="Incident category. Common values: Hardware, Software, Network, Inquiry / Help, Database"
    )
    contact_type: str = Field(
        default="virtual_agent",
        description="How the incident was reported. Use 'virtual_agent' for AI assistant escalations, 'email' for email submissions, 'phone' for calls, 'self-service' for portal."
    )
    impact: str = Field(
        default="3",
        description="Business impact: 1 = High (critical business function down), 2 = Medium (degraded service), 3 = Low (minimal impact)"
    )
    urgency: str = Field(
        default="3",
        description="Time sensitivity: 1 = High (immediate attention needed), 2 = Medium (can wait hours), 3 = Low (can wait days)"
    )
    subcategory: str | None = Field(default=None, description="Incident subcategory (optional)")
    cmdb_ci: str | None = Field(default=None, description="Configuration item sys_id (optional)")

    def to_dict(self) -> dict:
        return self.model_dump(exclude_none=True)


class IncidentUpdateParams(BaseModel):
    incident_state: str | None = Field(default=None, description="Use IncidentTicketStates values: -5 Open, -4 Assess, -3 In Progress, 3 Hold, 6 Resolved")
    assigned_to: str | None = Field(default=None, description="sys_id of the user to assign to")
    assignment_group: str | None = Field(default=None, description="sys_id of the assignment group")
    comments: str | None = Field(default=None, description="Customer-visible comment")
    work_notes: str | None = Field(default=None, description="Internal-only work note")
    close_code: str | None = Field(default=None, description="Resolution code — required when resolving")
    close_notes: str | None = Field(default=None, description="Resolution notes — required when resolving")

    def to_dict(self) -> dict:
        return self.model_dump(exclude_none=True)


class IncidentResponse(BaseModel):
    number: str = Field(description="Incident number e.g. INC0012345")
    sys_id: str = Field(description="ServiceNow internal ID")
    lighthouse_url: str = Field(description="Clickable link to view the ticket in the portal")


class GetIncidentResponse(BaseModel):
    number: str = Field(description="Incident number e.g. INC0012345")
    sys_id: str = Field(description="ServiceNow internal ID")
    short_description: str = Field(description="Brief summary of the issue")
    state: str = Field(description="Current state e.g. Open, In Progress, Resolved")
    priority: str = Field(description="Ticket priority")
    assigned_to: str | None = Field(description="Name of the assigned agent")
    assignment_group: str | None = Field(description="Name of the assigned group")
    lighthouse_url: str = Field(description="Clickable link to view the ticket in the portal")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _display(field: dict | str | None) -> str | None:
    """Extract display_value from a ServiceNow field object, or return as-is."""
    if isinstance(field, dict):
        return field.get("display_value")
    return field


def _build_lighthouse_url(instance: str, sys_id: str) -> str:
    return LIGHTHOUSE_URL_TEMPLATE.format(instance=instance, sys_id=sys_id)


# ── Tool class ────────────────────────────────────────────────────────────────

class IncidentTools:
    def __init__(self, client) -> None:
        self.client = client

    def register(self, mcp: FastMCP) -> None:
        mcp.tool(self.create_incident)
        mcp.tool(self.update_incident)
        mcp.tool(self.get_incident)

    def create_incident(self, params: IncidentParams) -> IncidentResponse:
        """Creates a ServiceNow incident with caller auto-populated from authenticated user's token."""
        logger.info("create_incident called", short_description=params.short_description)

        ctx = request_auth.get()
        if not ctx or not ctx.okta_token:
            raise ValueError("Missing authentication context")

        try:
            token_payload = jwt.get_unverified_claims(ctx.okta_token)
            user_email = token_payload.get("sub")
            if not user_email:
                raise ValueError("Token missing 'sub' claim")
        except Exception as e:
            logger.error("Failed to extract email from token", error=str(e))
            raise ValueError(f"Cannot extract user email: {e}")

        logger.info("Resolved user from token", email=user_email)

        user_result = self.client.retrieve_records(
            "sys_user",
            {
                "sysparm_query": f"email={user_email}",
                "sysparm_fields": "sys_id,email,name",
                "sysparm_limit": "1",
            },
        )

        user_records = user_result.get("result", [])
        if not user_records:
            raise ValueError(f"No ServiceNow user found with email: {user_email}")

        caller_sys_id = user_records[0]["sys_id"]
        logger.info("Caller resolved", email=user_email, caller_sys_id=caller_sys_id)

        incident_fields = params.to_dict()
        incident_fields["caller_id"] = caller_sys_id

        result = self.client.create_record("incident", incident_fields)
        record = result["result"]
        sys_id = record["sys_id"]

        return IncidentResponse(
            number=record["number"],
            sys_id=sys_id,
            lighthouse_url=_build_lighthouse_url(self.client.config.instance, sys_id),
        )

    def update_incident(self, sys_id: str, params: IncidentUpdateParams) -> IncidentResponse:
        """Updates an existing incident. Only provide fields that need to change."""
        logger.info("update_incident called", sys_id=sys_id)

        result = self.client.update_record("incident", sys_id, params.to_dict())
        record = result["result"]

        return IncidentResponse(
            number=record["number"],
            sys_id=record["sys_id"],
            lighthouse_url=_build_lighthouse_url(self.client.config.instance, record["sys_id"]),
        )

    def get_incident(self, number: str) -> GetIncidentResponse:
        """Retrieves current status and assignment details for an incident by ticket number e.g. INC0012345."""
        if not re.match(r"^INC\d+$", number):
            raise ValueError(f"Invalid incident number format: {number}. Expected format: INC0012345")

        logger.info("get_incident called", number=number)

        result = self.client.retrieve_records(
            "incident",
            {
                "sysparm_query": f"number={number}",
                "sysparm_fields": "number,sys_id,short_description,incident_state,priority,assigned_to,assignment_group",
                "sysparm_display_value": "all",
                "sysparm_limit": "1",
            },
        )

        records = result.get("result", [])
        if not records:
            raise ValueError(f"No incident found with number: {number}")

        incident_record = records[0]
        sys_id = incident_record["sys_id"]["value"] if isinstance(incident_record["sys_id"], dict) else incident_record["sys_id"]

        return GetIncidentResponse(
            number=incident_record["number"]["value"] if isinstance(incident_record["number"], dict) else incident_record["number"],
            sys_id=sys_id,
            short_description=_display(incident_record.get("short_description")) or "",
            state=_display(incident_record.get("incident_state")) or "",
            priority=_display(incident_record.get("priority")) or "",
            assigned_to=_display(incident_record.get("assigned_to")),
            assignment_group=_display(incident_record.get("assignment_group")),
            lighthouse_url=_build_lighthouse_url(self.client.config.instance, sys_id),
        )
