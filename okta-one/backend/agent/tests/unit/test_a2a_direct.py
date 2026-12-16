from unittest.mock import AsyncMock, Mock

import pytest
from a2a.types import AgentCard, Message, Part, StreamResponse, Task, TaskState, TaskStatus
from google.protobuf.json_format import ParseDict

from agent_core.services.a2a.client import (
    A2AClient,
    A2ACompleted,
    A2AInterrupted,
)

CONFIG = {
    "agent_card_url": "https://remote.example",
    "request_auth": {"method": "none"},
    "agent_card_auth": {"method": "none"},
}


@pytest.fixture
def a2a_client():
    return A2AClient(auth_resolver=AsyncMock())


@pytest.fixture
def cache_context():
    return {
        "user_id": "first-user",
        "thread_id": "first-conversation",
        "skill_id": "first-agent",
        "agent_name": "dex",
        "ref_id": "shared-ref",
        "access_token": "same-token",
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("auth_user", [{"identity": "verified-user"}, Mock(identity="verified-user"), None])
async def test_node_uses_authenticated_cache_identity(auth_user):
    from types import SimpleNamespace

    from agent_core.graph.nodes.a2a_node import A2ANode

    client = AsyncMock()
    client.send_message.return_value = A2ACompleted("done")
    await A2ANode(client)(
        {
            "question": "request",
            "thread_id": "caller-supplied-thread",
            "active_skill": {"skill_id": "travel"},
            "a2a_config": CONFIG,
        },
        config={
            "configurable": {
                "langgraph_auth_user": auth_user,
                "thread_id": "platform-thread",
                "__access_token": "user-token",
            }
        },
        runtime=SimpleNamespace(context={"user_id": "caller-supplied-user", "ref_id": "ref"}),
    )

    context = client.send_message.call_args.args[2]
    assert context["user_id"] == ("verified-user" if auth_user is not None else None)
    assert context["thread_id"] == "platform-thread"
    assert context["skill_id"] == "travel"


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["none", "m2m_auth0", "api_key", "okta_bearer", "okta_workload"])
@pytest.mark.parametrize("boundary", ["user_id", "thread_id", "skill_id", "agent_name", "ref_id", "access_token"])
async def test_card_cache_isolated_by_user_conversation_and_agent(
    monkeypatch, a2a_client, cache_context, method, boundary
):
    from agent_core.services.a2a import client as module

    discover = AsyncMock(side_effect=[AgentCard(name="First scope"), AgentCard(name="Second scope")])
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", discover)
    config = {**CONFIG, "agent_card_auth": {"method": method}}

    first = await a2a_client.get_agent_card(config, cache_context)
    assert await a2a_client.get_agent_card(config, cache_context) == first
    discover.assert_awaited_once()

    second = await a2a_client.get_agent_card(config, {**cache_context, boundary: "second-scope"})
    assert second.name == "Second scope"
    assert discover.await_count == 2
    assert "same-token" not in repr(a2a_client._card_cache._data)


@pytest.mark.asyncio
async def test_public_card_is_cached_for_900_seconds(monkeypatch, cache_context):
    from agent_core.services.a2a import client as module

    clock = Mock(return_value=0)
    discover = AsyncMock(return_value=AgentCard(name="Remote"))
    monkeypatch.setattr("agent_core.utils.cache.time.time", clock)
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", discover)
    config = {**CONFIG, "agent_card_url": "https://cache.example"}
    client = A2AClient(auth_resolver=AsyncMock())

    first = await client.get_agent_card(config, cache_context)
    clock.return_value = 899
    assert await client.get_agent_card(config, cache_context) == first
    discover.assert_awaited_once()

    clock.return_value = 900
    await client.get_agent_card(config, cache_context)
    assert discover.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["okta_bearer", "okta_workload"])
async def test_authenticated_card_cache_is_session_scoped(monkeypatch, method, a2a_client, cache_context):
    from agent_core.services.a2a import client as module

    discover = AsyncMock(side_effect=[AgentCard(name="First user"), AgentCard(name="Second user")])
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", discover)
    config = {**CONFIG, "agent_card_auth": {"method": method}}
    context = {**cache_context, "ref_id": "first-session", "access_token": "user-token"}

    first = await a2a_client.get_agent_card(config, context)
    assert await a2a_client.get_agent_card(config, context) == first
    discover.assert_awaited_once()
    second = await a2a_client.get_agent_card(config, {**context, "ref_id": "second-session"})
    assert second.name == "Second user"
    assert discover.await_count == 2
    assert "user-token" not in repr(a2a_client._card_cache._data)


@pytest.mark.asyncio
async def test_authenticated_card_without_session_is_not_cached(monkeypatch, a2a_client):
    from agent_core.services.a2a import client as module

    discover = AsyncMock(return_value=AgentCard())
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", discover)
    config = {**CONFIG, "agent_card_auth": {"method": "okta_bearer"}}
    context = {"access_token": "user-token"}

    await a2a_client.get_agent_card(config, context)
    await a2a_client.get_agent_card(config, context)
    assert discover.await_count == 2
    assert not a2a_client._card_cache._data


