import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

import digital_coworkers as routes
from middleware.rbac import Principal
from schemas import (
    CreateDigitalCoworkerRequest,
    DigitalCoworkerOrderItem,
    ReorderDigitalCoworkersRequest,
    UpdateDigitalCoworkerRequest,
)


COWORKER_ID = uuid.UUID("58679432-c4a7-442d-83bb-3a5bdec816b8")
NOW = datetime(2026, 10, 19, tzinfo=timezone.utc)


class _Result:
    def __init__(self, *, scalars=None, rows=None, scalar=None):
        self._scalars = list(scalars or [])
        self._rows = list(rows or [])
        self._scalar = scalar

    def scalars(self):
        return self

    def all(self):
        return self._scalars or self._rows

    def scalar_one_or_none(self):
        return self._scalar


def _principal(*, is_super_admin=False):
    return Principal(
        user_id=uuid.uuid4(),
        email="admin@okta.com",
        is_super_admin=is_super_admin,
        groups=[],
    )


def _coworker():
    return SimpleNamespace(
        category_id=COWORKER_ID,
        category_name="People",
        display_name="Poppy",
        slug="poppy",
        subtitle="Department: People Ops",
        capabilities=["Answer HR questions", "Guide policies"],
        status="active",
        display_order=1,
        logo_svg="<svg />",
        created_at=NOW,
        updated_at=NOW,
        deleted_at=None,
    )


def test_create_contract_normalizes_text_and_capabilities():
    request = CreateDigitalCoworkerRequest(
        category_name=" People ",
        display_name=" Poppy ",
        subtitle=" Department: People Ops ",
        capabilities=[" Answer HR questions ", "Guide policies"],
    )

    assert request.category_name == "People"
    assert request.display_name == "Poppy"
    assert request.subtitle == "Department: People Ops"
    assert request.capabilities == ["Answer HR questions", "Guide policies"]


@pytest.mark.parametrize(
    "payload",
    [
        {"display_name": "   "},
        {"display_name": "Poppy", "slug": "Not Valid"},
        {"display_name": "Poppy", "capabilities": ["Help", " help "]},
        {"display_name": "Poppy", "capabilities": ["x" * 201]},
        {"display_name": "Poppy", "capabilities": [str(i) for i in range(6)]},
    ],
)
def test_create_contract_rejects_invalid_metadata(payload):
    with pytest.raises(ValidationError):
        CreateDigitalCoworkerRequest(category_name="People", **payload)


def test_update_contract_allows_clearing_optional_subtitle_only():
    request = UpdateDigitalCoworkerRequest(subtitle=None)
    assert request.model_dump(exclude_unset=True) == {"subtitle": None}


def test_reorder_contract_rejects_duplicate_ids_and_display_orders():
    other_id = uuid.uuid4()
    with pytest.raises(ValidationError, match="IDs must be unique"):
        ReorderDigitalCoworkersRequest(
            items=[
                DigitalCoworkerOrderItem(id=COWORKER_ID, display_order=1),
                DigitalCoworkerOrderItem(id=COWORKER_ID, display_order=2),
            ]
        )
    with pytest.raises(ValidationError, match="display orders must be unique"):
        ReorderDigitalCoworkersRequest(
            items=[
                DigitalCoworkerOrderItem(id=COWORKER_ID, display_order=1),
                DigitalCoworkerOrderItem(id=other_id, display_order=1),
            ]
        )


def test_sanitize_svg_accepts_passive_vector_content():
    sanitized = routes.sanitize_svg(
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        b'<defs><linearGradient id="g"><stop offset="0" /></linearGradient></defs>'
        b'<path fill="url(#g)" d="M0 0h24v24H0z" /></svg>'
    )

    assert sanitized.startswith("<svg")
    assert "linearGradient" in sanitized
    assert "url(#g)" in sanitized
    assert 'width="48"' in sanitized
    assert 'height="48"' in sanitized
    assert 'viewBox="0 0 24 24"' in sanitized


