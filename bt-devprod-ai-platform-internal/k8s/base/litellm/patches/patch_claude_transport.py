"""ASGI upload safety and a shared elapsed deadline for HTTP inference."""

import asyncio
import contextlib
import functools
import json
import os
import re
import tempfile
import time
import uuid

from _patchlib import log
from inference_stream import AnthropicFrames, StreamFrames, error_body, error_frame  # noqa: F401
from patch_claude_observability import (
    request_observation,
    track_survivor,
    start_loop_monitor,
)

MESSAGE_PATHS = {"/messages", "/v1/messages"}
RESPONSE_PATHS = {"/responses", "/v1/responses"}
PATHS = MESSAGE_PATHS | RESPONSE_PATHS | {"/chat/completions", "/v1/chat/completions"}


class ClaudeTransportMiddleware:
    """Name retained for patch compatibility; covers every HTTP inference model."""

    def __init__(self, app, upload_idle=60, deadline=1800, cleanup_reserve=5):
        self.app = app
        self.upload_idle = upload_idle
        self.deadline = deadline
        self.cleanup_reserve = cleanup_reserve

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope.get("method") != "POST"
            or scope.get("path") not in PATHS
        ):
            return await self.app(scope, receive, send)
        start_loop_monitor()
        protocol = (
            "anthropic"
            if scope["path"] in MESSAGE_PATHS
            else "responses"
            if scope["path"] in RESPONSE_PATHS
            else "chat"
        )
        headers = dict(scope.get("headers", []))
        supplied_id = headers.get(b"x-request-id", b"").decode("ascii", errors="ignore")
        request_id = (
            supplied_id
            if re.fullmatch(r"[a-zA-Z0-9_.:-]{1,128}", supplied_id)
            else str(uuid.uuid4())
        )
        scope = {
            **scope,
            "headers": [
                (k, v) for k, v in scope.get("headers", []) if k != b"x-request-id"
            ]
            + [(b"x-request-id", request_id.encode())],
        }
        started_at = time.monotonic()
        observation = {
            "request_id": request_id,
            "protocol": protocol,
            "worker_pid": os.getpid(),
            "http_version": scope.get("http_version"),
            "received_bytes": 0,
            "attempts": 0,
        }
        declared = headers.get(b"content-length", b"")
        observation["declared_bytes"] = int(declared) if declared.isdigit() else None
        agent = headers.get(b"user-agent", b"").decode("ascii", errors="ignore")
        version = re.search(r"(?:claude-cli|codex_cli_rs)/([0-9.]+)", agent)
        observation["client_version"] = version.group(1) if version else None

        async def fail_http(status, message):
            body = json.dumps(
                error_body(status, message, request_id, protocol == "anthropic")
            ).encode()
            await send(
                {
                    "type": "http.response.start",
                    "status": status,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"x-request-id", request_id.encode()),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body, "more_body": False})

        def report(outcome):
            observation["outcome"] = outcome
            if observation.get("status") in {401, 403} and not observation["attempts"]:
                observation["failure_stage"] = "auth"
            if outcome == "complete" and "provider_exception_type" in observation:
                observation["recovered"] = True
            observation["total_seconds"] = round(time.monotonic() - started_at, 3)
            provider_start = observation.pop("provider_start", None)
            if provider_start is not None:
                observation["precall_seconds"] = round(
                    provider_start - started_at - observation.get("upload_seconds", 0),
                    3,
                )
            public = {
                key: value
                for key, value in observation.items()
                if not key.startswith("_")
            }
            log(
                "LITELLM_RELIABILITY outcome="
                + outcome
                + " "
                + json.dumps(public, sort_keys=True)
            )

        # Spill before auth; upstream otherwise swallows incomplete bodies as {}.
        with tempfile.SpooledTemporaryFile(max_size=1024 * 1024) as body_file:
            last_data = time.monotonic()
            while True:
                try:
                    async with asyncio.timeout(
                        max(0, self.upload_idle - (time.monotonic() - last_data))
                    ):
                        message = await receive()
                except TimeoutError:
                    report("upload_idle_timeout")
                    return await fail_http(
                        408, "Request upload stalled; inference was not started."
                    )
                if message["type"] == "http.disconnect":
                    report("upload_disconnect")
                    return
                data = message.get("body", b"")
                if data:
                    body_file.write(data)
                    observation["received_bytes"] += len(data)
                    last_data = time.monotonic()
                if not message.get("more_body", False):
                    break
            observation["upload_seconds"] = round(time.monotonic() - started_at, 3)
            expires_at = time.monotonic() + self.deadline
            observation["_expires_at"] = expires_at
            observation["_cleanup_reserve"] = self.cleanup_reserve
            if (
                observation["declared_bytes"] is not None
                and observation["declared_bytes"] != observation["received_bytes"]
            ):
                report("upload_length_mismatch")
                return await fail_http(
                    400, "Incomplete request body; inference was not started."
                )
            body_file.seek(0)
            try:
                payload = json.load(body_file)
            except (ValueError, UnicodeDecodeError):
                report("invalid_request")
                return await fail_http(400, "Invalid JSON request body.")
            model = payload.get("model") if isinstance(payload, dict) else None
            if isinstance(model, str) and re.fullmatch(
                r"[a-zA-Z0-9_.:/-]{1,128}", model
            ):
                observation["model"] = model
            del payload
            body_file.seek(0)
            replayed = False
            disconnected = asyncio.Event()
            response_started = response_ended = sse = False
            revoked = False
            send_lock = asyncio.Lock()
            frames = StreamFrames(request_id, protocol=protocol)

            async def replay():
                nonlocal replayed
                if revoked:
                    return {"type": "http.disconnect"}
                if not replayed:
                    data = body_file.read(65536)
                    replayed = body_file.tell() == observation["received_bytes"]
                    return {
                        "type": "http.request",
                        "body": data,
                        "more_body": not replayed,
                    }
                await disconnected.wait()
                return {"type": "http.disconnect"}

            async def relay(message):
                nonlocal response_started, response_ended, sse
                async with send_lock:
                    if revoked or response_ended:
                        raise asyncio.CancelledError()
                    if message["type"] == "http.response.start":
                        response_started = True
                        response_headers = dict(message.get("headers", []))
                        if b"x-request-id" not in response_headers:
                            message = {
                                **message,
                                "headers": [
                                    *message.get("headers", []),
                                    (b"x-request-id", request_id.encode()),
                                ],
                            }
                        sse = b"text/event-stream" in response_headers.get(
                            b"content-type", b""
                        )
                        observation["status"] = message["status"]
                        for header in (
                            b"x-litellm-call-id",
                            b"x-amzn-requestid",
                            b"x-amzn-bedrock-invocation-id",
                            b"x-request-id",
                        ):
                            value = response_headers.get(header)
                            if value and re.fullmatch(
                                rb"[a-zA-Z0-9_.:-]{1,128}", value
                            ):
                                observation[header.decode()] = value.decode()
                    elif message["type"] == "http.response.body" and sse:
                        data = frames.feed(message.get("body", b""))
                        observation["_stream_committed"] = frames.committed
                        if not message.get("more_body", False):
                            data += frames.finish()
                        message = {**message, "body": data}
                    await send(message)
                    if message["type"] == "http.response.body":
                        response_ended = not message.get("more_body", False)

            async def watch_disconnect():
                while (await receive())["type"] != "http.disconnect":
                    pass
                disconnected.set()

            token = request_observation.set(observation)
            task = asyncio.create_task(
                self.app(scope, replay, relay), name="inference-request"
            )
            watcher = asyncio.create_task(
                watch_disconnect(), name="inference-disconnect"
            )

            async def cancel_work():
                nonlocal revoked
                revoked = True
                if outcome == "downstream_cancel":
                    disconnected.set()
                task.cancel()
                reserve = min(1, self.cleanup_reserve / 5)
                remaining = (
                    min(self.cleanup_reserve, expires_at - time.monotonic()) - reserve
                )
                done, _ = await asyncio.wait({task}, timeout=max(0, remaining))
                if not done:
                    track_survivor(task, request_id)
                    return False
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                except Exception as exc:
                    observation["cleanup_exception_type"] = type(exc).__name__
                return True

            async def finish_error(status, message):
                nonlocal revoked, response_ended
                revoked = True
                if disconnected.is_set() or response_ended:
                    return
                try:
                    # Serialize against any send already in progress. If that
                    # send cannot finish, do not race it to emit another frame.
                    async with asyncio.timeout_at(
                        min(
                            expires_at,
                            time.monotonic() + min(1, self.cleanup_reserve / 5),
                        )
                    ):
                        async with send_lock:
                            if not response_started:
                                await fail_http(status, message)
                            elif sse:
                                await send(
                                    {
                                        "type": "http.response.body",
                                        "body": frames.error(status, message),
                                        "more_body": False,
                                    }
                                )
                            else:
                                await send(
                                    {
                                        "type": "http.response.body",
                                        "body": b"",
                                        "more_body": False,
                                    }
                                )
                            response_ended = True
                except (TimeoutError, OSError):
                    observation["failure_stage"] = "downstream_write"
                    disconnected.set()

            outcome = "complete"
            try:
                done, _ = await asyncio.wait(
                    {task, watcher},
                    timeout=max(
                        0, expires_at - self.cleanup_reserve - time.monotonic()
                    ),
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if task in done:
                    await task
                    if not response_ended and not disconnected.is_set():
                        # A returning ASGI app still owes the client a terminal.
                        await finish_error(
                            502, "Upstream request ended before its response completed."
                        )
                        outcome = "provider_stream_error"
                    else:
                        outcome = (
                            "provider_stream_error"
                            if frames.failed
                            else "provider_incomplete"
                            if frames.incomplete
                            else "http_error"
                            if observation.get("status", 500) >= 400
                            else "complete"
                        )
                elif watcher in done:
                    await watcher
                    outcome = (
                        "complete"
                        if (
                            frames.complete
                            and not frames.failed
                            and not frames.incomplete
                        )
                        or (response_ended and not sse)
                        else "provider_stream_error"
                        if frames.failed
                        else "provider_incomplete"
                        if frames.incomplete
                        else "downstream_cancel"
                    )
                else:
                    outcome = "deadline"
                if not task.done():
                    clean = await cancel_work()
                    if not clean:
                        observation["trigger_outcome"] = outcome
                        outcome = "cleanup_timeout"
                if outcome in {"deadline", "cleanup_timeout"}:
                    await finish_error(
                        504,
                        "Request deadline exceeded, including any retries and fallbacks; output is incomplete.",
                    )
            except asyncio.CancelledError:
                outcome = "shutdown_cancel"
                raise
            except Exception as exc:
                observation["exception_type"] = type(exc).__name__
                outcome = "request_error"
                await finish_error(
                    502,
                    "Model request failed after the configured recovery policy; output is incomplete.",
                )
            finally:
                revoked = True
                disconnected.set()
                watcher.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await watcher
                if not task.done() and outcome != "cleanup_timeout":
                    if not await cancel_work():
                        observation["trigger_outcome"] = outcome
                        outcome = "cleanup_timeout"
                if frames.first_token is not None:
                    observation["ttft_seconds"] = round(
                        frames.first_token - started_at - observation["upload_seconds"],
                        3,
                    )
                    if "provider_start" in observation:
                        observation["provider_ttft_seconds"] = round(
                            frames.first_token - observation["provider_start"], 3
                        )
                observation["terminal_event"] = frames.complete if sse else None
                observation["terminal_type"] = frames.terminal_type
                request_observation.reset(token)
                report(outcome)


def apply():
    from litellm.proxy import proxy_server
    from litellm.proxy import common_request_processing as processing

    app = proxy_server.app
    if getattr(app, "_okta_claude_transport", False):
        return
    if app.middleware_stack is not None:
        raise RuntimeError(
            "Inference transport must install before the ASGI stack starts"
        )
    original = processing.open_sse_before_first_byte

    @functools.wraps(original)
    async def keepalive(produce_response, *args, **kwargs):
        observation = request_observation.get()
        if observation is None:
            return await original(produce_response, *args, **kwargs)
        producer = asyncio.ensure_future(produce_response)
        try:
            return await original(producer, *args, **kwargs)
        except BaseException:
            producer.cancel()
            deadline = min(
                time.monotonic() + 4,
                observation.get("_expires_at", time.monotonic() + 4),
            )
            done, _ = await asyncio.wait(
                {producer}, timeout=max(0, deadline - time.monotonic())
            )
            if done:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await producer
            else:
                track_survivor(producer, observation.get("request_id"))
            raise

    processing.open_sse_before_first_byte = keepalive
    app.add_middleware(ClaudeTransportMiddleware)
    app._okta_claude_transport = True
    log(
        "Installed all-model HTTP inference upload idle=60s, elapsed budget=1800s, protocol-native terminal checks"
    )
