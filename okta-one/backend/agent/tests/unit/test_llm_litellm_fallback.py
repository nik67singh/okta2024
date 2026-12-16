"""Tests for the LiteLLM-primary / Bedrock-fallback routing in llm.py."""

import asyncio
from unittest.mock import patch

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.runnables.fallbacks import RunnableWithFallbacks

from agent_core.core import llm as llm_mod
from agent_core.core.llm import (
    _breaker_open,
    _is_anthropic_model,
    _reset_breaker,
    _should_trip_breaker,
    _thinking_delta_text,
    _thinking_on,
    _use_litellm,
    fallback_model_name,
)


@pytest.fixture(autouse=True)
def _clean_breaker():
    _reset_breaker()
    yield
    _reset_breaker()


# ── fallback_model_name ────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "litellm_name,bedrock_id",
    [
        ("claude-sonnet-4-6", "us.anthropic.claude-sonnet-4-6"),
        ("claude-sonnet-5-5", "us.anthropic.claude-sonnet-5-5"),
        ("claude-haiku-5-5", "us.anthropic.claude-haiku-5-5"),
        ("claude-haiku-4-5", "us.anthropic.claude-haiku-4-5-20251001-v1:0"),
        ("claude-opus-4-8", "us.anthropic.claude-opus-4-8"),
        ("claude-sonnet-5", "us.anthropic.claude-sonnet-5"),
        ("nova-lite", "us.amazon.nova-2-lite-v1:0"),
        ("nova-micro", "us.amazon.nova-micro-v1:0"),
        ("nova-pro", "us.amazon.nova-pro-v1:0"),
    ],
)
def test_maps_litellm_names_to_bedrock(litellm_name, bedrock_id):
    assert fallback_model_name(litellm_name) == bedrock_id


@pytest.mark.parametrize(
    "name",
    [
        "us.anthropic.claude-sonnet-4-6",
        "us.amazon.nova-2-lite-v1:0",
        "gemini-3.8-flash",
        "",
    ],
)
def test_unmapped_names_pass_through_unchanged(name):
    """Identity passthrough keeps UAT/prod Bedrock-ID config working."""
    assert fallback_model_name(name) == name


# ── breaker classification ─────────────────────────────────────────────────

class _StatusError(Exception):
    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


@pytest.mark.parametrize("status", [401, 403, 408, 429, 500, 502, 503, 504])
def test_proxy_health_statuses_trip_the_breaker(status):
    assert _should_trip_breaker(_StatusError(status)) == f"HTTP {status}"


@pytest.mark.parametrize("status", [400, 404, 409, 422])
def test_request_shape_statuses_do_not_trip_the_breaker(status):
    """400/422 are our bug; masking them behind a Bedrock window hides it."""
    assert _should_trip_breaker(_StatusError(status)) is None


@pytest.mark.parametrize(
    "exc",
    [asyncio.TimeoutError(), TimeoutError(), ConnectionError(), OSError("refused")],
)
def test_transport_failures_trip_the_breaker(exc):
    assert _should_trip_breaker(exc) is not None


def test_unrelated_exception_does_not_trip_the_breaker():
    assert _should_trip_breaker(ValueError("bad arg")) is None


def test_status_read_from_nested_response_object():
    class _Resp:
        status_code = 503

    class _Err(Exception):
        response = _Resp()

    assert _should_trip_breaker(_Err()) == "HTTP 503"


# ── breaker state ──────────────────────────────────────────────────────────

def _fail(n, reason="HTTP 503"):
    for _ in range(n):
        llm_mod._record_failure(reason)


def test_breaker_starts_closed():
    assert _breaker_open() is False


def test_breaker_stays_closed_below_threshold():
    _fail(2)
    assert _breaker_open() is False


def test_breaker_opens_at_threshold():
    _fail(3)
    assert _breaker_open() is True