@pytest.mark.asyncio
async def test_expired_card_is_not_used_when_refresh_fails(monkeypatch, a2a_client, cache_context):
    from agent_core.services.a2a import client as module

    clock = Mock(return_value=0)
    discover = AsyncMock(return_value=AgentCard(name="Old card"))
    monkeypatch.setattr("agent_core.utils.cache.time.time", clock)
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", discover)
    await a2a_client.get_agent_card(CONFIG, cache_context)

    clock.return_value = 900
    discover.side_effect = RuntimeError("Discovery unavailable")
    with pytest.raises(RuntimeError, match="Discovery unavailable"):
        await a2a_client.get_agent_card(CONFIG, cache_context)
    assert not a2a_client._card_cache._data


@pytest.mark.asyncio
@pytest.mark.parametrize("missing", ["user_id", "thread_id", "skill_id", "access_token"])
async def test_incomplete_identity_never_reads_or_writes_card_cache(
    monkeypatch, a2a_client, cache_context, missing
):
    from agent_core.services.a2a import client as module

    discover = AsyncMock(side_effect=[AgentCard(name="Scoped"), AgentCard(name="Unscoped"), AgentCard(name="Unscoped")])
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", discover)
    await a2a_client.get_agent_card(CONFIG, cache_context)
    context = {**cache_context, missing: None}

    assert (await a2a_client.get_agent_card(CONFIG, context)).name == "Unscoped"
    assert (await a2a_client.get_agent_card(CONFIG, context)).name == "Unscoped"
    assert (await a2a_client.get_agent_card(CONFIG, cache_context)).name == "Scoped"
    assert discover.await_count == 3
    assert len(a2a_client._card_cache._data) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [
        {"agent_card_url": "https://another.example"},
        {"agent_card_auth": {"method": "api_key"}},
        {"agent_card_auth": {"method": "none", "ref_id_name": "another-connector"}},
        {"request_auth": {"method": "okta_bearer"}},
        {"request_auth": {"method": "none", "ref_id_name": "another-connector"}},
        {"aws_secret_name": "another-secret"},
    ],
)
async def test_card_cache_isolated_by_connection_configuration(
    monkeypatch, a2a_client, cache_context, change
):
    from agent_core.services.a2a import client as module

    discover = AsyncMock(side_effect=[AgentCard(name="Original"), AgentCard(name="Changed")])
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", discover)
    await a2a_client.get_agent_card(CONFIG, cache_context)
    changed = await a2a_client.get_agent_card({**CONFIG, **change}, cache_context)
    assert changed.name == "Changed"
    assert discover.await_count == 2


@pytest.mark.asyncio
async def test_callers_cannot_mutate_cached_agent_card(monkeypatch, a2a_client, cache_context):
    from agent_core.services.a2a import client as module

    card = ParseDict(
        {"name": "Original", "supportedInterfaces": [{"url": "https://remote.example/a2a"}]},
        AgentCard(),
    )
    discover = AsyncMock(return_value=card)
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", discover)
    first = await a2a_client.get_agent_card(CONFIG, cache_context)
    first.name = "Changed"
    first.supported_interfaces[0].url = "https://unsafe.example"

    second = await a2a_client.get_agent_card(CONFIG, cache_context)
    assert second.name == "Original"
    assert second.supported_interfaces[0].url == "https://remote.example/a2a"
    second.supported_interfaces[0].url = "https://unsafe.example"
    third = await a2a_client.get_agent_card(CONFIG, cache_context)
    assert third.supported_interfaces[0].url == "https://remote.example/a2a"
    discover.assert_awaited_once()


@pytest.mark.asyncio
async def test_concurrent_card_requests_keep_separate_scopes(monkeypatch, a2a_client, cache_context):
    import asyncio

    from agent_core.services.a2a import client as module

    ready = asyncio.Event()
    started = []

    async def headers(skill_config, auth, context):
        return {"x-test-user": context["user_id"]}

    async def discover(resolver):
        user_id = resolver.httpx_client.headers["x-test-user"]
        started.append(user_id)
        if len(started) == 2:
            ready.set()
        await ready.wait()
        return AgentCard(name=user_id)

    monkeypatch.setattr(a2a_client, "_headers", headers)
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", discover)
    second_context = {**cache_context, "user_id": "second-user"}
    async with asyncio.timeout(2):
        first, second = await asyncio.gather(
            a2a_client.get_agent_card(CONFIG, cache_context),
            a2a_client.get_agent_card(CONFIG, second_context),
        )
    assert first.name == "first-user"
    assert second.name == "second-user"
    assert (await a2a_client.get_agent_card(CONFIG, cache_context)).name == "first-user"
    assert (await a2a_client.get_agent_card(CONFIG, second_context)).name == "second-user"
    assert len(started) == 2


@pytest.mark.asyncio
async def test_shared_resolver_reuses_m2m_token(monkeypatch):
    from agent_core.services.a2a import client as module
    from agent_core.services.auth0_token_manager import Auth0TokenManager
    from agent_core.services.tools.tool_auth import ToolAuthResolver

    token_manager = Auth0TokenManager(secrets_manager=Mock())
    token_manager.force_refresh = False
    fetch_token = AsyncMock(return_value="m2m-token")
    monkeypatch.setattr(token_manager, "_get_credentials", AsyncMock(return_value={}))
    monkeypatch.setattr(token_manager, "_request_token", fetch_token)
    resolver = ToolAuthResolver(token_manager=token_manager, workload_manager=Mock())
    client = A2AClient(auth_resolver=resolver)
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", AsyncMock(return_value=AgentCard()))
    config = {
        **CONFIG,
        "agent_card_auth": {"method": "m2m_auth0"},
        "request_auth": {"method": "m2m_auth0"},
        "aws_secret_name": "remote-secret",
    }

    await client.get_agent_card(config, {})
    for _ in range(2):
        headers = await client._headers(config, config["request_auth"], {})
        assert headers["Authorization"] == "Bearer m2m-token"
    fetch_token.assert_awaited_once()
    assert "m2m-token" not in repr(client._card_cache._data)


