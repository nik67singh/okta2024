"""Request-local stage evidence without changing retries, routing or fallbacks."""

import contextvars
import asyncio
import functools
import os
import re
import sys
import threading
import time

from _patchlib import log

request_observation = contextvars.ContextVar("claude_request_observation", default=None)
_survivors = set()
_monitors = set()


def track_survivor(task, request_id):
    if task in _survivors:
        return
    _survivors.add(task)

    def finished(done):
        _survivors.discard(done)
        kind = (
            None
            if done.cancelled()
            else type(done.exception()).__name__
            if done.exception()
            else None
        )
        log(
            f"LITELLM_CLEANUP request_id={request_id} worker_pid={os.getpid()} remaining={len(_survivors)} exception_type={kind}"
        )

    task.add_done_callback(finished)


def start_loop_monitor():
    """One diagnostic watchdog per worker loop; never captures locals or prompts."""
    if os.getenv("LITELLM_LOOP_MONITOR", "false").lower() != "true":
        return
    loop = asyncio.get_running_loop()
    if loop in _monitors:
        return
    _monitors.add(loop)
    thread_id = threading.get_ident()
    state = {"beat": time.monotonic(), "reported": 0.0}

    def beat():
        state["beat"] = time.monotonic()
        loop.call_later(1, beat)

    beat()

    def watch():
        while not loop.is_closed():
            time.sleep(1)
            now = time.monotonic()
            lag = now - state["beat"]
            if lag < 5 or now - state["reported"] < 60:
                continue
            state["reported"] = now
            frame = sys._current_frames().get(thread_id)
            stack = []
            while frame is not None and len(stack) < 12:
                stack.append(
                    f"{os.path.basename(frame.f_code.co_filename)}:{frame.f_code.co_name}:{frame.f_lineno}"
                )
                frame = frame.f_back
            log(
                f"LITELLM_LOOP_LAG worker_pid={os.getpid()} seconds={lag:.3f} stack={stack}"
            )
        _monitors.discard(loop)

    threading.Thread(target=watch, name="inference-loop-watchdog", daemon=True).start()


def timed(stage, original):
    @functools.wraps(original)
    async def wrapped(*args, **kwargs):
        observation = request_observation.get()
        started = time.monotonic()
        try:
            return await original(*args, **kwargs)
        finally:
            if observation is not None:
                key = stage + "_seconds"
                observation[key] = round(
                    observation.get(key, 0) + time.monotonic() - started, 3
                )

    return wrapped


def is_claude(model):
    return isinstance(model, str) and (
        model.startswith("claude-") or "/claude-" in model or ".claude-" in model
    )


def apply():
    from litellm import Router

    original = Router.make_call
    if getattr(original, "_okta_claude_observation", False):
        return

    @functools.wraps(original)
    async def make_call(self, original_function, *args, **kwargs):
        observation = request_observation.get()
        if observation is not None:
            if observation.get("_stream_committed"):
                raise RuntimeError("Refusing provider replay after stream output")
            expires_at = observation.get("_expires_at")
            if expires_at is not None:
                remaining = (
                    expires_at
                    - time.monotonic()
                    - observation.get("_cleanup_reserve", 5)
                )
                if remaining <= 0:
                    raise TimeoutError("Inference elapsed budget exhausted")
                for field in ("timeout", "stream_timeout"):
                    value = kwargs.get(field)
                    if value is None or isinstance(value, (float, int)):
                        kwargs[field] = (
                            min(value, remaining) if value is not None else remaining
                        )
            observation.setdefault("provider_start", time.monotonic())
            observation["attempts"] += 1
            model = kwargs.get("model")
            if isinstance(model, str) and re.fullmatch(
                r"[a-zA-Z0-9_.:/-]{1,128}", model
            ):
                models = observation.setdefault("attempted_models", [])
                if model not in models:
                    models.append(model)
        try:
            return await original(self, original_function, *args, **kwargs)
        except Exception as exc:
            if observation is not None:
                chain = exc
                seen = set()
                while chain is not None and id(chain) not in seen:
                    seen.add(id(chain))
                    kind = type(chain).__name__
                    if kind in {"ConnectTimeout", "ConnectError"}:
                        observation["failure_stage"] = "provider_connect"
                    elif kind in {"ReadTimeout", "ReadError", "RemoteProtocolError"}:
                        observation["failure_stage"] = "provider_read"
                    chain = chain.__cause__ or chain.__context__
                observation.setdefault("failure_stage", "provider_request")
                observation["provider_exception_type"] = type(exc).__name__
            raise

    make_call._okta_claude_observation = True
    Router.make_call = make_call
    from litellm.proxy import proxy_server
    from litellm.proxy.utils import ProxyLogging
    from litellm.proxy.guardrails.guardrail_hooks.bedrock_guardrails import (
        BedrockGuardrail,
    )

    ProxyLogging.pre_call_hook = timed("pre_call_hooks", ProxyLogging.pre_call_hook)
    BedrockGuardrail.apply_guardrail = timed(
        "bedrock_guardrail", BedrockGuardrail.apply_guardrail
    )

    # Dependencies were captured by FastAPI during route registration, so
    # replacing only the module-level auth function would not instrument them.
    def instrument(dependency):
        call = dependency.call
        if getattr(call, "__name__", "") == "user_api_key_auth" and not getattr(
            call, "_okta_timed_auth", False
        ):
            dependency.call = timed("auth", call)
            dependency.call._okta_timed_auth = True
        for child in dependency.dependencies:
            instrument(child)

    for route in proxy_server.app.routes:
        dependency = getattr(route, "dependant", None)
        if dependency is not None:
            instrument(dependency)
    log(
        "Installed inference auth/hooks/attempt timing and remaining-budget clamp; fallback order unchanged"
    )
