"""
LLM Factory - Create LLM instances for different roles and providers.

Two distinct LLM roles:
  1. Router LLM  - small, fast, cheap model (e.g. Claude Haiku)
                   used ONLY for skill classification
  2. Skill LLM   - main reasoning model (e.g. Claude Sonnet, GPT-4o)
                   used for the ReAct loop with tools

Multi-provider support:
  - OpenAI   (GPT models)           → ChatOpenAI (direct to api.openai.com)
  - LiteLLM  (default when enabled) → internal proxy at LITELLM_BASE_URL
    ├─ Claude models → ChatAnthropic  against the proxy's
    └─ everything else → ChatOpenAI   against the proxy's /v1/chat/completions
  - Bedrock  (fallback)             → ChatBedrockConverse
    ├─ Anthropic  (us.anthropic.*, anthropic.*, claude-*)
    ├─ Amazon Nova (us.amazon.nova-*, amazon.nova-*)
    ├─ Amazon Titan (amazon.titan-*)
    ├─ Meta Llama  (us.meta.*, meta.*)
    ├─ Cohere      (cohere.*)
    ├─ Mistral     (mistral.*)
    └─ AI21        (ai21.*)

Provider routing is based on model name prefix:
  'gpt-', 'gpt4', 'o1-', 'o3-'  → OpenAI (unchanged, never proxied)
  Everything else                 → LiteLLM when enabled, else Bedrock

LiteLLM-primary with Bedrock fallback:
    By default (whenever LITELLM_KEY is present) calls go to the internal
    LiteLLM proxy; set LITELLM_ENABLED=false to force Bedrock. A 5-minute
    circuit breaker trips on proxy-health
    failures (429 / 408 / 5xx / 401 / 403 / connection + timeout) and routes
    subsequent calls to Bedrock until it expires. Request-shape errors
    (400 / 422) do not trip it.

    Claude models use ChatAnthropic against the proxy's /v1/messages rather
    than ChatOpenAI against /v1/chat/completions, because langchain_openai
    drops inbound thinking and strips outbound signed thinking blocks.

Responsibilities:
- Create LLM instances from config or skill-level overrides
- Set timeouts, retries, temperature
- Route to correct provider based on model name and proxy health
- Never bind tools here - that happens in skill_executor node
"""
import os
import re
import threading
import time
from collections import deque
from functools import lru_cache
from observability import get_logger
import asyncio
from typing import TYPE_CHECKING, Optional, Union

import boto3
from botocore.config import Config as BotoConfig
from langchain_aws import ChatBedrockConverse

from agent_core.core.config import get_config
from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.core.prompt_config import PromptConfig
from agent_core.utils.cache import LRUCache
from agent_core.utils.env import env_bool

if TYPE_CHECKING:
    from langchain_anthropic import ChatAnthropic
    from langchain_openai import ChatOpenAI

logger = get_logger(__name__)

# ── Adaptive thinking config ──────────────────────────────────────────────
# THINKING_EFFORT controls Anthropic Claude's adaptive-thinking mode on Bedrock.
# Values: "off" | "low" | "medium" | "high". Default "medium".
# Only Anthropic Bedrock models honor this — Nova/Titan/etc. ignore it.
_VALID_EFFORTS = ("off", "low", "medium", "high")
_raw_effort = os.getenv("THINKING_EFFORT", "medium").strip().lower()
if _raw_effort not in _VALID_EFFORTS:
    logger.warning(
        f"THINKING_EFFORT='{_raw_effort}' invalid; expected one of {_VALID_EFFORTS}. "
        f"Falling back to 'medium'."
    )
    _raw_effort = "medium"
THINKING_EFFORT: str = _raw_effort
THINKING_ENABLED: bool = THINKING_EFFORT != "off"

# ── LiteLLM proxy config ──────────────────────────────────────────────────
# LITELLM_KEY is a secret — read from env only, never hardcode or log it.
LITELLM_BASE_URL: str = os.getenv("LITELLM_BASE_URL", "https://llm.atko.ai").rstrip("/")
ATKO_USER_EMAIL: str = os.getenv("ATKO_USER_EMAIL", "okta-one")

_LITELLM_BREAKER_TTL = 300  # cooldown before a half-open probe, seconds
_LITELLM_FAILURE_THRESHOLD = 3  # breaker-worthy failures within the window to trip
_LITELLM_FAILURE_WINDOW_S = 60.0
# A single proxy call slower than this trips the breaker (0 disables).
_LITELLM_LATENCY_TRIP_S = float(os.getenv("LITELLM_LATENCY_TRIP_SECONDS", "30"))

# ── Module-level singletons ────────────────────────────────────────────────
_bedrock_client = None
# Safe to create at module level: since Python 3.10, asyncio.Lock.__init__()
# no longer references the event loop (it just sets _waiters=None, _locked=False).
# The loop is only needed at `await lock.acquire()` time, which always runs
# inside an async context where a loop is guaranteed. The deprecated `loop=`
# parameter was removed in 3.10. Project target: Python 3.12+.
_bedrock_lock = asyncio.Lock()
_llm_cache = LRUCache(max_size=50, ttl=3600)  # 1-hour TTL for LLM instances
_openai_secrets_loaded = False

