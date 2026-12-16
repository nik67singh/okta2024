import pytest
from unittest.mock import MagicMock, patch

from langchain_core.messages import HumanMessage
from prometheus_client import REGISTRY

from okta.tdi.external.common.agent.client import create_input_state, stream_chat, wait_chat
from okta.tdi.external.common.metrics import GaugeMetrics, get_gauge


def test_create_input():
    message = HumanMessage("Hello, agent!")
    metadata = {"identity_ref_id": "123"}
    state = create_input_state(message=message, session_id="123-456", metadata=metadata)

    assert state.input_message.content == message.content
    assert state.session_id == "123-456"
    assert state.identity_ref_id == metadata["identity_ref_id"]


def _gauge() -> float:
    return REGISTRY.get_sample_value("api_active_backend_calls") or 0.0


@pytest.fixture(autouse=True)
def reset_gauge():
    if g := get_gauge(GaugeMetrics.active_backend_calls):
        g.set(0)
    yield
    if g := get_gauge(GaugeMetrics.active_backend_calls):
        g.set(0)


@pytest.mark.asyncio
async def test_wait_chat_gauge_increments_and_decrements():
    observed_during = []

    async def fake_wait(**_):
        observed_during.append(_gauge())
        return {}

    mock_client = MagicMock()
    mock_client.runs.wait = fake_wait
    with patch("okta.tdi.external.common.agent.client.agent_client", return_value=mock_client):
        await wait_chat("graph", "thread-1", HumanMessage("hi"))

    assert observed_during == [1.0]
    assert _gauge() == 0.0


@pytest.mark.asyncio
async def test_wait_chat_gauge_decrements_on_exception():
    async def fake_wait(**_):
        raise RuntimeError("pool timeout")

    mock_client = MagicMock()
    mock_client.runs.wait = fake_wait
    with patch("okta.tdi.external.common.agent.client.agent_client", return_value=mock_client):
        with pytest.raises(RuntimeError):
            await wait_chat("graph", "thread-1", HumanMessage("hi"))

    assert _gauge() == 0.0


@pytest.mark.asyncio
async def test_stream_chat_gauge_held_for_full_stream():
    observed_during = []

    async def fake_stream(**_):
        yield {"data": "chunk-1"}
        yield {"data": "chunk-2"}

    mock_client = MagicMock()
    mock_client.runs.stream = fake_stream
    with patch("okta.tdi.external.common.agent.client.agent_client", return_value=mock_client):
        async for _ in stream_chat("graph", "thread-1", HumanMessage("hi")):
            observed_during.append(_gauge())

    assert observed_during == [1.0, 1.0]
    assert _gauge() == 0.0


@pytest.mark.asyncio
async def test_wait_chat_gauge_covers_attach_thread():
    """attach_thread() uses the same httpx pool; gauge must be active during thread creation."""
    observed_during_attach = []

    async def fake_create(**_):
        observed_during_attach.append(_gauge())
        return {"thread_id": "new-thread"}

    async def fake_wait(**_):
        return {}

    mock_client = MagicMock()
    mock_client.threads.create = fake_create
    mock_client.runs.wait = fake_wait
    with patch("okta.tdi.external.common.agent.client.agent_client", return_value=mock_client):
        await wait_chat("graph", None, HumanMessage("hi"))  # session_id=None triggers attach_thread

    assert observed_during_attach == [1.0]
    assert _gauge() == 0.0


@pytest.mark.asyncio
async def test_stream_chat_gauge_decrements_on_exception():
    async def fake_stream(**_):
        yield {"data": "chunk-1"}
        raise RuntimeError("stream error")

    mock_client = MagicMock()
    mock_client.runs.stream = fake_stream
    with patch("okta.tdi.external.common.agent.client.agent_client", return_value=mock_client):
        with pytest.raises(RuntimeError):
            async for _ in stream_chat("graph", "thread-1", HumanMessage("hi")):
                pass

    assert _gauge() == 0.0