@pytest.mark.parametrize(
    "svg",
    [
        b'<!DOCTYPE svg [<!ENTITY x "bad">]><svg>&x;</svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)" />',
        b'<svg xmlns="http://www.w3.org/2000/svg"><image href="https://example.com/a.png" /></svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg"><foreignObject /></svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg"><use href="data:image/svg+xml,bad" /></svg>',
    ],
)
def test_sanitize_svg_rejects_active_or_external_content(svg):
    with pytest.raises(ValueError):
        routes.sanitize_svg(svg)


def test_sanitize_svg_enforces_size_limit():
    with pytest.raises(ValueError, match="100 KB"):
        routes.sanitize_svg(b"x" * (routes.MAX_LOGO_BYTES + 1))


async def test_list_returns_computed_skill_count_without_skill_payloads():
    coworker = _coworker()
    skill_row = SimpleNamespace(
        category_id=COWORKER_ID,
        skill_count=1,
    )
    db = AsyncMock()
    db.execute.side_effect = [
        _Result(scalars=[coworker]),
        _Result(rows=[skill_row]),
    ]

    response = await routes.list_digital_coworkers(db=db, principal=_principal())

    assert response.total == 1
    assert response.items[0].display_name == "Poppy"
    assert response.items[0].skill_count == 1
    assert "skills" not in response.items[0].model_dump()
    assert response.items[0].has_logo is True
    assert db.execute.await_count == 2
    list_query = db.execute.await_args_list[0].args[0]
    assert "skill_category.status" in str(list_query.whereclause)
    count_query = db.execute.await_args_list[1].args[0]
    assert "skill.status" in str(count_query.whereclause)
    assert "active" in count_query.compile().params.values()


async def test_super_admin_list_includes_all_coworker_states():
    db = AsyncMock()
    db.execute.side_effect = [_Result(scalars=[]), _Result(rows=[])]

    await routes.list_digital_coworkers(
        db=db,
        principal=_principal(is_super_admin=True),
    )

    list_query = db.execute.await_args_list[0].args[0]
    assert "skill_category.status" not in str(list_query.whereclause)


async def test_non_admin_cannot_read_inactive_coworker():
    coworker = _coworker()
    coworker.status = "inactive"
    db = AsyncMock()
    db.execute.return_value = _Result(scalar=coworker)

    with pytest.raises(HTTPException) as exc_info:
        await routes.get_digital_coworker(
            coworker_id=COWORKER_ID,
            db=db,
            principal=_principal(),
        )

    assert exc_info.value.status_code == 404


async def test_create_sanitizes_logo_in_same_transaction(monkeypatch):
    audit = Mock()
    monkeypatch.setattr(routes, "audit", audit)
    db = Mock()
    db.execute = AsyncMock(
        side_effect=[
            _Result(scalar=None),
            _Result(rows=[]),
        ]
    )
    db.commit = AsyncMock()

    async def refresh(coworker):
        coworker.category_id = COWORKER_ID
        coworker.created_at = NOW
        coworker.updated_at = NOW

    db.refresh = AsyncMock(side_effect=refresh)
    request = CreateDigitalCoworkerRequest(
        category_name="People Operations",
        display_name="Poppy",
        capabilities=["Answer HR questions"],
        logo_svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" />',
    )

    await routes.create_digital_coworker(
        request=request,
        db=db,
        principal=_principal(is_super_admin=True),
    )

    coworker = db.add.call_args.args[0]
    assert 'width="48"' in coworker.logo_svg
    assert 'height="48"' in coworker.logo_svg
    db.commit.assert_awaited_once()
    assert "<svg" not in str(audit.call_args)