# In-process circuit breaker for the LiteLLM proxy (per worker, not shared).
# closed -> open (>= threshold failures in window) -> half-open (one probe after
# the cooldown) -> closed on probe success, open again on probe failure.
_breaker_lock = threading.Lock()
_breaker_state = "closed"  # "closed" | "open" | "half_open"
_breaker_failures: deque = deque()
_breaker_open_until = 0.0
_breaker_probe_in_flight = False
_litellm_config_warned = False


# ═══════════════════════════════════════════════════════════════════════════
# Provider detection
# ═══════════════════════════════════════════════════════════════════════════

# OpenAI model prefixes
_OPENAI_KEYWORDS = ("gpt-", "gpt4", "o1-", "o3-")

def _is_openai_model(model_id: str) -> bool:
    """
    Return True if model_id is an OpenAI model.

    Everything else (Anthropic Claude, Amazon Nova/Titan, Meta, Cohere,
    Mistral, AI21) routes through Bedrock Converse API.
    """
    if not model_id:
        return False
    lower = model_id.lower()
    return any(kw in lower for kw in _OPENAI_KEYWORDS)


# Models that support adaptive thinking (`thinking.type: "adaptive"` +
# `output_config.effort`). Per AWS "Adaptive thinking" docs, ONLY these accept
# the effort field — every other Anthropic model (Haiku 4.5, Sonnet/Opus 4.5 and
# older, Claude 3.x) rejects `output_config.effort` with a ValidationException
# ("Extra inputs are not permitted"). Match by family substring so region
# prefixes (us.), version suffixes (-v1:0), and LiteLLM's short names
# (claude-sonnet-4-6) all hit the same entry.
# https://docs.aws.amazon.com/bedrock/latest/userguide/claude-messages-adaptive-thinking.html
_ADAPTIVE_THINKING_MODELS = (
    "claude-opus-5",
    "claude-sonnet-5-5",
    "claude-sonnet-5",
    "claude-opus-4-8",
    "claude-opus-4-7",
    "claude-opus-4-6",
    "claude-sonnet-4-6",
)


def _supports_adaptive_thinking(model_id: str) -> bool:
    """Return True only for models that accept adaptive thinking + effort.

    The thinking config is not merely Anthropic-specific — it is supported on a
    specific set of Claude models. Sending it to any other model (Nova/Titan/
    Meta, or an unsupported Claude like Haiku) errors or is ignored.
    """
    if not model_id:
        return False
    lower = model_id.lower()
    return any(m in lower for m in _ADAPTIVE_THINKING_MODELS)


# Models that 400 on any non-default temperature/top_p/top_k. Kept out of
# _ADAPTIVE_THINKING_MODELS on purpose: sending `thinking` makes langchain drop
# the forced tool_choice that with_structured_output relies on, while these
# models already think adaptively when `thinking` is left unset. Sonnet 5.5 is
# also adaptive-capable; it is listed here for the THINKING_EFFORT=off path.
_NO_SAMPLING_MODELS = (
    "claude-haiku-5-5",
    "claude-sonnet-5-5",
)


def _rejects_sampling_params(model_id: str) -> bool:
    """Return True for models that reject an explicit temperature."""
    if not model_id:
        return False
    lower = model_id.lower()
    return any(m in lower for m in _NO_SAMPLING_MODELS)


def _is_anthropic_model(model_id: str) -> bool:
    """Return True for Claude models, in either Bedrock or LiteLLM naming."""
    if not model_id:
        return False
    return "claude" in model_id.lower()


# ═══════════════════════════════════════════════════════════════════════════
# LiteLLM ↔ Bedrock model naming
# ═══════════════════════════════════════════════════════════════════════════

# LiteLLM has no `nova-2-lite`, so roles configured for nova-2-lite on Bedrock
# use `nova-lite` on the proxy and map back here.
_LITELLM_TO_BEDROCK = {
    "claude-sonnet-5-5": "us.anthropic.claude-sonnet-5-5",
    "claude-sonnet-5": "us.anthropic.claude-sonnet-5",
    "claude-sonnet-4-6": "us.anthropic.claude-sonnet-4-6",
    "claude-haiku-5-5": "us.anthropic.claude-haiku-5-5",
    "claude-haiku-4-5": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
    "claude-opus-5": "us.anthropic.claude-opus-5",
    "claude-opus-4-8": "us.anthropic.claude-opus-4-8",
    "claude-opus-4-7": "us.anthropic.claude-opus-4-7",
    "claude-opus-4-6": "us.anthropic.claude-opus-4-6",
    "nova-lite": "us.amazon.nova-2-lite-v1:0",
    "nova-micro": "us.amazon.nova-micro-v1:0",
    "nova-pro": "us.amazon.nova-pro-v1:0",
}


def fallback_model_name(model_id: str) -> str:
    """Translate a LiteLLM model name to its Bedrock equivalent.

    Unmapped names pass through unchanged, so env already holding Bedrock IDs
    (UAT/prod) is unaffected.
    """
    if not model_id:
        return model_id
    return _LITELLM_TO_BEDROCK.get(model_id, model_id)


# ═══════════════════════════════════════════════════════════════════════════
# LiteLLM circuit breaker
# ═══════════════════════════════════════════════════════════════════════════