def _remote_returns(monkeypatch, response):
    from agent_core.services.a2a import client as module

    async def send(request):
        yield response

    sdk = AsyncMock()
    sdk.send_message = send
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(A2AClient, "get_agent_card", AsyncMock(return_value=AgentCard()))
    monkeypatch.setattr(module, "create_client", AsyncMock(return_value=sdk))


@pytest.mark.asyncio
async def test_completes_from_message_and_completed_task(monkeypatch, a2a_client):
    message = Message(parts=[Part(text="answer")])
    _remote_returns(monkeypatch, StreamResponse(message=message))
    assert await a2a_client.send_message("q", CONFIG, {}) == A2ACompleted("answer")
    task = Task(
        id="task",
        context_id="context",
        status=TaskStatus(state=TaskState.TASK_STATE_COMPLETED, message=message),
    )
    _remote_returns(monkeypatch, StreamResponse(task=task))
    assert await a2a_client.send_message("q", CONFIG, {}) == A2ACompleted("answer", "context")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("remote_state", "interruption"),
    [
        (TaskState.TASK_STATE_INPUT_REQUIRED, "input_required"),
        (TaskState.TASK_STATE_AUTH_REQUIRED, "auth_required"),
    ],
)
async def test_input_required_and_auth_required(monkeypatch, remote_state, interruption, a2a_client):
    task = Task(
        id="task",
        context_id="context",
        status=TaskStatus(
            state=remote_state,
            message=Message(parts=[Part(text="Which date?")]),
        ),
    )
    _remote_returns(monkeypatch, StreamResponse(task=task))
    assert await a2a_client.send_message("q", CONFIG, {}) == A2AInterrupted(
        "Which date?", "task", "context", interruption
    )


@pytest.mark.asyncio
async def test_node_preserves_request_and_continues_only_reply():
    from unittest.mock import AsyncMock

    from agent_core.graph.nodes.a2a_node import A2ANode

    client = AsyncMock()
    client.send_message.return_value = A2AInterrupted(
        "Which date?", "task", "context", "input_required"
    )
    node = A2ANode(client)
    state = {
        "question": "My exact request",
        "resolved_request": "rewritten",
        "_reasoner_skill_query": "branch",
        "active_skill": {"skill_id": "skill"},
        "a2a_config": {
            "agent_card_url": "https://remote.example/card",
            "request_auth": {"method": "none"},
            "agent_card_auth": {"method": "none"},
        },
    }
    first = await node(state)
    # A plain question, never an approval card.
    assert not {"decisions", "prompt", "summary", "title"} & set(first["pending_hitl"])
    assert first["pending_hitl"]["question"] == "Which date?"
    assert client.send_message.call_args.args[0] == "branch"
    assert "last_turn_tool_calls" not in first
    state.update(first)
    state["pending_hitl"].update(status="answered", resume_text="Friday")
    state["subgraph_entry_action"] = "resume"
    client.send_message.return_value = A2ACompleted("done")
    second = await node(state)
    assert client.send_message.call_args.args[0] == "Friday"
    assert client.send_message.call_args.kwargs["task_id"] == "task"
    assert client.send_message.call_args.kwargs["context_id"] == "context"
    assert second["skill_messages"][-1].content == "done"
    assert "final_answer" not in second