def test_window_slides_old_failures_age_out_one_by_one(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(llm_mod, "_now", lambda: clock[0])
    _fail(1)            # t=0
    clock[0] += 30
    _fail(1)            # t=30
    clock[0] += 31      # t=61: first failure aged out, second still counts
    _fail(1)            # 2 in window -> closed
    assert _breaker_open() is False
    _fail(1)            # 3 in window -> open
    assert _breaker_open() is True


def test_burst_across_a_minute_boundary_still_trips(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(llm_mod, "_now", lambda: clock[0])
    _fail(2)
    clock[0] += 2
    _fail(1)
    assert _breaker_open() is True


def test_failures_outside_the_window_do_not_count(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(llm_mod, "_now", lambda: clock[0])
    _fail(2)
    clock[0] += llm_mod._LITELLM_FAILURE_WINDOW_S + 1
    _fail(1)
    assert _breaker_open() is False


def test_breaker_reset_closes_it():
    _fail(3)
    _reset_breaker()
    assert _breaker_open() is False


def test_defaults_are_three_failures_per_minute_and_five_minute_cooldown():
    assert llm_mod._LITELLM_FAILURE_THRESHOLD == 3
    assert llm_mod._LITELLM_FAILURE_WINDOW_S == 60
    assert llm_mod._LITELLM_BREAKER_TTL == 300


def test_failures_while_open_do_not_extend_the_cooldown(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(llm_mod, "_now", lambda: clock[0])
    _fail(3)
    opened_until = llm_mod._breaker_open_until
    clock[0] += 100
    _fail(5)
    assert llm_mod._breaker_open_until == opened_until


def test_trip_disabled_flag_keeps_the_breaker_closed(monkeypatch):
    monkeypatch.setenv("LITELLM_TRIP_DISABLED", "true")
    _fail(10)
    assert _breaker_open() is False


def test_trip_disabled_flag_defaults_off(monkeypatch):
    monkeypatch.delenv("LITELLM_TRIP_DISABLED", raising=False)
    _fail(3)
    assert _breaker_open() is True


def test_trip_disabled_keeps_provider_on_litellm(_capture_provider, monkeypatch):
    """With the flag set, failures must not divert later calls to Bedrock."""
    monkeypatch.setenv("LITELLM_TRIP_DISABLED", "true")
    _fail(5)
    asyncio.run(llm_mod._get_or_create_llm("claude-sonnet-4-6", 0.0, 4096))
    assert _capture_provider[0] == ("litellm", "claude-sonnet-4-6")


# ── half-open ──────────────────────────────────────────────────────────────

@pytest.fixture
def _clock(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(llm_mod, "_now", lambda: clock[0])
    return clock


def _cooldown(clock):
    clock[0] += llm_mod._LITELLM_BREAKER_TTL + 1


def test_open_breaker_gates_calls_during_cooldown():
    _fail(3)
    with pytest.raises(llm_mod._BreakerOpenError):
        llm_mod._acquire_call()


def test_after_cooldown_exactly_one_probe_is_allowed(_clock):
    _fail(3)
    _cooldown(_clock)
    assert llm_mod._acquire_call() is True
    with pytest.raises(llm_mod._BreakerOpenError):
        llm_mod._acquire_call()  # second caller goes to Bedrock while probe is out


def test_probe_success_closes_the_breaker(_clock):
    _fail(3)
    _cooldown(_clock)
    probe = llm_mod._acquire_call()
    llm_mod._record_success(probe)
    assert llm_mod._acquire_call() is False
    assert llm_mod._breaker_state == "closed"


def test_probe_failure_reopens_for_another_cooldown(_clock):
    _fail(3)
    _cooldown(_clock)
    probe = llm_mod._acquire_call()
    llm_mod._record_failure("HTTP 503", probe)
    assert _breaker_open() is True
    with pytest.raises(llm_mod._BreakerOpenError):
        llm_mod._acquire_call()
    _cooldown(_clock)
    assert llm_mod._acquire_call() is True


def test_closed_after_probe_needs_a_fresh_threshold_to_reopen(_clock):
    _fail(3)
    _cooldown(_clock)
    llm_mod._record_success(llm_mod._acquire_call())
    _fail(2)
    assert _breaker_open() is False


def test_cancelled_probe_releases_the_slot(_clock):
    _fail(3)
    _cooldown(_clock)
    probe = llm_mod._acquire_call()
    llm_mod._settle_call(probe, asyncio.CancelledError(), 0.0)
    assert llm_mod._acquire_call() is True


# ── mixin ──────────────────────────────────────────────────────────────────

def _wrap(base):
    return type("Wrapped", (llm_mod._LiteLLMBreakerMixin, base), {})


def test_mixin_wraps_proxy_health_errors_for_the_fallback():
    class _Base:
        async def _agenerate(self, *args, **kwargs):
            raise _StatusError(429)

    with pytest.raises(llm_mod._LiteLLMUnavailable) as ei:
        asyncio.run(_wrap(_Base)()._agenerate())
    assert ei.value.status_code == 429


def test_mixin_counts_failures_toward_the_threshold():
    class _Base:
        async def _agenerate(self, *args, **kwargs):
            raise _StatusError(500)

    inst = _wrap(_Base)()
    for _ in range(2):
        with pytest.raises(llm_mod._LiteLLMUnavailable):
            asyncio.run(inst._agenerate())
    assert _breaker_open() is False
    with pytest.raises(llm_mod._LiteLLMUnavailable):
        asyncio.run(inst._agenerate())
    assert _breaker_open() is True


def test_mixin_does_not_call_the_proxy_while_open():
    called = []

    class _Base:
        async def _agenerate(self, *args, **kwargs):
            called.append(1)
            return "ok"

    _fail(3)
    with pytest.raises(llm_mod._BreakerOpenError):
        asyncio.run(_wrap(_Base)()._agenerate())
    assert called == []


def test_mixin_passes_request_shape_errors_through_unchanged():
    class _Base:
        async def _agenerate(self, *args, **kwargs):
            raise _StatusError(400)

    with pytest.raises(_StatusError):
        asyncio.run(_wrap(_Base)()._agenerate())
    assert _breaker_open() is False
    assert not llm_mod._breaker_failures


def _slow_cls(monkeypatch, limit, delay, exc=None):
    monkeypatch.setattr(llm_mod, "_LITELLM_LATENCY_TRIP_S", limit)

    class _Base:
        async def _agenerate(self, *args, **kwargs):
            await asyncio.sleep(delay)
            if exc:
                raise exc
            return "ok"

        async def _astream(self, *args, **kwargs):
            await asyncio.sleep(delay)
            yield "chunk"

    return _wrap(_Base)


def test_slow_successful_call_counts_as_a_failure_and_returns_result(monkeypatch):
    cls = _slow_cls(monkeypatch, limit=0.05, delay=0.1)
    inst = cls()
    for _ in range(3):
        assert asyncio.run(inst._agenerate()) == "ok"
    assert _breaker_open() is True


def test_fast_call_does_not_count(monkeypatch):
    cls = _slow_cls(monkeypatch, limit=5, delay=0.01)
    for _ in range(5):
        assert asyncio.run(cls()._agenerate()) == "ok"
    assert not llm_mod._breaker_failures


def test_slow_request_shape_error_counts_but_is_not_wrapped(monkeypatch):
    cls = _slow_cls(monkeypatch, limit=0.05, delay=0.1, exc=_StatusError(400))
    with pytest.raises(_StatusError):
        asyncio.run(cls()._agenerate())
    assert len(llm_mod._breaker_failures) == 1


def test_latency_trip_disabled_when_limit_is_zero(monkeypatch):
    cls = _slow_cls(monkeypatch, limit=0, delay=0.1)
    for _ in range(3):
        asyncio.run(cls()._agenerate())
    assert _breaker_open() is False


def test_slow_stream_counts_as_a_failure(monkeypatch):
    cls = _slow_cls(monkeypatch, limit=0.05, delay=0.1)

    async def drain():
        return [c async for c in cls()._astream()]

    for _ in range(3):
        assert asyncio.run(drain()) == ["chunk"]
    assert _breaker_open() is True


def test_mixin_counts_stream_failure_and_wraps_it():
    class _Base:
        async def _astream(self, *args, **kwargs):
            yield "first"
            raise _StatusError(503)

    cls = _wrap(_Base)

    async def drain():
        async for _ in cls()._astream():
            pass

    with pytest.raises(llm_mod._LiteLLMUnavailable):
        asyncio.run(drain())
    assert len(llm_mod._breaker_failures) == 1


# ── in-call Bedrock fallback ───────────────────────────────────────────────

class _FakeChat(BaseChatModel):
    """Minimal chat model; subclassed per test to fail or succeed."""

    tag: str = "x"

    @property
    def _llm_type(self):
        return "fake"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        raise NotImplementedError

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        return ChatResult(
            generations=[ChatGeneration(message=AIMessage(content=f"answer-{self.tag}"))]
        )


def _failing_proxy_cls(status):
    class _Base(_FakeChat):
        async def _agenerate(self, *args, **kwargs):
            raise _StatusError(status)

    return type("FailingProxy", (llm_mod._LiteLLMBreakerMixin, _Base), {})


def _fallback_chain(primary):
    return primary.with_fallbacks(
        [_FakeChat(tag="bedrock")], exceptions_to_handle=(llm_mod._LiteLLMUnavailable,)
    )


def test_failing_proxy_call_is_answered_by_bedrock_in_the_same_request():
    chain = _fallback_chain(_failing_proxy_cls(503)(tag="proxy"))
    result = asyncio.run(chain.ainvoke("hi"))
    assert result.content == "answer-bedrock"


def test_request_shape_error_is_not_masked_by_bedrock():
    chain = _fallback_chain(_failing_proxy_cls(400)(tag="proxy"))
    with pytest.raises(_StatusError):
        asyncio.run(chain.ainvoke("hi"))


def test_open_breaker_sends_the_call_straight_to_bedrock():
    _fail(3)
    chain = _fallback_chain(_failing_proxy_cls(503)(tag="proxy"))
    assert asyncio.run(chain.ainvoke("hi")).content == "answer-bedrock"
    assert not llm_mod._breaker_failures  # gated, never reached the proxy


def test_healthy_proxy_answers_without_touching_bedrock():
    cls = type("Healthy", (llm_mod._LiteLLMBreakerMixin, _FakeChat), {})
    chain = _fallback_chain(cls(tag="proxy"))
    assert asyncio.run(chain.ainvoke("hi")).content == "answer-proxy"


def test_stream_falls_back_when_proxy_fails_before_first_chunk():
    class _Base(_FakeChat):
        async def _astream(self, *args, **kwargs):
            raise _StatusError(502)
            yield  # pragma: no cover

    class _Bedrock(_FakeChat):
        async def _astream(self, *args, **kwargs):
            yield ChatGenerationChunk(message=AIMessageChunk(content="from-bedrock"))

    proxy = type("P", (llm_mod._LiteLLMBreakerMixin, _Base), {})(tag="proxy")
    chain = proxy.with_fallbacks(
        [_Bedrock(tag="bedrock")], exceptions_to_handle=(llm_mod._LiteLLMUnavailable,)
    )

    async def drain():
        return "".join([c.content async for c in chain.astream("hi")])

    assert asyncio.run(drain()) == "from-bedrock"


def test_get_or_create_wraps_litellm_with_a_bedrock_fallback(monkeypatch):
    monkeypatch.setenv("LITELLM_ENABLED", "true")
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    llm_mod._llm_cache.clear()
    seen = {}

    async def _proxy(model_id, temperature, max_tokens):
        seen["proxy"] = model_id
        return _FakeChat(tag="proxy")

    async def _bedrock(model_id, temperature, max_tokens):
        seen["bedrock"] = model_id
        return _FakeChat(tag="bedrock")

    monkeypatch.setattr(llm_mod, "_create_litellm_llm", _proxy)
    monkeypatch.setattr(llm_mod, "_create_bedrock_llm", _bedrock)

    llm = asyncio.run(llm_mod._get_or_create_llm("claude-sonnet-4-6", 0.0, 4096))
    llm_mod._llm_cache.clear()

    assert isinstance(llm, RunnableWithFallbacks)
    assert seen == {
        "proxy": "claude-sonnet-4-6",
        "bedrock": "us.anthropic.claude-sonnet-4-6",
    }


# ── _use_litellm gating ────────────────────────────────────────────────────

def test_use_litellm_requires_flag_and_key(monkeypatch):
    monkeypatch.setenv("LITELLM_ENABLED", "true")
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    assert _use_litellm() is True


def test_use_litellm_on_by_default_when_flag_unset(monkeypatch):
    monkeypatch.delenv("LITELLM_ENABLED", raising=False)
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    assert _use_litellm() is True


def test_use_litellm_false_when_flag_off(monkeypatch):
    monkeypatch.setenv("LITELLM_ENABLED", "false")
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    assert _use_litellm() is False


def test_use_litellm_false_and_warns_when_key_missing(monkeypatch):
    monkeypatch.setenv("LITELLM_ENABLED", "true")
    monkeypatch.delenv("LITELLM_KEY", raising=False)
    monkeypatch.setattr(llm_mod, "_litellm_config_warned", False)

    with patch.object(llm_mod.logger, "warning") as warn:
        assert _use_litellm() is False
        assert _use_litellm() is False  # warns once, not per call

    assert warn.call_count == 1


# ── provider selection ────────────────────────────────────────────────────

@pytest.fixture
def _capture_provider(monkeypatch):
    """Route creation through stubs so no client or AWS call is made."""
    monkeypatch.setenv("LITELLM_ENABLED", "true")
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    llm_mod._llm_cache.clear()
    calls = []

    def stub(provider):
        async def _make(model_id, temperature, max_tokens):
            calls.append((provider, model_id))
            return _FakeChat(tag=provider)
        return _make

    monkeypatch.setattr(llm_mod, "_create_litellm_llm", stub("litellm"))
    monkeypatch.setattr(llm_mod, "_create_bedrock_llm", stub("bedrock"))
    monkeypatch.setattr(llm_mod, "_create_openai_llm", stub("openai"))
    yield calls
    llm_mod._llm_cache.clear()


def test_litellm_is_the_default_provider(_capture_provider):
    asyncio.run(llm_mod._get_or_create_llm("claude-sonnet-4-6", 0.0, 4096))
    assert _capture_provider[0] == ("litellm", "claude-sonnet-4-6")


def test_open_breaker_routes_to_bedrock_with_translated_model(_capture_provider):
    _fail(3)
    asyncio.run(llm_mod._get_or_create_llm("nova-lite", 0.0, 256))
    assert _capture_provider == [("bedrock", "us.amazon.nova-2-lite-v1:0")]


def test_openai_models_are_never_proxied(_capture_provider):
    asyncio.run(llm_mod._get_or_create_llm("gpt-4o", 0.0, 4096))
    assert _capture_provider == [("openai", "gpt-4o")]


def test_provider_is_part_of_the_cache_key(_capture_provider):
    """A cached LiteLLM instance must not outlive a tripped breaker."""
    asyncio.run(llm_mod._get_or_create_llm("claude-sonnet-4-6", 0.0, 4096))
    _fail(3)
    asyncio.run(llm_mod._get_or_create_llm("claude-sonnet-4-6", 0.0, 4096))

    assert ("bedrock", "us.anthropic.claude-sonnet-4-6") in _capture_provider
    assert _capture_provider.count(("litellm", "claude-sonnet-4-6")) == 1


def test_same_provider_and_model_hits_the_cache(_capture_provider):
    asyncio.run(llm_mod._get_or_create_llm("claude-sonnet-4-6", 0.0, 4096))
    asyncio.run(llm_mod._get_or_create_llm("claude-sonnet-4-6", 0.0, 4096))
    # one proxy + one fallback instance, created once
    assert len(_capture_provider) == 2


# ── endpoint split ─────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "model_id,expected",
    [
        ("claude-sonnet-4-6", True),
        ("us.anthropic.claude-sonnet-4-6", True),
        ("claude-haiku-4-5", True),
        ("claude-haiku-5-5", True),
        ("claude-sonnet-5-5", True),
        ("nova-lite", False),
        ("us.amazon.nova-micro-v1:0", False),
        ("", False),
    ],
)
def test_anthropic_detection_covers_both_naming_forms(model_id, expected):
    assert _is_anthropic_model(model_id) is expected


@pytest.mark.parametrize(
    "model_id,expected",
    [
        ("claude-sonnet-4-6", True),
        ("us.anthropic.claude-sonnet-4-6", True),
        ("claude-sonnet-5", True),
        ("claude-sonnet-5-5", True),
        ("claude-opus-4-8", True),
        ("claude-haiku-4-5", False),   # rejects output_config.effort
        ("claude-haiku-5-5", False),   # thinks by default; `thinking` would unforce tool_choice
        ("nova-lite", False),
    ],
)
def test_thinking_only_for_adaptive_capable_models(model_id, expected):
    assert _thinking_on(model_id) is (expected and llm_mod.THINKING_ENABLED)


def test_claude_goes_to_anthropic_endpoint_with_thinking(monkeypatch):
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    monkeypatch.setenv("IDGW_BASE_URL", "https://example.invalid")

    llm = asyncio.run(llm_mod._create_litellm_llm("claude-sonnet-4-6", 0.0, 4096))

    assert type(llm).__name__ == "LiteLLMChatAnthropic"
    assert llm.anthropic_api_url == llm_mod.LITELLM_BASE_URL
    assert llm.thinking == {"type": "adaptive"}
    assert llm.output_config == {"effort": llm_mod.THINKING_EFFORT}
    assert llm.temperature is None  # dropped: incompatible with thinking
    assert llm.default_headers["X-Atko-User-Email"] == llm_mod.ATKO_USER_EMAIL


def test_non_claude_goes_to_openai_compatible_endpoint(monkeypatch):
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    monkeypatch.setenv("IDGW_BASE_URL", "https://example.invalid")

    llm = asyncio.run(llm_mod._create_litellm_llm("nova-lite", 0.0, 256))

    assert type(llm).__name__ == "LiteLLMChatOpenAI"
    assert llm.openai_api_base == f"{llm_mod.LITELLM_BASE_URL}/v1"
    assert llm.temperature == 0.0
    assert llm.default_headers["X-Atko-User-Email"] == llm_mod.ATKO_USER_EMAIL


def test_haiku_keeps_temperature_and_sends_no_thinking(monkeypatch):
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    monkeypatch.setenv("IDGW_BASE_URL", "https://example.invalid")

    llm = asyncio.run(llm_mod._create_litellm_llm("claude-haiku-4-5", 0.3, 4096))

    assert llm.thinking is None
    assert llm.temperature == 0.3


def test_haiku_5_5_drops_temperature_and_sends_no_thinking(monkeypatch):
    """Haiku 5.5 400s on any non-default temperature."""
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    monkeypatch.setenv("IDGW_BASE_URL", "https://example.invalid")

    llm = asyncio.run(llm_mod._create_litellm_llm("claude-haiku-5-5", 0.0, 4096))

    assert llm.thinking is None
    assert llm.temperature is None


def test_bedrock_haiku_5_5_drops_temperature(monkeypatch):
    async def _client():
        return object()

    captured = {}
    monkeypatch.setattr(llm_mod, "_get_bedrock_client", _client)
    monkeypatch.setattr(llm_mod, "ChatBedrockConverse", lambda **kw: captured.update(kw))

    asyncio.run(llm_mod._create_bedrock_llm("us.anthropic.claude-haiku-5-5", 0.0, 300))

    assert "temperature" not in captured


def test_sonnet_5_5_drops_temperature_when_thinking_forced_off(monkeypatch):
    """THINKING_EFFORT=off must not fall through to a 400-ing temperature."""
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    monkeypatch.setenv("IDGW_BASE_URL", "https://example.invalid")
    monkeypatch.setattr(llm_mod, "THINKING_ENABLED", False)

    llm = asyncio.run(llm_mod._create_litellm_llm("claude-sonnet-5-5", 0.0, 4096))

    assert llm.thinking is None
    assert llm.temperature is None


# ── thinking delta extraction (both provider shapes) ──────────────────────

def test_extracts_bedrock_reasoning_content_shape():
    item = {"type": "reasoning_content", "reasoning_content": {"text": "step one"}}
    assert _thinking_delta_text(item) == "step one"


def test_extracts_anthropic_thinking_shape():
    item = {"type": "thinking", "thinking": "step one", "signature": "abc"}
    assert _thinking_delta_text(item) == "step one"


@pytest.mark.parametrize(
    "item",
    [
        {"type": "text", "text": "answer"},
        {"type": "tool_use", "name": "search", "input": {}},
        {"type": "thinking", "thinking": ""},                    # signature_delta
        {"type": "reasoning_content", "reasoning_content": {}},  # no text yet
        {"type": "reasoning_content", "reasoning_content": None},
        "not-a-dict",
        None,
    ],
)
def test_returns_none_for_non_thinking_blocks(item):
    assert _thinking_delta_text(item) is None