def _use_litellm() -> bool:
    """Return True when the LiteLLM proxy should be used (key present, not disabled).

    LiteLLM is on by default; LITELLM_ENABLED=false is a kill switch only.
    """
    global _litellm_config_warned
    if not env_bool("LITELLM_ENABLED", default=True):
        return False
    if not os.getenv("LITELLM_KEY"):
        if not _litellm_config_warned:
            _litellm_config_warned = True
            logger.warning(
                "LITELLM_ENABLED is true but LITELLM_KEY is not set; all LLM "
                "calls will use Bedrock. Check that the key is present in pod "
                "env (see secretsEnvFromSm in cicd/ci.yaml)."
            )
        return False
    return True


def _now() -> float:
    return time.monotonic()


def _breaker_open() -> bool:
    """Return True while the breaker is open and still cooling down."""
    with _breaker_lock:
        return _breaker_state == "open" and _now() < _breaker_open_until


def _trip_disabled() -> bool:
    """Return True when LITELLM_TRIP_DISABLED pins routing to LiteLLM."""
    return env_bool("LITELLM_TRIP_DISABLED")


class _LiteLLMUnavailable(Exception):
    """The proxy is unhealthy or gated; the Bedrock fallback should take over.

    Request-shape errors (400/422) are deliberately not wrapped in this, so they
    surface instead of being masked by a Bedrock retry. ``status_code`` is copied
    from the original error so downstream classification still works.
    """

    def __init__(self, message: str = "", status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


class _BreakerOpenError(_LiteLLMUnavailable):
    """Raised instead of calling the proxy while the breaker is gating it."""


def _open_breaker(reason: str) -> None:
    """Open the breaker for the full cooldown (caller must not hold the lock)."""
    global _breaker_state, _breaker_open_until, _breaker_probe_in_flight
    with _breaker_lock:
        _breaker_state = "open"
        _breaker_open_until = _now() + _LITELLM_BREAKER_TTL
        _breaker_probe_in_flight = False
        _breaker_failures.clear()
    logger.warning(
        f"LiteLLM circuit breaker OPEN for {_LITELLM_BREAKER_TTL}s "
        f"(reason: {reason}); routing LLM calls to Bedrock"
    )


def _record_failure(reason: str, probe: bool = False) -> None:
    """Count a proxy-health failure; open the breaker at the threshold.

    A failed half-open probe re-opens immediately. Failures arriving while the
    breaker is already open never extend the cooldown.
    """
    if _trip_disabled():
        logger.warning(
            f"LiteLLM failure ({reason}) would have tripped the breaker, but "
            f"LITELLM_TRIP_DISABLED is set; staying on LiteLLM"
        )
        return

    if probe:
        _open_breaker(f"half-open probe failed: {reason}")
        return

    with _breaker_lock:
        if _breaker_state != "closed":
            return
        now = _now()
        _breaker_failures.append(now)
        while _breaker_failures and now - _breaker_failures[0] > _LITELLM_FAILURE_WINDOW_S:
            _breaker_failures.popleft()
        count = len(_breaker_failures)
        tripped = count >= _LITELLM_FAILURE_THRESHOLD

    if tripped:
        _open_breaker(f"{count} failures in {_LITELLM_FAILURE_WINDOW_S:g}s, last: {reason}")
    else:
        logger.warning(
            f"LiteLLM failure {count}/{_LITELLM_FAILURE_THRESHOLD} "
            f"within {_LITELLM_FAILURE_WINDOW_S:g}s (reason: {reason})"
        )


def _record_success(probe: bool = False) -> None:
    """A successful half-open probe closes the breaker."""
    global _breaker_state, _breaker_probe_in_flight
    if not probe:
        return
    with _breaker_lock:
        _breaker_state = "closed"
        _breaker_probe_in_flight = False
        _breaker_failures.clear()
    logger.info("LiteLLM circuit breaker CLOSED (half-open probe succeeded)")


def _release_probe() -> None:
    """Abandoned probe (cancelled): let the next call probe instead."""
    global _breaker_probe_in_flight
    with _breaker_lock:
        _breaker_probe_in_flight = False


def _acquire_call() -> bool:
    """Gate a proxy call. Returns True if it is the half-open probe.

    Raises _BreakerOpenError when the call must go to Bedrock instead.
    """
    global _breaker_state, _breaker_probe_in_flight
    with _breaker_lock:
        if _breaker_state == "closed":
            return False
        if _breaker_state == "open":
            if _now() < _breaker_open_until:
                raise _BreakerOpenError("LiteLLM circuit breaker is open")
            _breaker_state = "half_open"
        if _breaker_probe_in_flight:
            raise _BreakerOpenError("LiteLLM half-open probe in flight")
        _breaker_probe_in_flight = True
    logger.info("LiteLLM circuit breaker HALF-OPEN; sending one probe call")
    return True


def _reset_breaker() -> None:
    """Close the breaker and clear all counters. Used by tests."""
    global _breaker_state, _breaker_open_until, _breaker_probe_in_flight
    with _breaker_lock:
        _breaker_state = "closed"
        _breaker_open_until = 0.0
        _breaker_probe_in_flight = False
        _breaker_failures.clear()


def _status_code_of(exc: BaseException) -> Optional[int]:
    """Best-effort HTTP status extraction across SDK exception shapes."""
    for attr in ("status_code", "http_status", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    response = getattr(exc, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) else None


# Statuses meaning the proxy is unhealthy/unusable. 400/422 are excluded on
# purpose — request-shape bugs on our side should surface, not be masked.
_BREAKER_TRIP_STATUSES = frozenset({401, 403, 408, 429})


def _should_trip_breaker(exc: BaseException) -> Optional[str]:
    """Return a reason string when *exc* means the proxy is unhealthy, else None."""
    status = _status_code_of(exc)
    if status is not None:
        if status in _BREAKER_TRIP_STATUSES or status >= 500:
            return f"HTTP {status}"
        return None  # 400/422 and other 4xx: our bug, not proxy health

    # No status → transport-level failure (DNS, refused, reset, timeout).
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, ConnectionError, OSError)):
        return type(exc).__name__

    name = type(exc).__name__
    if "Timeout" in name or "Connection" in name or "APIError" in name:
        return name
    return None