@pytest.mark.asyncio
@pytest.mark.parametrize("reasoner_query", [None, object()])
async def test_node_sends_question_without_a_reasoner_query(reasoner_query):
    from unittest.mock import AsyncMock

    from agent_core.graph.nodes.a2a_node import A2ANode

    client = AsyncMock()
    client.send_message.return_value = A2ACompleted("done")
    await A2ANode(client)(
        {
            "question": "My exact request",
            # Fast path: never a str (None, or the _CLEAR sentinel object).
            "_reasoner_skill_query": reasoner_query,
            "active_skill": {"skill_id": "skill"},
            "a2a_config": {
                "agent_card_url": "https://remote.example/card",
                "request_auth": {"method": "none"},
                "agent_card_auth": {"method": "none"},
            },
        }
    )
    assert client.send_message.call_args.args[0] == "My exact request"


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["awaiting", "approved", "responded"])
async def test_node_requires_an_answer_before_continuing(status):
    from unittest.mock import AsyncMock

    from agent_core.graph.nodes.a2a_node import A2ANode

    client = AsyncMock()
    result = await A2ANode(client)(
        {
            "subgraph_entry_action": "resume",
            "active_skill": {"skill_id": "skill"},
            "pending_hitl": {
                "kind": "a2a_input",
                "status": status,
                "a2a_task_id": "task",
                "resume_text": "approve",
            },
        }
    )
    client.send_message.assert_not_awaited()
    assert result["skill_status"] == "error"
    assert not result["pending_hitl"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "binding,version", [("JSONRPC", "1.0"), ("HTTP+JSON", "1.0"), ("JSONRPC", "0.3.0")]
)
async def test_sdk_blocking_send_and_continuation(monkeypatch, binding, version):
    import json
    from unittest.mock import Mock

    import httpx
    from langsmith import tracing_context

    from agent_core.services.a2a import client as module

    requests = []
    card = {
        "name": "Remote",
        "description": "Remote agent",
        "version": "1",
        "supportedInterfaces": [
            {
                "url": "https://remote.example/a2a",
                "protocolBinding": binding,
                "protocolVersion": version,
            }
        ],
        "capabilities": {},
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain"],
        "skills": [
            {"id": "remote", "name": "Remote", "description": "Remote", "tags": []}
        ],
    }

    if version == "0.3.0":
        card.pop("supportedInterfaces")
        card.update(
            protocolVersion=version,
            url="https://remote.example/a2a",
            preferredTransport="JSONRPC",
        )

    def handler(request):
        requests.append(request)
        if request.method == "GET":
            assert (
                str(request.url) == "https://remote.example/.well-known/agent-card.json"
            )
            assert request.headers["Authorization"] == "Bearer card-token"
            return httpx.Response(200, json=card)
        assert request.headers["Authorization"] == "Bearer request-token"
        if version == "1.0":
            assert request.headers["A2A-Version"] == version
        body = json.loads(request.content)
        params = body["params"] if binding == "JSONRPC" else body
        assert params["configuration"].get("returnImmediately", False) is False
        if version == "0.3.0":
            assert params["configuration"]["blocking"] is True
        assert params["message"]["parts"][0]["text"] == "Friday\nexact reply"
        assert params["message"]["taskId"] == "task"
        assert params["message"]["contextId"] == "context"
        response = {
            "task": {
                "id": "task",
                "contextId": "context",
                "status": {"state": "TASK_STATE_COMPLETED"},
                "artifacts": [{"artifactId": "answer", "parts": [{"text": "done"}]}],
            }
        }
        if binding == "JSONRPC":
            assert body["method"] == (
                "message/send" if version == "0.3.0" else "SendMessage"
            )
            if version == "0.3.0":
                response = response["task"]
                response["kind"] = "task"
                response["status"]["state"] = "completed"
                response["artifacts"][0]["parts"][0]["kind"] = "text"
            response = {"jsonrpc": "2.0", "id": body["id"], "result": response}
        return httpx.Response(200, json=response)

    original = httpx.AsyncClient
    monkeypatch.setattr(
        module.httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs),
    )
    auth = AsyncMock()
    # The connector credential (second item) replaces the user JWT as the Bearer
    # token; without one, the resolver's own Authorization header is kept.
    auth.get_headers.side_effect = [
        ({"Authorization": "Bearer user-jwt"}, "card-token"),
        ({"Authorization": "Bearer request-token"}, None),
    ]
    client = A2AClient(auth_resolver=auth)
    skill_config = {
        "agent_card_url": "https://remote.example",
        "request_auth": {"method": "m2m_auth0"},
        "agent_card_auth": {
            "method": "okta_bearer",
            "ref_id_name": "card-connector",
        },
        "aws_secret_name": "remote-agent-secret",
    }
    user_context = {"access_token": "user-token"}
    spans = []
    with tracing_context(enabled="local"):
        outcome = await client.send_message(
            "Friday\nexact reply",
            skill_config,
            user_context,
            task_id="task",
            context_id="context",
            langsmith_extra={"on_end": spans.append},
        )
    assert outcome == A2ACompleted("done", "context")
    assert len(requests) == 2
    auth_calls = auth.get_headers.await_args_list
    assert [call.kwargs["auth_method"] for call in auth_calls] == [
        "okta_bearer",
        "m2m_auth0",
    ]
    assert auth_calls[0].kwargs["ref_id_name"] == "card-connector"
    assert all(
        call.kwargs["aws_secret_name"] == "remote-agent-secret"
        for call in auth_calls
    )
    assert len(spans) == 1
    span = spans[0]
    assert span.name == "A2A send_message"
    assert span.run_type == "chain"
    assert span.inputs == {
        "messages": [{"role": "user", "content": "Friday\nexact reply"}],
        "task_id": "task",
        "context_id": "context",
    }
    assert span.outputs == {
        "messages": [{"role": "assistant", "content": "done"}],
        "state": "completed",
        "task_id": None,
        "context_id": "context",
    }
    assert span.metadata["ls_agent_type"] == "subagent"
    assert span.metadata["ls_message_format"] == "completions"
    assert "user-token" not in json.dumps(span.inputs)
    assert "connector-token" not in json.dumps(span.inputs)


