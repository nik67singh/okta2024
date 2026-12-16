"""Integration tests for `rag_proxy` — RAG MCP client proxy.

Tests cover JWT token injection, MCP tool invocation, SSE response parsing,
error handling, and security checks for the UDP RAG integration.
"""

from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import OperationalError

from middleware.rbac import Deactivated, Principal, is_rag_admin_principal, is_udp_rag_admin
from rag_admin import _optional_principal, rag_access
from rag_proxy import call_rag_tool, require_rag_admin, _unwrap_tool_result


# ─────────────────────────────────────────────────────────────────────────────
# Access Control Tests
# ─────────────────────────────────────────────────────────────────────────────


def _principal(*, is_super_admin: bool, groups: list[str]) -> Principal:
    return Principal(
        user_id=uuid4(),
        email="user@example.com",
        is_super_admin=is_super_admin,
        groups=groups,
    )


class TestRagAdminGroupGate:
    """The Test-RAG rule: UDP_RAG_ADMIN_GROUP membership, regardless of super_admin role.

    The Super Admin role is not required for Test RAG. The group is required, and the
    trial-cohort group grants nothing here.
    """

    def test_admin_group_is_allowed_without_super_admin(self):
        principal = _principal(is_super_admin=False, groups=["udp-rag-test-admins"])
        assert is_udp_rag_admin(principal) is True

    def test_admin_group_with_super_admin_is_allowed(self):
        principal = _principal(is_super_admin=True, groups=["udp-rag-test-admins"])
        assert is_udp_rag_admin(principal) is True

    def test_super_admin_without_admin_group_is_denied(self):
        principal = _principal(is_super_admin=True, groups=["some-other-group"])
        assert is_udp_rag_admin(principal) is False

    def test_test_group_member_is_denied(self):
        """The trial cohort group grants nothing here — the tab is admins only."""
        principal = _principal(is_super_admin=True, groups=["udp-rag-test-users"])
        assert is_udp_rag_admin(principal) is False

    @pytest.mark.asyncio
    async def test_dependency_raises_403_for_non_admin(self):
        principal = _principal(is_super_admin=True, groups=["udp-rag-test-users"])
        with pytest.raises(HTTPException) as exc_info:
            await require_rag_admin(principal)
        assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_dependency_returns_principal_for_group_member(self):
        principal = _principal(is_super_admin=False, groups=["udp-rag-test-admins"])
        assert await require_rag_admin(principal) is principal


class TestUdpRagAdminDualGate:
    """UDP Data approve/reject rule: super_admin AND UDP_RAG_ADMIN_GROUP (BTGAI-2787).

    Both halves are required, so each is tested in isolation as well as together.
    """

    def test_super_admin_with_admin_group_is_allowed(self):
        principal = _principal(is_super_admin=True, groups=["udp-rag-test-admins"])
        assert is_rag_admin_principal(principal) is True

    def test_super_admin_without_admin_group_is_denied(self):
        principal = _principal(is_super_admin=True, groups=["some-other-group"])
        assert is_rag_admin_principal(principal) is False

    def test_admin_group_without_super_admin_is_denied(self):
        principal = _principal(is_super_admin=False, groups=["udp-rag-test-admins"])
        assert is_rag_admin_principal(principal) is False

    def test_no_flag_can_disable_the_gate(self):
        """UDP_RAG_REQUIRE_GROUP defaulting to false everywhere caused BTGAI-2787.

        The gate is unconditional now; assert the flag is gone so it cannot return
        as a way to switch authorization off.
        """
        import config

        assert not hasattr(config, "UDP_RAG_REQUIRE_GROUP")


class TestOptionalPrincipal:
    """`/api/rag/access` is the UI's capability probe, so it must always answer."""

    @staticmethod
    def _request():
        request = MagicMock()
        request.headers = {"authorization": "Bearer token"}
        return request

    @pytest.mark.asyncio
    async def test_database_failure_degrades_to_anonymous(self):
        """A DB error must not 500 the probe — resolve_principal reads and provisions rows."""
        with patch(
            "rag_admin.resolve_principal", side_effect=OperationalError("stmt", {}, Exception())
        ):
            assert await _optional_principal(self._request(), db=MagicMock()) is None

    @pytest.mark.asyncio
    async def test_deactivated_user_is_not_authenticated(self):
        with patch("rag_admin.resolve_principal", side_effect=Deactivated("user is disabled")):
            assert await _optional_principal(self._request(), db=MagicMock()) is None


class TestRagAccessProbe:
    """`isAdmin` must match the group-only gate the routes enforce (BTGAI-3923)."""

    @pytest.mark.asyncio
    async def test_group_member_without_super_admin_is_admin(self):
        principal = _principal(is_super_admin=False, groups=["udp-rag-test-admins"])
        body = await rag_access(principal)
        assert body["authenticated"] is True
        assert body["isAdmin"] is True

    @pytest.mark.asyncio
    async def test_super_admin_outside_admin_group_is_not_admin(self):
        principal = _principal(is_super_admin=True, groups=["some-other-group"])
        body = await rag_access(principal)
        assert body["authenticated"] is True
        assert body["isAdmin"] is False

    @pytest.mark.asyncio
    async def test_anonymous_caller_is_not_admin(self):
        body = await rag_access(None)
        assert body["authenticated"] is False
        assert body["isAdmin"] is False


# ─────────────────────────────────────────────────────────────────────────────
# Response Parsing Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestResponseParsing:
    """Tests for SSE and JSON-RPC response parsing"""

    def test_unwrap_tool_result_error_raises(self):
        """_unwrap_tool_result() raises HTTPException on error."""
        # Verify errors are converted to HTTPException
        envelope = {
            "jsonrpc": "2.0",
            "id": 1,
            "error": {
                "code": -32700,
                "message": "Parse error",
                "data": "Something went wrong",
            },
        }

        with pytest.raises(HTTPException) as exc_info:
            _unwrap_tool_result(envelope)

        assert exc_info.value.status_code == 502
        assert "Parse error" in exc_info.value.detail or "RAG" in exc_info.value.detail

    def test_unwrap_tool_result_missing_result_and_error_raises(self):
        """_unwrap_tool_result() raises if neither result nor error present."""
        # Verify malformed responses raise error
        envelope = {"jsonrpc": "2.0", "id": 1}

        with pytest.raises((KeyError, HTTPException)):
            _unwrap_tool_result(envelope)


# ─────────────────────────────────────────────────────────────────────────────
# Error Handling Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestErrorHandling:
    """Tests for error scenarios"""

    @pytest.mark.asyncio
    async def test_call_rag_tool_service_not_configured(self):
        """call_rag_tool() returns 503 if UDP_RAG_SERVICE_URL not configured."""
        with patch("rag_proxy.UDP_RAG_SERVICE_URL", ""):
            with pytest.raises(HTTPException) as exc_info:
                await call_rag_tool("search", {"query": "test"}, raw_user_token="token")

            assert exc_info.value.status_code == 503


