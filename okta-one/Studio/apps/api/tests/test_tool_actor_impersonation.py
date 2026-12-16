"""Regression tests for BTGAI-2753 / BTVULN-939 (Identity Impersonation via
Client-Controlled Actor Field on Unauthenticated Endpoints).

The vulnerable pattern was:

    current_user = extract_user_email_from_jwt(authorization) or request_body.currentUser or "system"

An unauthenticated caller could set `currentUser` in the request body and have it
land in the `last_modified_user` audit column for create_tool/update_tool/delete_tool.
The fix: those routes now require Depends(_super_admin_only) and derive the actor
exclusively from `principal.email` (server-resolved from the verified JWT); the
`currentUser` request field has been removed from `UpdateToolRequest` entirely so it
cannot regress into use.

These tests assert:
  1. The persisted `last_modified_user` always matches the authenticated principal,
     never anything from the request body.
  2. `UpdateToolRequest` no longer accepts a `currentUser` field at all.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from schemas import CreateToolRequest, UpdateToolRequest
from tools import create_tool, delete_tool, update_tool

_TOOL_ID = "11111111-1111-1111-1111-111111111111"


def _mock_db_for_create() -> AsyncMock:
    """A session for create_tool: the schema probe says the BTGAI-3671 columns exist, and the
    re-select after the INSERT returns ORM-shaped rows built from what was inserted."""
    db = AsyncMock()
    db.run_sync.return_value = True
    inserted: list = []

    async def _execute(statement, params=None):
        result = MagicMock()
        if params is not None:  # insert(Tool), rows
            inserted.extend(params)
            return result
        result.scalars.return_value.all.return_value = [
            MagicMock(**{**row, "last_modified_date": None})
            for row in inserted
        ]
        return result

    db.execute.side_effect = _execute
    db.inserted_rows = inserted
    return db


def _mock_db_for_update() -> AsyncMock:
    db = AsyncMock()
    existing_tool = MagicMock(tool_id=uuid.UUID(_TOOL_ID), deleted_at=None)
    select_result = MagicMock()
    select_result.scalar_one_or_none.return_value = existing_tool
    refreshed_result = MagicMock()
    refreshed_result.scalar_one.return_value = MagicMock(
        tool_id=uuid.UUID(_TOOL_ID),
        tool_server_name="tool",
        tool_name=None,
        tool_description=None,
        input_schema=None,
        tool_server_url="https://example.com/mcp",
        aws_secret_name=None,
        status="active",
        auth_method="none",
        last_modified_date=None,
        last_modified_user="real.admin@okta.com",
    )
    db.execute.side_effect = [select_result, None, refreshed_result]
    return db


class TestActorDerivedFromPrincipal:
    @pytest.mark.asyncio
    async def test_create_tool_ignores_client_supplied_actor(self):
        principal = MagicMock(email="real.admin@okta.com")
        db = _mock_db_for_create()
        input_schema = {
            "type": "object",
            "properties": {"query": {"type": "string"}},
        }
        req = CreateToolRequest(
            mcpUrl="https://example.com/mcp",
            mcpServerName="tool",
            toolNames=["search"],
            toolDetails=[
                {
                    "name": "search",
                    "description": "Search for records",
                    "inputSchema": input_schema,
                }
            ],
        )

        await create_tool(req, principal=principal, db=db)

        [persisted_tool] = db.inserted_rows
        assert persisted_tool["last_modified_user"] == "real.admin@okta.com"
        assert persisted_tool["tool_description"] == "Search for records"
        assert persisted_tool["input_schema"] == input_schema

    @pytest.mark.asyncio
    async def test_create_tool_stores_the_okta_agent_delegated_auth_method(self):
        db = _mock_db_for_create()
        req = CreateToolRequest(
            mcpUrl="https://marketing.example.com/mcp",
            mcpServerName="marketing_os",
            toolNames=["get_email_performance"],
            authMethod="okta_agent_delegated",
        )
        principal = MagicMock(email="admin@okta.com")

        with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]):
            response = await create_tool(req, principal=principal, db=db)

        assert db.inserted_rows[0]["auth_method"] == "okta_agent_delegated"
        assert db.inserted_rows[0]["aws_secret_name"] is None
        assert response.authMethod == "okta_agent_delegated"

    @pytest.mark.asyncio
    async def test_create_tool_persists_each_selected_tool_with_its_metadata(self):
        principal = MagicMock(email="real.admin@okta.com")
        db = _mock_db_for_create()
        req = CreateToolRequest(
            mcpUrl="https://example.com/mcp",
            mcpServerName="example",
            toolNames=["search", "create_ticket"],
            toolDetails=[
                {
                    "name": "search",
                    "description": "Search records",
                    "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}},
                },
                {
                    "name": "create_ticket",
                    "description": "Create a ticket",
                    "inputSchema": {"type": "object", "properties": {"title": {"type": "string"}}},
                },
            ],
        )

        response = await create_tool(req, principal=principal, db=db)

        persisted_tools = db.inserted_rows
        assert [tool["tool_name"] for tool in persisted_tools] == ["search", "create_ticket"]
        assert [tool["tool_description"] for tool in persisted_tools] == [
            "Search records",
            "Create a ticket",
        ]
        assert persisted_tools[0]["input_schema"]["properties"] == {"query": {"type": "string"}}
        assert persisted_tools[1]["input_schema"]["properties"] == {"title": {"type": "string"}}
        assert response.toolNames == ["search", "create_ticket"]
        assert response.toolCount == 2

    @pytest.mark.asyncio
    async def test_update_rejects_multiple_tool_names_in_one_row(self):
        principal = MagicMock(email="real.admin@okta.com")
        req = UpdateToolRequest(toolNames=["search", "create_ticket"])

        with pytest.raises(HTTPException) as exc:
            await update_tool(_TOOL_ID, req, principal=principal, db=AsyncMock())

        assert exc.value.status_code == 400
        assert exc.value.detail == "A tool row can only be updated with one tool name"

    @pytest.mark.asyncio
    async def test_update_tool_ignores_client_supplied_actor(self):
        principal = MagicMock(email="real.admin@okta.com")
        db = _mock_db_for_update()
        req = UpdateToolRequest(status="disabled")

        await update_tool(_TOOL_ID, req, principal=principal, db=db)

        update_call = db.execute.call_args_list[1]
        update_stmt = update_call.args[0]
        assert update_stmt.compile().params["last_modified_user"] == "real.admin@okta.com"

    @pytest.mark.asyncio
    async def test_delete_tool_ignores_client_supplied_actor(self):
        principal = MagicMock(email="real.admin@okta.com")
        db = AsyncMock()
        existing_tool = MagicMock(tool_id=uuid.UUID(_TOOL_ID), deleted_at=None)
        select_result = MagicMock()
        select_result.scalar_one_or_none.return_value = existing_tool
        db.execute.side_effect = [select_result, None]

        await delete_tool(_TOOL_ID, principal=principal, db=db)

        update_call = db.execute.call_args_list[1]
        update_stmt = update_call.args[0]
        assert update_stmt.compile().params["last_modified_user"] == "real.admin@okta.com"


class TestCurrentUserFieldRemoved:
    def test_update_tool_request_has_no_current_user_field(self):
        req = UpdateToolRequest(status="disabled")
        assert not hasattr(req, "currentUser")
        assert "currentUser" not in UpdateToolRequest.model_fields

    def test_update_tool_request_silently_drops_unknown_current_user(self):
        """Pydantic ignores unknown fields by default — a client that still sends
        `currentUser` (e.g. a stale frontend build) must not error, and must not
        result in the value being usable anywhere."""
        req = UpdateToolRequest.model_validate(
            {"status": "disabled", "currentUser": "attacker@okta.com"}
        )
        assert not hasattr(req, "currentUser")


class TestToolMutationsAreAudited:
    """create/update/delete used to write a plain log line; they now emit `audit` events."""

    @pytest.mark.asyncio
    async def test_create_tool_emits_an_audit_event(self):
        principal = MagicMock(email="real.admin@okta.com")
        req = CreateToolRequest(mcpUrl="https://example.com/mcp", mcpServerName="tool")

        with patch("tools.audit") as audit_mock:
            await create_tool(req, principal=principal, db=_mock_db_for_create())

        audit_mock.assert_called_once()
        args, kwargs = audit_mock.call_args
        assert args == ("tool.create", "real.admin@okta.com")
        assert kwargs["target_type"] == "tool"
        assert kwargs["tools_audit"] is True

    @pytest.mark.asyncio
    async def test_update_tool_audits_field_names_but_not_values(self):
        principal = MagicMock(email="real.admin@okta.com")
        req = UpdateToolRequest(mcpUrl="https://example.com/secret-path", status="disabled")

        with patch("tools.audit") as audit_mock:
            await update_tool(_TOOL_ID, req, principal=principal, db=_mock_db_for_update())

        args, kwargs = audit_mock.call_args
        assert args == ("tool.update", "real.admin@okta.com")
        assert kwargs["changed_fields"] == ["status", "tool_server_url"]
        assert "secret-path" not in repr(audit_mock.call_args)

    @pytest.mark.asyncio
    async def test_delete_tool_emits_an_audit_event(self):
        principal = MagicMock(email="real.admin@okta.com")
        db = AsyncMock()
        found = MagicMock()
        found.scalar_one_or_none.return_value = MagicMock()
        db.execute.side_effect = [found, None]

        with patch("tools.audit") as audit_mock:
            await delete_tool(_TOOL_ID, principal=principal, db=db)

        args, kwargs = audit_mock.call_args
        assert args == ("tool.delete", "real.admin@okta.com")
        assert kwargs["target_id"] == _TOOL_ID

    @pytest.mark.asyncio
    async def test_a_missing_tool_is_not_audited(self):
        principal = MagicMock(email="real.admin@okta.com")
        db = AsyncMock()
        missing = MagicMock()
        missing.scalar_one_or_none.return_value = None
        db.execute.side_effect = [missing]

        with patch("tools.audit") as audit_mock, pytest.raises(Exception):
            await delete_tool(_TOOL_ID, principal=principal, db=db)

        audit_mock.assert_not_called()
