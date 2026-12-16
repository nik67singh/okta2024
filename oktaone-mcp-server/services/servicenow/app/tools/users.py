import re

import structlog
from pydantic import BaseModel, Field
from fastmcp import FastMCP

logger = structlog.get_logger(__name__)


class UserResponse(BaseModel):
    sys_id: str = Field(description="ServiceNow internal user ID — use as caller_id in create_incident")
    email: str = Field(description="User's email address")
    display_name: str = Field(description="User's full name")


class UserTools:
    def __init__(self, client) -> None:
        self.client = client

    def register(self, mcp: FastMCP) -> None:
        mcp.tool(self.lookup_user_by_email)

    def lookup_user_by_email(self, email: str) -> UserResponse:
        """Looks up a ServiceNow user by email to get their sys_id."""
        if not re.match(r"^[^@\s^|&]+@[^@\s^|&]+\.[^@\s^|&]+$", email):
            raise ValueError(f"Invalid email format: {email}")

        logger.info("lookup_user_by_email called", email=email)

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

        user_record = records[0]
        return UserResponse(
            sys_id=user_record["sys_id"],
            email=user_record["email"],
            display_name=user_record["name"],
        )