def _slow_call_reason(start: float) -> Optional[str]:
    """Return a reason string when a call started at *start* exceeded the latency limit."""
    if _LITELLM_LATENCY_TRIP_S <= 0:
        return None
    elapsed = time.monotonic() - start
    if elapsed > _LITELLM_LATENCY_TRIP_S:
        return f"latency {elapsed:.1f}s > {_LITELLM_LATENCY_TRIP_S:g}s"
    return None


def _settle_call(probe: bool, exc: Optional[BaseException], start: float) -> Optional[str]:
    """Feed a finished proxy call's outcome into the breaker.

    Returns the unhealthy-proxy reason for *exc* (None if it is not one).
    """
    abandoned = isinstance(exc, (asyncio.CancelledError, GeneratorExit))
    error_reason = _should_trip_breaker(exc) if exc is not None else None
    reason = error_reason
    if reason is None and not abandoned:
        reason = _slow_call_reason(start)
    if reason:
        _record_failure(reason, probe)
    elif abandoned:
        if probe:
            _release_probe()
    else:
        # Success, or a 400/422 that still proves the proxy answered.
        _record_success(probe)
    return error_reason


class _LiteLLMBreakerMixin:
    """Gate proxy calls through the circuit breaker and report their outcome.

    ainvoke / astream / with_structured_output / bind_tools all funnel down to
    ``_agenerate`` / ``_astream``, so wrapping those two covers every call site.
    While the breaker gates the proxy, ``_BreakerOpenError`` is raised so the
    Bedrock fallback runnable takes over; real call errors pass through unchanged.
    """

    async def _agenerate(self, *args, **kwargs):  # type: ignore[override]
        probe = _acquire_call()
        start = time.monotonic()
        try:
            result = await super()._agenerate(*args, **kwargs)
        except BaseException as exc:
            if _settle_call(probe, exc, start):
                raise _LiteLLMUnavailable(str(exc), _status_code_of(exc)) from exc
            raise
        _settle_call(probe, None, start)
        return result

    async def _astream(self, *args, **kwargs):  # type: ignore[override]
        probe = _acquire_call()
        start = time.monotonic()
        try:
            async for chunk in super()._astream(*args, **kwargs):
                yield chunk
        except BaseException as exc:
            if _settle_call(probe, exc, start):
                raise _LiteLLMUnavailable(str(exc), _status_code_of(exc)) from exc
            raise
        _settle_call(probe, None, start)


# ═══════════════════════════════════════════════════════════════════════════
# OpenAI helpers
# ═══════════════════════════════════════════════════════════════════════════

def _thinking_on(model_id: str) -> bool:
    """Return True when adaptive thinking should be sent for *model_id*."""
    return THINKING_ENABLED and _supports_adaptive_thinking(model_id)


def _load_openai_secrets():
    """
    Load OpenAI API key from AWS Secrets Manager into os.environ.
    Called once (lazily) before creating the first OpenAI LLM.
    Mirrors react_agent's LLMService._load_secrets() → SecretsManager.get_openai_api_key().
    """
    global _openai_secrets_loaded
    if _openai_secrets_loaded:
        return

    # If already in env, skip Secrets Manager round-trip
    if os.environ.get("OPENAI_API_KEY"):
        _openai_secrets_loaded = True
        logger.info("OpenAI API key already present in environment")
        return

    try:
        from agent_core.core.secrets import SecretsManager
        sm = SecretsManager()
        sm.get_openai_api_key()  # sets OPENAI_API_KEY in os.environ
    except Exception as e:
        logger.exception("Failed to load OpenAI API key from Secrets Manager", **error_log_fields(e, default_code=ErrorCode.LLM_INVOCATION_FAILED))

    _openai_secrets_loaded = True


async def _create_openai_llm(
    model_id: str,
    temperature: Optional[float],
    max_tokens: int,
):
    """Create a ChatOpenAI instance (lazy-import to avoid hard dependency)."""
    from langchain_openai import ChatOpenAI

    # Ensure API key is available
    await asyncio.to_thread(_load_openai_secrets)

    kwargs = {"model": model_id, "max_tokens": max_tokens}
    if temperature is not None:
        kwargs["temperature"] = temperature

    llm = ChatOpenAI(**kwargs)
    logger.info(f"Created OpenAI LLM: {model_id}")
    return llm