async def test_create_duplicate_emits_denied_audit_without_request_payload(monkeypatch):
    audit = Mock()
    monkeypatch.setattr(routes, "audit", audit)
    db = AsyncMock()
    db.execute.return_value = _Result(scalar=COWORKER_ID)
    request = CreateDigitalCoworkerRequest(
        category_name="People",
        display_name="Poppy",
        capabilities=["Sensitive admin-entered description"],
    )

    with pytest.raises(HTTPException) as exc_info:
        await routes.create_digital_coworker(
            request=request,
            db=db,
            principal=_principal(is_super_admin=True),
        )

    assert exc_info.value.status_code == 409
    audit.assert_called_once()
    args, kwargs = audit.call_args
    assert args[:2] == ("digital_coworker.create", "admin@okta.com")
    assert kwargs["result"] == "denied"
    assert kwargs["reason"] == "duplicate"
    assert kwargs["http_status"] == 409
    assert "Sensitive admin-entered description" not in str(audit.call_args)

    duplicate_query = db.execute.await_args.args[0]
    assert duplicate_query._limit_clause.value == 1


async def test_update_duplicate_probe_limits_cross_field_conflicts_to_one_row(monkeypatch):
    audit = Mock()
    monkeypatch.setattr(routes, "audit", audit)
    coworker = _coworker()
    db = AsyncMock()
    db.execute.side_effect = [
        _Result(scalar=coworker),
        _Result(scalar=uuid.uuid4()),
    ]

    with pytest.raises(HTTPException) as exc_info:
        await routes.update_digital_coworker(
            coworker_id=COWORKER_ID,
            request=UpdateDigitalCoworkerRequest(display_name="Poppy", slug="kota"),
            db=db,
            principal=_principal(is_super_admin=True),
        )

    assert exc_info.value.status_code == 409
    duplicate_query = db.execute.await_args_list[1].args[0]
    assert duplicate_query._limit_clause.value == 1
    db.rollback.assert_awaited_once()


async def test_invalid_svg_emits_denied_audit_without_svg_content(monkeypatch):
    audit = Mock()
    monkeypatch.setattr(routes, "audit", audit)
    malicious_svg = b"<svg><script>alert('private')</script></svg>"
    logo = SimpleNamespace(
        content_type="image/svg+xml",
        read=AsyncMock(return_value=malicious_svg),
        close=AsyncMock(),
    )

    with pytest.raises(HTTPException) as exc_info:
        await routes.upload_digital_coworker_logo(
            coworker_id=COWORKER_ID,
            logo=logo,
            db=AsyncMock(),
            principal=_principal(is_super_admin=True),
        )

    assert exc_info.value.status_code == 422
    audit.assert_called_once()
    assert audit.call_args.kwargs["reason"] == "invalid_svg"
    assert audit.call_args.kwargs["byte_count"] == len(malicious_svg)
    assert "private" not in str(audit.call_args)
    logo.close.assert_awaited_once()


def test_route_permission_matrix_and_no_delete_endpoint():
    operations = {
        (method, route.path): route for route in routes.router.routes for method in route.methods
    }

    assert ("DELETE", "/api/digital-coworkers/{coworker_id}") not in operations
    assert not any(method == "DELETE" for method, _path in operations)

    read_routes = [
        operations[("GET", "/api/digital-coworkers")],
        operations[("GET", "/api/digital-coworkers/{coworker_id}")],
        operations[("GET", "/api/digital-coworkers/{coworker_id}/logo")],
    ]
    write_routes = [
        operations[("POST", "/api/digital-coworkers")],
        operations[("PATCH", "/api/digital-coworkers/{coworker_id}")],
        operations[("PATCH", "/api/digital-coworkers/order")],
        operations[("PUT", "/api/digital-coworkers/{coworker_id}/logo")],
    ]

    for route in read_routes:
        assert routes._authenticated_only in [item.call for item in route.dependant.dependencies]
    for route in write_routes:
        assert routes._super_admin_only in [item.call for item in route.dependant.dependencies]