@pytest.mark.asyncio
async def test_unsafe_card_interface_rejected_before_invocation(monkeypatch, a2a_client):
    from unittest.mock import AsyncMock

    from agent_core.services.a2a import client as module

    headers = AsyncMock(return_value={})
    create = AsyncMock()
    monkeypatch.setattr(A2AClient, "_headers", headers)
    monkeypatch.setattr(module, "create_client", create)
    card = ParseDict(
        {
            "supportedInterfaces": [
                {
                    "url": "https://different.example/a2a",
                    "protocolBinding": "JSONRPC",
                    "protocolVersion": "1.0",
                }
            ]
        },
        AgentCard(),
    )
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", AsyncMock(return_value=card))
    with pytest.raises(ValueError, match="origin"):
        await a2a_client.send_message(
            "request",
            {
                "agent_card_url": "https://remote.example",
                "request_auth": {"method": "none"},
                "agent_card_auth": {"method": "none"},
            },
            {},
        )
    headers.assert_awaited_once()
    create.assert_not_awaited()


@pytest.mark.asyncio
async def test_unsafe_discovery_url_rejected_before_credentials(monkeypatch, a2a_client):
    from unittest.mock import AsyncMock

    from agent_core.services.a2a import client as module
    from agent_core.utils.ssrf_guard import UnsafeUrlError

    headers = AsyncMock(return_value={})
    monkeypatch.setattr(A2AClient, "_headers", headers)
    monkeypatch.setattr(
        module, "assert_safe_url", AsyncMock(side_effect=UnsafeUrlError("unsafe"))
    )
    with pytest.raises(UnsafeUrlError):
        await a2a_client.get_agent_card(
            {
                "agent_card_url": "https://remote.example",
                "request_auth": {"method": "none"},
                "agent_card_auth": {"method": "okta_bearer"},
            },
            {},
        )
    headers.assert_not_awaited()


@pytest.mark.asyncio
async def test_unsafe_interface_url_is_rejected_and_never_cached(monkeypatch, a2a_client, cache_context):
    from agent_core.services.a2a import client as module
    from agent_core.utils.ssrf_guard import UnsafeUrlError

    async def guard(url):
        if url == "https://remote.example/a2a":
            raise UnsafeUrlError("unsafe")

    card = ParseDict({"supportedInterfaces": [{"url": "https://remote.example/a2a"}]}, AgentCard())
    discover = AsyncMock(return_value=card)
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", discover)
    monkeypatch.setattr(module, "assert_safe_url", guard)
    for _ in range(2):
        with pytest.raises(UnsafeUrlError):
            await a2a_client.get_agent_card(CONFIG, cache_context)
    assert discover.await_count == 2
    assert not a2a_client._card_cache._data


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "remote_state",
    [
        TaskState.TASK_STATE_FAILED,
        TaskState.TASK_STATE_CANCELED,
        TaskState.TASK_STATE_REJECTED,
    ],
)
async def test_terminal_failures_are_not_success(monkeypatch, remote_state, a2a_client):
    _remote_returns(
        monkeypatch, StreamResponse(task=Task(id="task", status=TaskStatus(state=remote_state)))
    )
    with pytest.raises(ValueError, match="Remote task state"):
        await a2a_client.send_message("q", CONFIG, {})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "parts",
    [[], [Part(url="https://remote.example/file", media_type="image/png")]],
)
async def test_empty_and_non_text_answers_fail_closed(monkeypatch, parts, a2a_client):
    _remote_returns(monkeypatch, StreamResponse(message=Message(parts=parts)))
    with pytest.raises(ValueError, match="empty answer"):
        await a2a_client.send_message("q", CONFIG, {})