# ═══════════════════════════════════════════════════════════════════════════
# LiteLLM proxy helpers
# ═══════════════════════════════════════════════════════════════════════════

def _litellm_headers() -> dict:
    """Headers sent on every proxy request (attribution / gateway routing)."""
    return {"X-Atko-User-Email": ATKO_USER_EMAIL}


@lru_cache(maxsize=2)
def _litellm_anthropic_cls():
    """Breaker-wrapped ChatAnthropic class, built once."""
    from langchain_anthropic import ChatAnthropic

    return type("LiteLLMChatAnthropic", (_LiteLLMBreakerMixin, ChatAnthropic), {})


@lru_cache(maxsize=2)
def _litellm_openai_cls():
    """Breaker-wrapped ChatOpenAI class, built once."""
    from langchain_openai import ChatOpenAI

    return type("LiteLLMChatOpenAI", (_LiteLLMBreakerMixin, ChatOpenAI), {})


async def _create_litellm_llm(
    model_id: str,
    temperature: Optional[float],
    max_tokens: int,
):
    """Create a chat model pointed at the internal LiteLLM proxy.

    Claude models go to the Anthropic-native ``/v1/messages`` via ChatAnthropic
    (preserves thinking); everything else goes to ``/v1/chat/completions`` via
    ChatOpenAI.
    """
    api_key = os.environ["LITELLM_KEY"]  # presence guaranteed by _use_litellm()
    cfg = get_config()
    thinking_on_this_call = _thinking_on(model_id)

    if _is_anthropic_model(model_id):
        kwargs = {
            "model": model_id,
            "max_tokens": max_tokens,
            "base_url": LITELLM_BASE_URL,
            "api_key": api_key,
            "default_headers": _litellm_headers(),
            "timeout": cfg["LLM_TIMEOUT"],
            "max_retries": 2,
        }
        if thinking_on_this_call:
            # Same shape the Bedrock path sends, as native params. Temperature
            # is dropped because it is incompatible with thinking.
            kwargs["thinking"] = {"type": "adaptive"}
            kwargs["output_config"] = {"effort": THINKING_EFFORT}
            if temperature is not None:
                logger.info(
                    f"Adaptive thinking enabled for {model_id}; dropping "
                    f"temperature={temperature} (incompatible)"
                )
        elif temperature is not None and not _rejects_sampling_params(model_id):
            kwargs["temperature"] = temperature

        llm = await asyncio.to_thread(_litellm_anthropic_cls(), **kwargs)
        endpoint = "/v1/messages"
    else:
        kwargs = {
            "model": model_id,
            "max_tokens": max_tokens,
            "base_url": f"{LITELLM_BASE_URL}/v1",
            "api_key": api_key,
            "default_headers": _litellm_headers(),
            "timeout": cfg["LLM_TIMEOUT"],
            "max_retries": 2,
        }
        if temperature is not None:
            kwargs["temperature"] = temperature

        llm = await asyncio.to_thread(_litellm_openai_cls(), **kwargs)
        endpoint = "/v1/chat/completions"

    logger.info(
        f"Created LiteLLM LLM: {model_id} (endpoint={endpoint})"
        + (f" (adaptive thinking, effort={THINKING_EFFORT})" if thinking_on_this_call else "")
    )
    return llm


# ═══════════════════════════════════════════════════════════════════════════
# Bedrock helpers (Anthropic Claude, Amazon Nova/Titan, Meta, Cohere, etc.)
# All non-OpenAI models route through Bedrock Converse API.
#
# Supported model ID examples:
#   Anthropic:  us.anthropic.claude-sonnet-4-6
#   Nova:       us.amazon.nova-2-lite-v1:0
#               us.amazon.nova-pro-v1:0
#               us.amazon.nova-lite-v1:0
#   Titan:      amazon.titan-text-express-v1
#               amazon.titan-text-premier-v1:0
#   Meta:       us.meta.llama3-2-90b-instruct-v1:0
#   Cohere:     cohere.command-r-plus-v1:0
#   Mistral:    mistral.mistral-large-2407-v1:0
#   AI21:       ai21.jamba-1-5-large-v1:0
# ═══════════════════════════════════════════════════════════════════════════

async def _get_bedrock_client():
    """Return a cached bedrock-runtime boto3 client (created once)."""
    global _bedrock_client
    if _bedrock_client is not None:
        return _bedrock_client

    async with _bedrock_lock:
        if _bedrock_client is None:
            cfg = get_config()
            boto_config = BotoConfig(
                connect_timeout=15,
                read_timeout=cfg["LLM_TIMEOUT"],
                tcp_keepalive=True,
                # LLM calls stream via astream_to_message() (Bedrock
                # ConverseStream), so read_timeout is a PER-CHUNK
                # (time-to-next-token) budget, NOT a budget for the whole
                # generation. A short value (~20s) therefore kills a genuinely
                # stalled stream fast instead of hanging for minutes, and
                # standard retries recover transient connect / time-to-first-
                # token failures on a fresh connection. (This is the reason the
                # earlier "20s × 3 attempts could idle ~60s" hazard no longer
                # applies: under streaming the timeout no longer covers the
                # full model response.)
                retries={"max_attempts": 3, "mode": "standard"},
            )
            _bedrock_client = await asyncio.to_thread(
                boto3.client,
                "bedrock-runtime",
                region_name=cfg["AWS_REGION"],
                config=boto_config,
            )
            logger.info(
                "Created Bedrock client "
                f"(region={cfg['AWS_REGION']}, read_timeout={cfg['LLM_TIMEOUT']}s)"
            )
    return _bedrock_client


