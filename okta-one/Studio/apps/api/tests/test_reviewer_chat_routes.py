import uuid

import httpx
import pytest
from fastapi import HTTPException, Request
from pydantic import ValidationError

import reviewer_chat_routes as routes
from middleware.rbac import Principal


ACTIVE_ID = uuid.UUID("10000000-0000-4000-8000-000000000001")
CLONE_ID = uuid.UUID("10000000-0000-4000-8000-000000000002")
OTHER_ID = uuid.UUID("10000000-0000-4000-8000-000000000003")


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _Db:
    def __init__(self, rows):
        self.rows = rows

    async def execute(self, _query):
        return _Result(self.rows)


def _principal(*, reviewer=True, assumed_role=None):
    return Principal(
        user_id=uuid.uuid4(),
        email="reviewer@okta.com",
        is_super_admin=False,
        is_reviewer=reviewer,
        groups=[],
        assumed_role=assumed_role,
    )


def _request(cookie=True):
    headers = [(b"cookie", b"okta1_session=test-session")] if cookie else []
    return Request({"type": "http", "method": "POST", "path": "/", "headers": headers})


@pytest.mark.asyncio
async def test_eligible_pool_prefers_staging_clone_over_active_source():
    db = _Db(
        [
            (ACTIVE_ID, "active", None),
            (CLONE_ID, "staging", ACTIVE_ID),
            (OTHER_ID, "active", None),
        ]
    )

    assert await routes._eligible_skill_ids(db) == [str(CLONE_ID), str(OTHER_ID)]


@pytest.mark.asyncio
async def test_eligible_pool_keeps_active_source_when_clone_is_not_returned():
    db = _Db([(ACTIVE_ID, "active", None), (OTHER_ID, "active", None)])

    assert await routes._eligible_skill_ids(db) == [str(ACTIVE_ID), str(OTHER_ID)]


def test_reviewer_gate_allows_real_reviewer_and_skill_sme_assumption_only():
    routes._require_reviewer(_principal())
    routes._require_reviewer(_principal(reviewer=False, assumed_role="skill_sme"))

    with pytest.raises(HTTPException) as denied:
        routes._require_reviewer(_principal(reviewer=False))
    assert denied.value.status_code == 403


def test_okta_one_cookie_is_required_and_never_returned_in_a_body():
    with pytest.raises(HTTPException) as missing:
        routes._okta_one_headers(_request(cookie=False), accept="application/json")
    assert missing.value.status_code == 428

    headers = routes._okta_one_headers(_request(), accept="application/json")
    assert headers["Cookie"] == "okta1_session=test-session"
    assert headers["X-Okta-One-Traffic"] == "organic_testers"


def test_okta_one_headers_do_not_forward_untrusted_browser_headers_or_cookies():
    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/",
            "headers": [
                (b"authorization", b"Bearer browser-controlled"),
                (b"cookie", b"other=private; okta1_session=reviewer-session"),
                (b"x-okta-one-client", b"spoofed-client"),
            ],
        }
    )

    headers = routes._okta_one_headers(request, accept="application/json")

    assert headers["Cookie"] == "okta1_session=reviewer-session"
    assert headers["X-Okta-One-Client"] == "studio-api"
    assert "Authorization" not in headers
    assert "other=private" not in headers["Cookie"]