@pytest.mark.asyncio
@pytest.mark.parametrize("timeout_kind", ["deadline", "http", "sdk"])
async def test_timeout_cancels_known_task_without_replaying(monkeypatch, timeout_kind, a2a_client):
    import asyncio
    from unittest.mock import AsyncMock

    import httpx
    from a2a.client.errors import A2AClientTimeoutError

    from agent_core.services.a2a import client as module

    original_timeout = asyncio.timeout
    monkeypatch.setattr(module.asyncio, "timeout", lambda seconds: original_timeout(0.05))
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(A2AClient, "get_agent_card", AsyncMock(return_value=AgentCard()))
    sdk = AsyncMock()
    requests = []

    async def blocked_send(request):
        requests.append(request)
        if timeout_kind == "http":
            raise httpx.ReadTimeout("mock timeout")
        if timeout_kind == "sdk":
            raise A2AClientTimeoutError("mock timeout")
        await asyncio.Event().wait()
        yield None

    sdk.send_message = blocked_send
    monkeypatch.setattr(module, "create_client", AsyncMock(return_value=sdk))
    error_type = {
        "deadline": TimeoutError,
        "http": httpx.ReadTimeout,
        "sdk": A2AClientTimeoutError,
    }[timeout_kind]
    with pytest.raises(error_type):
        await a2a_client.send_message(
            "reply",
            {
                "agent_card_url": "https://remote.example/card",
                "request_auth": {"method": "none"},
                "agent_card_auth": {"method": "none"},
            },
            {},
            task_id="task",
            context_id="context",
        )
    assert len(requests) == 1
    sdk.cancel_task.assert_awaited_once()
    assert sdk.cancel_task.call_args.args[0].id == "task"
    sdk.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_node_tolerates_remote_without_cancel_support():
    from unittest.mock import AsyncMock

    from a2a.utils.errors import InternalError

    from agent_core.graph.nodes.a2a_node import A2ANode

    client = AsyncMock()
    client.send_message.side_effect = InternalError("Cancel is not supported.")
    result = await A2ANode(client)(
        {
            "subgraph_entry_action": "resume",
            "active_skill": {"skill_id": "skill"},
            "a2a_config": {
                "agent_card_url": "https://remote.example/card",
                "request_auth": {"method": "none"},
                "agent_card_auth": {"method": "none"},
            },
            "pending_hitl": {
                "kind": "a2a_input",
                "status": "rejected",
                "a2a_task_id": "task",
            },
        }
    )
    assert client.send_message.call_args.kwargs == {"task_id": "task", "cancel": True}
    assert result["skill_status"] == "rejected"


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel_failure", ["reject", "timeout"])
async def test_timeout_still_reported_when_remote_rejects_cancel(monkeypatch, cancel_failure, a2a_client):
    import asyncio
    from unittest.mock import AsyncMock

    from a2a.utils.errors import InternalError

    from agent_core.services.a2a import client

    original_timeout = asyncio.timeout
    monkeypatch.setattr(client.asyncio, "timeout", lambda seconds: original_timeout(0.05))
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(A2AClient, "get_agent_card", AsyncMock(return_value=AgentCard()))
    sdk = AsyncMock()

    async def blocked_send(request):
        await asyncio.Event().wait()
        yield None

    async def failed_cancel(request):
        if cancel_failure == "reject":
            raise InternalError("Cancel is not supported.")
        await asyncio.Event().wait()

    sdk.send_message = blocked_send
    sdk.cancel_task.side_effect = failed_cancel
    monkeypatch.setattr(client, "create_client", AsyncMock(return_value=sdk))
    with pytest.raises(TimeoutError):
        await a2a_client.send_message(
            "reply",
            {
                "agent_card_url": "https://remote.example/card",
                "request_auth": {"method": "none"},
                "agent_card_auth": {"method": "none"},
            },
            {},
            task_id="task",
            context_id="context",
        )
    sdk.cancel_task.assert_awaited_once()
    sdk.close.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "task_id,context_id,response_task_id,response_context_id,valid",
    [
        ("task", "context", "other-task", "context", False),
        ("task", "context", "task", "other-context", False),
        ("task", "context", "task", "", False),
        ("task", "context", "task", "context", True),
        ("task", None, "task", "new-context", True),
        (None, "context", "new-task", "new-context", True),
    ],
)
async def test_send_message_checks_resumed_task_identity(
    monkeypatch, task_id, context_id, response_task_id, response_context_id, valid, a2a_client
):
    from unittest.mock import AsyncMock

    from a2a.types import StreamResponse

    from agent_core.services.a2a import client as module

    response = StreamResponse(task=Task(
        id=response_task_id,
        context_id=response_context_id,
        status=TaskStatus(
            state=TaskState.TASK_STATE_INPUT_REQUIRED,
            message=Message(parts=[Part(text="Which date?")]),
        ),
    ))

    async def send(request):
        yield response

    sdk = AsyncMock()
    sdk.send_message = send
    monkeypatch.setattr(A2AClient, "_headers", AsyncMock(return_value={}))
    monkeypatch.setattr(A2AClient, "get_agent_card", AsyncMock(return_value=AgentCard()))
    monkeypatch.setattr(module, "create_client", AsyncMock(return_value=sdk))
    call = a2a_client.send_message(
        "reply",
        CONFIG,
        {},
        task_id=task_id, context_id=context_id,
    )
    if valid:
        result = await call
        assert result.task_id == response_task_id
        assert result.context_id == response_context_id
    else:
        with pytest.raises(ValueError, match="different task or context"):
            await call
    sdk.close.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["send_auth", "client_creation", "card_auth", "card_fetch", "cancel"])
async def test_operation_deadline_includes_auth_and_setup(monkeypatch, stage, a2a_client):
    import asyncio
    from unittest.mock import AsyncMock

    from a2a.types import AgentCard

    from agent_core.services.a2a import client as module

    original_timeout = asyncio.timeout
    deadlines = []

    def short_timeout(seconds):
        deadlines.append(seconds)
        return original_timeout(0.05)

    async def blocked(*args, **kwargs):
        await asyncio.Event().wait()

    monkeypatch.setattr(module.asyncio, "timeout", short_timeout)
    headers = AsyncMock(return_value={})
    sdk = AsyncMock()
    create = AsyncMock(return_value=sdk)
    discover = AsyncMock(return_value=AgentCard())
    monkeypatch.setattr(A2AClient, "_headers", headers)
    monkeypatch.setattr(module, "create_client", create)
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", discover)
    if stage in {"send_auth", "card_auth"}:
        headers.side_effect = blocked
    elif stage == "client_creation":
        create.side_effect = blocked
    elif stage == "card_fetch":
        discover.side_effect = blocked
    else:
        sdk.cancel_task.side_effect = blocked
    if not stage.startswith("card_"):
        monkeypatch.setattr(A2AClient, "get_agent_card", AsyncMock(return_value=AgentCard()))
    skill_config = {
        "agent_card_url": "https://remote.example",
        "request_auth": {"method": "none"}, "agent_card_auth": {"method": "none"},
    }
    with pytest.raises(TimeoutError):
        if stage.startswith("card_"):
            await a2a_client.get_agent_card(skill_config, {})
        else:
            await a2a_client.send_message("reply", skill_config, {}, task_id="task", cancel=stage == "cancel")
    assert deadlines == [5 if stage == "cancel" else 60]
    if stage == "cancel":
        sdk.cancel_task.assert_awaited_once()
        sdk.close.assert_awaited_once()
    else:
        sdk.cancel_task.assert_not_awaited()