async def _create_bedrock_llm(
    model_id: str,
    temperature: Optional[float],
    max_tokens: int,
) -> ChatBedrockConverse:
    """Create a ChatBedrockConverse instance.

    When ``THINKING_ENABLED`` is set and the model supports adaptive thinking,
    injects adaptive-thinking config via ``additional_model_request_fields`` and
    strips ``temperature`` (thinking is incompatible with sampling controls
    per AWS Bedrock docs). Models that don't support it (Nova/Titan, or Claude
    models like Haiku) are created as a plain Converse call.
    """
    client = await _get_bedrock_client()

    kwargs = {"client": client, "model": model_id, "max_tokens": max_tokens}

    thinking_on_this_call = _thinking_on(model_id)
    if thinking_on_this_call:
        kwargs["additional_model_request_fields"] = {
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": THINKING_EFFORT},
        }
        if temperature is not None:
            logger.info(
                f"Adaptive thinking enabled for {model_id}; dropping "
                f"temperature={temperature} (incompatible per AWS docs)"
            )
    elif temperature is not None and not _rejects_sampling_params(model_id):
        kwargs["temperature"] = temperature

    llm = await asyncio.to_thread(ChatBedrockConverse, **kwargs)
    logger.info(
        f"Created Bedrock LLM: {model_id}"
        + (f" (adaptive thinking, effort={THINKING_EFFORT})" if thinking_on_this_call else "")
    )
    return llm


# ── Unified cache + factory ────────────────────────────────────────────────

async def _get_or_create_llm(
    model_id: str,
    temperature: Optional[float],
    max_tokens: int,
) -> Union[ChatBedrockConverse, "ChatAnthropic", "ChatOpenAI"]:
    """
    Get a cached LLM or create a new one, routing to the correct provider.

    The provider is part of the cache key — instances live an hour, so without
    it a cached proxy instance would outlive a tripped breaker.
    """
    if _is_openai_model(model_id):
        provider = "openai"
    elif _use_litellm() and not _breaker_open():
        provider = "litellm"
    else:
        provider = "bedrock"

    resolved_model = fallback_model_name(model_id) if provider == "bedrock" else model_id

    cache_key = f"{provider}:{resolved_model}:{temperature}:{max_tokens}"
    cached = _llm_cache.get(cache_key)
    if cached is not None:
        return cached

    if provider == "openai":
        llm = await _create_openai_llm(resolved_model, temperature, max_tokens)
    elif provider == "litellm":
        primary = await _create_litellm_llm(resolved_model, temperature, max_tokens)
        try:
            bedrock = await _create_bedrock_llm(
                fallback_model_name(resolved_model), temperature, max_tokens
            )
        except Exception as e:
            logger.warning(f"Bedrock fallback unavailable for {resolved_model}: {e}")
            bedrock = None
        # Proxy-health errors (or a gated call) retry on Bedrock within the same
        # request; astream only falls back before the first chunk.
        llm = (
            primary.with_fallbacks([bedrock], exceptions_to_handle=(_LiteLLMUnavailable,))
            if bedrock is not None
            else primary
        )
    else:
        llm = await _create_bedrock_llm(resolved_model, temperature, max_tokens)

    _llm_cache.set(cache_key, llm)
    logger.info(f"LLM cached: {resolved_model} (provider={provider})")
    return llm


# ── Streaming invocation helper ─────────────────────────────────────────────

# Matches a minimal run of characters ending in one or more sentence terminators,
# followed by whitespace or end-of-string. Used to peel completed sentences off
# a growing thinking-content buffer without breaking mid-sentence.
_THINKING_SENTENCE_RE = re.compile(r".+?[.!?\n]+(?=\s|$)", re.DOTALL)
_THINKING_TOOL_TAG_RE = re.compile(
    r"<\s*(function_calls|tool_calls|tool_call|invoke|parameter)\b",
    re.IGNORECASE,
)


def _split_thinking_tool_markup(buffer: str, final: bool) -> tuple[str, str]:
    """Return visible thinking text and any incomplete internal markup.

    Bedrock can stream Anthropic's internal XML-like tool protocol inside
    ``reasoning_content``. Complete blocks are discarded. When an opening tag
    arrives without its closing tag, retain it for the next stream chunk so no
    fragment can leak into the UI.
    """
    visible: list[str] = []
    cursor = 0
    while True:
        match = _THINKING_TOOL_TAG_RE.search(buffer, cursor)
        if match is None:
            visible.append(buffer[cursor:])
            return "".join(visible), ""

        visible.append(buffer[cursor:match.start()])
        tag = match.group(1)
        close_re = re.compile(rf"</\s*{re.escape(tag)}\s*>", re.IGNORECASE)
        close = close_re.search(buffer, match.end())
        if close is None:
            if final:
                return "".join(visible), ""
            return "".join(visible), buffer[match.start():]
        cursor = close.end()