@pytest.mark.asyncio
async def test_create_thread_calculates_and_sends_server_owned_skill_ids(monkeypatch):
    captured = {}

    class _Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            pass

        async def post(self, url, *, headers, json):
            captured.update(url=url, headers=headers, json=json)
            return httpx.Response(
                200,
                json={"thread_id": "00000000-0000-0000-0000-000000000001"},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(routes, "LANGGRAPH_EVAL_URL", "http://okta-one.test/api")
    monkeypatch.setattr(routes.httpx, "AsyncClient", _Client)
    db = _Db(
        [
            (ACTIVE_ID, "active", None),
            (CLONE_ID, "staging", ACTIVE_ID),
            (OTHER_ID, "active", None),
        ]
    )

    response = await routes.create_reviewer_thread(
        routes.ReviewerThreadRequest(prompt="  Test benefits  "),
        _request(),
        _principal(),
        db,
    )

    assert str(response.thread_id) == "00000000-0000-0000-0000-000000000001"
    assert captured["url"] == "http://okta-one.test/api/v1/langgraph/threads"
    assert captured["json"] == {
        "prompt": "Test benefits",
        "pinned_skill_ids": [str(CLONE_ID), str(OTHER_ID)],
    }
    assert "Authorization" not in captured["headers"]


@pytest.mark.asyncio
async def test_create_thread_fails_closed_when_no_eligible_skills(monkeypatch):
    monkeypatch.setattr(routes, "LANGGRAPH_EVAL_URL", "http://okta-one.test/api")

    with pytest.raises(HTTPException) as unavailable:
        await routes.create_reviewer_thread(
            routes.ReviewerThreadRequest(prompt="hello"),
            _request(),
            _principal(),
            _Db([]),
        )

    assert unavailable.value.status_code == 409


def test_reviewer_requests_reject_browser_supplied_skill_ids():
    with pytest.raises(ValidationError):
        routes.ReviewerThreadRequest(prompt="hello", pinned_skill_ids=[str(ACTIVE_ID)])
    with pytest.raises(ValidationError):
        routes.ReviewerRunRequest(message="hello", pinned_skill_ids=[str(ACTIVE_ID)])


@pytest.mark.asyncio
async def test_stream_run_recalculates_skill_ids_and_relays_sse(monkeypatch):
    captured = {}

    class _Client:
        def __init__(self, **_kwargs):
            pass

        def build_request(self, method, url, *, headers, json):
            captured.update(url=url, headers=headers, json=json)
            return httpx.Request(method, url, headers=headers, json=json)

        async def send(self, request, *, stream):
            assert stream is True
            return httpx.Response(
                200,
                content=b"event: values\ndata: {}\n\n",
                headers={"content-type": "text/event-stream"},
                request=request,
            )

        async def aclose(self):
            pass

    monkeypatch.setattr(routes, "LANGGRAPH_EVAL_URL", "http://okta-one.test/api")
    monkeypatch.setattr(routes.httpx, "AsyncClient", _Client)
    db = _Db(
        [
            (ACTIVE_ID, "active", None),
            (CLONE_ID, "staging", ACTIVE_ID),
            (OTHER_ID, "active", None),
        ]
    )

    response = await routes.stream_reviewer_run(
        uuid.UUID("01a18278-444b-7283-8e2b-e3585a6b599e"),
        routes.ReviewerRunRequest(
            message="submit",
            form_values={"environment": "staging"},
        ),
        _request(),
        _principal(),
        db,
    )
    body = b"".join([chunk async for chunk in response.body_iterator])

    assert body == b"event: values\ndata: {}\n\n"
    assert captured["url"].endswith(
        "/api/v2/langgraph/threads/01a18278-444b-7283-8e2b-e3585a6b599e/runs/stream"
    )
    assert captured["json"] == {
        "message": "submit",
        "pinned_skill_ids": [str(CLONE_ID), str(OTHER_ID)],
        "form_values": {"environment": "staging"},
    }


@pytest.mark.asyncio
async def test_stream_run_preserves_upstream_thread_ownership_denial(monkeypatch):
    closed = False

    class _Client:
        def __init__(self, **_kwargs):
            pass

        def build_request(self, method, url, *, headers, json):
            return httpx.Request(method, url, headers=headers, json=json)

        async def send(self, request, *, stream):
            assert stream is True
            return httpx.Response(
                403,
                json={"detail": "Thread does not belong to the authenticated user"},
                request=request,
            )

        async def aclose(self):
            nonlocal closed
            closed = True

    monkeypatch.setattr(routes, "LANGGRAPH_EVAL_URL", "http://okta-one.test/api")
    monkeypatch.setattr(routes.httpx, "AsyncClient", _Client)

    response = await routes.stream_reviewer_run(
        uuid.UUID("01a18278-444b-7283-8e2b-e3585a6b599e"),
        routes.ReviewerRunRequest(message="hello"),
        _request(),
        _principal(),
        _Db([(ACTIVE_ID, "active", None)]),
    )

    assert response.status_code == 403
    assert response.body == b'{"detail":"Thread does not belong to the authenticated user"}'
    assert closed is True