@pytest.mark.asyncio
async def test_connector_credential_is_sent_as_bearer_authorization(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock

    from agent_core.services.a2a import client as module
    from agent_core.services.tools.tool_auth import ToolAuthResolver

    exchange = AsyncMock(return_value="workday-a2a-token")
    resolver = ToolAuthResolver(token_manager=MagicMock(), workload_manager=MagicMock())
    monkeypatch.setattr(resolver, "_exchange_idgw_token", exchange)
    client = A2AClient(auth_resolver=resolver)
    captured = {}

    async def stop_at_card(self, *args, **kwargs):
        captured.update(self.httpx_client.headers)
        raise RuntimeError("STOP")

    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", stop_at_card)
    with pytest.raises(RuntimeError, match="STOP"):
        await client.get_agent_card(
            {
                "agent_card_url": "https://workday.example",
                "request_auth": {"method": "okta_bearer", "ref_id_name": "workday"},
                "agent_card_auth": {"method": "okta_bearer", "ref_id_name": "workday"},
            },
            {"access_token": "user-jwt", "ref_id": "ref-1"},
        )

    exchange.assert_awaited_once_with(
        access_token="user-jwt", ref_id="ref-1", connector_id="workday"
    )
    assert captured["authorization"] == "Bearer workday-a2a-token"


@pytest.mark.asyncio
async def test_missing_connector_connection_fails_before_card_fetch(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock

    from agent_core.services.a2a import client as module
    from agent_core.services.tools.tool_auth import (
        MCPNotConnectedError,
        ToolAuthResolver,
    )

    resolver = ToolAuthResolver(token_manager=MagicMock(), workload_manager=MagicMock())
    client = A2AClient(auth_resolver=resolver)
    discover = AsyncMock()
    monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", discover)
    with pytest.raises(MCPNotConnectedError):
        await client.get_agent_card(
            {
                "agent_card_url": "https://workday.example",
                "request_auth": {"method": "none"},
                "agent_card_auth": {"method": "okta_bearer", "ref_id_name": "workday"},
            },
            {"access_token": "user-jwt"},
        )
    discover.assert_not_awaited()


@pytest.mark.asyncio
async def test_node_reuses_remote_context_across_fresh_calls():
    from unittest.mock import AsyncMock

    from agent_core.graph.nodes.a2a_node import A2ANode

    client = AsyncMock()
    client.send_message.return_value = A2ACompleted("done", "context")
    node = A2ANode(client)
    state = {
        "question": "first",
        "active_skill": {"skill_id": "skill"},
        "a2a_config": {
            "agent_card_url": "https://remote.example/card",
            "request_auth": {"method": "none"},
            "agent_card_auth": {"method": "none"},
        },
    }
    first = await node(state)
    assert client.send_message.call_args.kwargs["context_id"] is None
    assert first["a2a_contexts"] == {"skill": "context"}

    state.update(question="second", a2a_contexts=first["a2a_contexts"])
    await node(state)
    assert client.send_message.call_args.kwargs["task_id"] is None
    assert client.send_message.call_args.kwargs["context_id"] == "context"


@pytest.mark.asyncio
async def test_node_cancels_remote_task_when_user_rejects():
    from unittest.mock import AsyncMock

    from agent_core.graph.nodes.a2a_node import A2ANode

    client = AsyncMock()
    config = {
        "agent_card_url": "https://remote.example/card",
        "request_auth": {"method": "none"},
        "agent_card_auth": {"method": "none"},
    }
    result = await A2ANode(client)(
        {
            "subgraph_entry_action": "resume",
            "active_skill": {"skill_id": "skill"},
            "a2a_config": config,
            "pending_hitl": {
                "kind": "a2a_input",
                "status": "rejected",
                "a2a_task_id": "task",
            },
        }
    )
    client.send_message.assert_awaited_once()
    assert client.send_message.call_args.args[1] == config
    assert client.send_message.call_args.kwargs == {"task_id": "task", "cancel": True}
    assert result["skill_status"] == "rejected"


@pytest.mark.asyncio
async def test_node_fails_auth_required_closed_without_pausing():
    from agent_core.graph.nodes.a2a_node import A2ANode

    client = AsyncMock()
    client.send_message.side_effect = [
        A2AInterrupted("Authorize access to your calendar", "task", "context", "auth_required"),
        None,
    ]
    result = await A2ANode(client)(
        {
            "question": "Book my trip",
            "active_skill": {"skill_id": "skill"},
            "a2a_config": CONFIG,
        }
    )

    assert client.send_message.await_count == 2
    assert client.send_message.call_args.kwargs == {"task_id": "task", "cancel": True}
    assert result["pending_hitl"] == {}
    assert result["skill_status"] == "unauthorized"
    assert result["skill_messages"][-1].content == (
        "The remote agent needs additional authorization that I can't provide yet."
    )
    assert result["a2a_contexts"] == {"skill": "context"}


A2A_PII_RESUME_STATE = {
    "subgraph_entry_action": "resume",
    "active_skill": {"skill_id": "skill"},
    "a2a_config": CONFIG,
    "skill_guardrail_config": {"pii_policy": "mask-and-log", "pii_entities": ["EMAIL_ADDRESS"]},
    "pending_hitl": {
        "kind": "a2a_input",
        "status": "answered",
        "a2a_task_id": "task",
        "a2a_context_id": "context",
        "resume_text": "Email user@example.com",
    },
}


@pytest.mark.asyncio
async def test_node_masks_reply_before_continuing():
    from types import SimpleNamespace

    from agent_core.graph.nodes.a2a_node import A2ANode

    client = AsyncMock()
    client.send_message.return_value = A2ACompleted("done")
    guardrails = SimpleNamespace(check_pii=AsyncMock(
        return_value=SimpleNamespace(passed=True, modified_content="Email [EMAIL_ADDRESS]")
    ))
    await A2ANode(client, guardrails)(dict(A2A_PII_RESUME_STATE))

    guardrails.check_pii.assert_awaited_once_with("Email user@example.com", "mask-and-log", ["EMAIL_ADDRESS"])
    assert client.send_message.call_args.args[0] == "Email [EMAIL_ADDRESS]"
    assert client.send_message.call_args.kwargs["task_id"] == "task"


@pytest.mark.asyncio
async def test_node_blocks_reply_and_cancels_task_when_policy_blocks():
    from types import SimpleNamespace

    from agent_core.graph.nodes.a2a_node import A2ANode

    client = AsyncMock()
    guardrails = SimpleNamespace(check_pii=AsyncMock(return_value=SimpleNamespace(passed=False)))
    state = {**A2A_PII_RESUME_STATE, "skill_guardrail_config": {"pii_policy": "block"}}
    result = await A2ANode(client, guardrails)(state)

    client.send_message.assert_awaited_once()
    assert client.send_message.call_args.args[0] == ""
    assert client.send_message.call_args.kwargs == {"task_id": "task", "cancel": True}
    assert result["skill_blocked"] is True
    assert result["final_answer"] == (
        "I cannot process this request because it contains sensitive personal information."
    )
    assert result["pending_hitl"] == {}


A2A_NODE_STATE = {
    "question": "How much PTO do I have?",
    "active_skill": {"skill_id": "skill", "skill_name": "Workday Agent"},
    "a2a_config": CONFIG,
}


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [None, 404])
async def test_node_asks_to_connect_a_missing_connector(status):
    from agent_core.graph.nodes.a2a_node import A2ANode
    from agent_core.services.tools.tool_auth import MCPNotConnectedError

    client = AsyncMock()
    client.send_message.side_effect = MCPNotConnectedError("workday", "not connected", status=status)
    result = await A2ANode(client)(dict(A2A_NODE_STATE))

    assert result["skill_status"] == "unauthorized"
    assert result["skill_messages"][-1].content.startswith(
        "It seems your query requires workday and it's not connected."
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [401, 403])
async def test_node_reports_a_rejected_connector_without_asking_to_reconnect(status):
    from agent_core.graph.nodes.a2a_node import A2ANode
    from agent_core.services.tools.tool_auth import MCPNotConnectedError

    client = AsyncMock()
    client.send_message.side_effect = MCPNotConnectedError(
        "workday", f"IDGW token exchange failed (status={status})", status=status
    )
    result = await A2ANode(client)(dict(A2A_NODE_STATE))

    assert result["skill_status"] == "unauthorized"
    assert result["skill_messages"][-1].content == (
        "I couldn't get authorized to use Workday Agent for you."
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("idgw_outage", [True, False])
async def test_node_hides_system_failures_behind_a_fixed_message(idgw_outage):
    from agent_core.graph.nodes.a2a_node import A2ANode
    from agent_core.services.tools.tool_auth import MCPNotConnectedError

    client = AsyncMock()
    client.send_message.side_effect = (
        MCPNotConnectedError("workday", "IDGW token exchange failed (status=503)", status=503)
        if idgw_outage
        else RuntimeError("Failed to fetch https://internal.example/card (HTTP 500): remote body")
    )
    result = await A2ANode(client)(dict(A2A_NODE_STATE))

    assert result["skill_status"] == "error"
    assert result["skill_messages"][-1].content == "The remote agent could not complete this request."


@pytest.mark.asyncio
async def test_node_asks_to_connect_when_card_auth_has_no_session():
    from unittest.mock import MagicMock

    from agent_core.graph.nodes.a2a_node import A2ANode
    from agent_core.services.a2a import client as module
    from agent_core.services.tools.tool_auth import ToolAuthResolver

    resolver = ToolAuthResolver(token_manager=MagicMock(), workload_manager=MagicMock())
    discover = AsyncMock()
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(module.A2ACardResolver, "get_agent_card", discover)
        result = await A2ANode(A2AClient(auth_resolver=resolver))(
            {
                **A2A_NODE_STATE,
                "a2a_config": {
                    "agent_card_url": "https://workday.example",
                    "request_auth": {"method": "none"},
                    "agent_card_auth": {"method": "okta_bearer", "ref_id_name": "workday"},
                },
            },
            {"configurable": {"__access_token": "user-jwt"}},
        )

    discover.assert_not_awaited()
    assert result["skill_status"] == "unauthorized"
    assert "requires workday and it's not connected" in result["skill_messages"][-1].content