def _thinking_delta_text(item) -> Optional[str]:
    """Extract streamed thinking text from a content block, provider-agnostically.

    Bedrock emits ``{"type": "reasoning_content", "reasoning_content": {"text"}}``;
    the LiteLLM proxy emits ``{"type": "thinking", "thinking": ...}``. Returns
    None for any other block.
    """
    if not isinstance(item, dict):
        return None

    block_type = item.get("type")
    if block_type == "reasoning_content":
        rc = item.get("reasoning_content") or {}
        text = rc.get("text") if isinstance(rc, dict) else None
    elif block_type == "thinking":
        text = item.get("thinking")
    else:
        return None

    return text if isinstance(text, str) and text else None


def _flush_thinking_buffer(
    buffer: str,
    node: str,
    message_id: str,
    final: bool,
) -> str:
    """Push completed sentences from *buffer* to the thinking-steps UI.

    Returns the unflushed remainder (a partial sentence still waiting for its
    terminator). On ``final=True`` the entire remaining buffer is pushed even
    without a terminator.
    """
    from agent_core.services.status import push_thinking_step  # local: avoid cycle

    if not buffer:
        return ""

    visible_buffer, withheld_markup = _split_thinking_tool_markup(buffer, final)
    # A protocol block is a natural boundary: flush safe prose immediately
    # before withholding the incomplete block for the next chunk.
    flush_all_visible = final or bool(withheld_markup)

    matches = list(_THINKING_SENTENCE_RE.finditer(visible_buffer))
    if not matches:
        if flush_all_visible:
            text = visible_buffer.strip()
            if text:
                push_thinking_step(node, text, message_id=message_id)
            return withheld_markup
        return visible_buffer

    for m in matches:
        text = m.group().strip()
        if text:
            push_thinking_step(node, text, message_id=message_id)

    remainder = visible_buffer[matches[-1].end():].lstrip()
    if flush_all_visible and remainder.strip():
        push_thinking_step(node, remainder.strip(), message_id=message_id)
        remainder = ""
    return remainder + withheld_markup


async def astream_to_message(
    llm,
    messages,
    *,
    thinking_node: Optional[str] = None,
    thinking_message_id: Optional[str] = None,
    **kwargs,
):
    """Invoke an LLM via streaming and aggregate the chunks into one message.

    Uses Bedrock's ConverseStream API (``ChatBedrockConverse.astream``) instead
    of the blocking ``Converse`` call, then folds the streamed chunks back into
    a single message. Two reasons this matters for the EKS → Bedrock path:

      1. botocore ``read_timeout`` becomes a PER-CHUNK (time-to-next-token)
         budget rather than a budget for the whole generation, so a long answer
         streams continuously and never trips the socket read timeout.
      2. Bytes flow continuously, keeping the TCP connection (and any NAT
         mapping on the path) warm instead of sitting idle while the model
         generates. Idle flows are what get dropped — surfacing as a
         ReadTimeoutError only after the full timeout elapses.

    The aggregated ``AIMessageChunk`` is a drop-in for the ``AIMessage`` that
    ``ainvoke`` would return: ``.content``, ``.tool_calls``, ``.usage_metadata``
    and ``.response_metadata`` are all populated. Works with tool-bound
    runnables (``llm.bind_tools(...)``).

    Do NOT use with ``with_structured_output`` runnables — those stream partial
    parses and must keep using ``ainvoke``.

    Adaptive-thinking streaming:
        When ``thinking_node`` is set and the underlying model streams thinking
        blocks, the deltas are buffered and pushed as thinking-step entries on
        sentence boundaries. Both provider shapes are handled (see
        ``_thinking_delta_text``). Pass ``thinking_message_id`` from
        ``state.get("_thinking_message_id")`` for parallel-branch isolation;
        falls back to the outer-graph default.
    """
    # Resolve message_id lazily so tests that don't import status.py still work.
    _msg_id: Optional[str] = None
    if thinking_node:
        from agent_core.services.status import THINKING_MESSAGE_ID
        _msg_id = thinking_message_id or THINKING_MESSAGE_ID

    aggregate = None
    thinking_buffer = ""

    async for chunk in llm.astream(messages, **kwargs):
        if thinking_node and isinstance(getattr(chunk, "content", None), list):
            for item in chunk.content:
                text = _thinking_delta_text(item)
                if text:
                    thinking_buffer += text
            if thinking_buffer:
                thinking_buffer = _flush_thinking_buffer(
                    thinking_buffer, thinking_node, _msg_id, final=False,
                )
        aggregate = chunk if aggregate is None else aggregate + chunk

    if thinking_node and thinking_buffer.strip():
        _flush_thinking_buffer(thinking_buffer, thinking_node, _msg_id, final=True)

    if aggregate is None:
        # Empty stream (defensive) — fall back to a single blocking call so a
        # caller never receives None where it expects a message.
        return await llm.ainvoke(messages, **kwargs)
    return aggregate


# ── Public factories ──────────────────────────────────────────────────────

async def get_router_llm() -> ChatBedrockConverse:
    """
    Return a small/fast LLM for skill routing classification.
    Uses ROUTER_MODEL from PromptConfig (Amazon Nova 2 Lite). If that model is
    unavailable in-region, falls back to get_skill_llm() (Sonnet) so the LLM
    fallback path in SkillRouter never raises unhandled.
    """
    try:
        return await _get_or_create_llm(
            model_id=PromptConfig.ROUTER_MODEL,
            temperature=PromptConfig.ROUTER_TEMPERATURE,
            max_tokens=PromptConfig.ROUTER_MAX_TOKENS,
        )
    except Exception as e:
        logger.warning(
            f"get_router_llm: ROUTER_MODEL '{PromptConfig.ROUTER_MODEL}' unavailable "
            f"({e}); falling back to skill LLM"
        )
        return await get_skill_llm()


async def get_skill_llm():
    """
    Return the main reasoning LLM for a skill.

    Multi-provider: routes to ChatOpenAI for GPT models,
    ChatBedrockConverse for everything else.

    NOTE: do NOT bind_tools here - executor node does that dynamically.
    """
    return await _get_or_create_llm(
        model_id=PromptConfig.SKILL_MODEL,
        temperature=PromptConfig.SKILL_TEMPERATURE,
        max_tokens=PromptConfig.SKILL_MAX_TOKENS,
    )


async def get_reasoner_llm():
    """
    Return the strong LLM for the Reasoner orchestration loop.

    Uses REASONER_MODEL from PromptConfig if set, otherwise falls back
    to SKILL_MODEL (Sonnet). Override with Opus for stronger
    reasoning at higher cost.

    NOTE: do NOT bind_tools here - reasoner_think node does that dynamically.
    """
    model_id = PromptConfig.REASONER_MODEL or PromptConfig.SKILL_MODEL
    max_tokens = PromptConfig.REASONER_MAX_TOKENS or PromptConfig.SKILL_MAX_TOKENS

    return await _get_or_create_llm(
        model_id=model_id,
        temperature=PromptConfig.SKILL_TEMPERATURE,
        max_tokens=max_tokens,
    )


async def get_tone_llm():
    """
    Return the LLM used by postprocess for tone rewriting.

    Defaults to Nova 2 Lite (TONE_MODEL in PromptConfig). Override via the
    TONE_MODEL env var. Reads at call time so the model can be swapped
    without restarting the process.
    """
    model_id = os.environ.get("TONE_MODEL") or PromptConfig.TONE_MODEL
    return await _get_or_create_llm(
        model_id=model_id,
        temperature=PromptConfig.SKILL_TEMPERATURE,
        max_tokens=PromptConfig.TONE_MAX_TOKENS,
    )


async def get_followup_llm():
    """
    Return an ultra-cheap LLM for follow-up detection and small-talk.
    Uses FOLLOWUP_MODEL from PromptConfig (Amazon Nova 2 Lite).
    Called on turn 2+ to classify followup / unrelated / direct,
    and also used by FallbackNode for general chit-chat.
    """
    return await _get_or_create_llm(
        model_id=PromptConfig.FOLLOWUP_MODEL,
        temperature=PromptConfig.FOLLOWUP_TEMPERATURE,
        max_tokens=PromptConfig.FOLLOWUP_MAX_TOKENS,
    )


async def get_followup_classifier_llm():
    """
    Return the LLM for the turn 2+ follow-up RESOLVER (two-axis classification).

    Separate factory from get_followup_llm so the resolver's model/budget can be
    tuned independently. Uses FOLLOWUP_CLASSIFIER_MODEL (defaults to
    FOLLOWUP_MODEL) with a larger token budget — the resolver's schema (two enums
    + a full-sentence resolved_request) overflows the 300-token follow-up cap,
    and on truncation with_structured_output raises → silent misroute.
    """
    return await _get_or_create_llm(
        model_id=PromptConfig.FOLLOWUP_CLASSIFIER_MODEL,
        temperature=PromptConfig.FOLLOWUP_TEMPERATURE,
        max_tokens=PromptConfig.FOLLOWUP_CLASSIFIER_MAX_TOKENS,
    )


async def get_topic_detection_llm():
    """
    Return the smallest/fastest LLM for query-time topic extraction.

    Uses TOPIC_DETECTION_MODEL from PromptConfig (Amazon Nova Micro). If that
    model is unavailable in-region (Bedrock ValidationException / access error),
    fall back to the follow-up LLM (Nova 2 Lite) so query-time topic extraction
    still works. Callers (QueryTopicExtractor) additionally degrade to
    embedding the raw query if extraction returns nothing.
    """
    try:
        return await _get_or_create_llm(
            model_id=PromptConfig.TOPIC_DETECTION_MODEL,
            temperature=PromptConfig.TOPIC_DETECTION_TEMPERATURE,
            max_tokens=PromptConfig.TOPIC_DETECTION_MAX_TOKENS,
        )
    except Exception as e:
        logger.warning(
            f"get_topic_detection_llm: TOPIC_DETECTION_MODEL "
            f"'{PromptConfig.TOPIC_DETECTION_MODEL}' unavailable "
            f"({e}); falling back to follow-up LLM"
        )
        return await get_followup_llm()
