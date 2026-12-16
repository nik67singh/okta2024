"""Bounded, wire-preserving terminal detection for the three inference protocols."""

import json
import re
import time

BOUNDARY = re.compile(rb"\r\n\r\n|\n\n|\r\r")
ERROR_TYPES = {
    400: "invalid_request_error",
    401: "authentication_error",
    403: "permission_error",
    404: "not_found_error",
    413: "request_too_large",
    429: "rate_limit_error",
    529: "overloaded_error",
}


def error_body(status, message, request_id, anthropic=True):
    error = {"type": ERROR_TYPES.get(status, "api_error"), "message": message}
    return (
        {"type": "error", "error": error, "request_id": request_id}
        if anthropic
        else {"error": error}
    )


def error_frame(
    status,
    message,
    request_id,
    anthropic=True,
    error_type=None,
    *,
    protocol=None,
    sequence_number=0,
):
    protocol = protocol or ("anthropic" if anthropic else "chat")
    if protocol == "responses":
        payload = {
            "type": "error",
            "code": ERROR_TYPES.get(status, "server_error"),
            "message": message,
            "param": None,
            "sequence_number": sequence_number,
        }
    else:
        payload = error_body(status, message, request_id, protocol == "anthropic")
        if error_type in {*ERROR_TYPES.values(), "api_error", "billing_error"}:
            payload["error"]["type"] = error_type
    prefix = b"event: error\n" if protocol != "chat" else b""
    return prefix + b"data: " + json.dumps(payload).encode() + b"\n\n"


class StreamFrames:
    def __init__(
        self, request_id, max_frame_bytes=10 * 1024 * 1024, *, protocol="anthropic"
    ):
        self.request_id = request_id
        self.max_frame_bytes = max_frame_bytes
        self.protocol = protocol
        self.pending = b""
        self.failed = False
        self.complete = False
        self.incomplete = False
        self.terminal_type = None
        self.first_token = None
        self.committed = False
        self.sequence_number = -1

    def error(self, status, message, error_type=None):
        return error_frame(
            status,
            message,
            self.request_id,
            error_type=error_type,
            protocol=self.protocol,
            sequence_number=self.sequence_number + 1,
        )

    def feed(self, chunk):
        if self.failed:
            return b""
        self.pending += chunk
        output = bytearray()
        while match := BOUNDARY.search(self.pending):
            if match.end() > self.max_frame_bytes:
                return bytes(output) + self._fail(
                    "Upstream SSE frame exceeded the service limit; output is incomplete."
                )
            frame, self.pending = (
                self.pending[: match.end()],
                self.pending[match.end() :],
            )
            data = b"\n".join(
                line[5:].lstrip()
                for line in frame.splitlines()
                if line.startswith(b"data:")
            )
            if data == b"[DONE]":
                if self.protocol == "chat":
                    self.complete = True
                    self.terminal_type = "done"
                    output += frame
                continue
            try:
                payload = json.loads(data) if data else {}
            except (ValueError, UnicodeDecodeError):
                return bytes(output) + self._fail(
                    "Invalid upstream SSE data; output is incomplete."
                )
            if not isinstance(payload, dict):
                return bytes(output) + self._fail(
                    "Invalid upstream SSE data; output is incomplete."
                )
            event = payload.get("type")
            number = payload.get("sequence_number")
            if isinstance(number, int) and not isinstance(number, bool):
                self.sequence_number = max(self.sequence_number, number)
            # Preserve protocol-native errors. Normalize only LiteLLM's generic
            # late-error envelope, whose text can contain internal request data.
            if event == "error":
                self.failed = True
                self.terminal_type = "error"
                self.pending = b""
                return bytes(output) + frame
            if payload.get("error") is not None:
                details = payload["error"] if isinstance(payload["error"], dict) else {}
                try:
                    status = int(details.get("status_code", details.get("code", 502)))
                except (ValueError, TypeError):
                    status = 502
                self.failed = True
                self.terminal_type = "error"
                self.pending = b""
                kind = details.get("type")
                return bytes(output) + self.error(
                    status,
                    "Model request failed after the configured recovery policy; output is incomplete.",
                    kind if isinstance(kind, str) else None,
                )
            if self.protocol == "anthropic":
                terminal = event == "message_stop"
                content = event == "content_block_delta"
                meaningful = event not in {None, "ping"}
            elif self.protocol == "responses":
                terminal = event in {
                    "response.completed",
                    "response.failed",
                    "response.incomplete",
                }
                content = isinstance(event, str) and event.endswith(".delta")
                meaningful = event is not None
                if event == "response.failed":
                    self.failed = True
                if event == "response.incomplete":
                    self.incomplete = True
            else:
                terminal = False
                choices = payload.get("choices") or []
                content = any(
                    isinstance(choice, dict) and bool(choice.get("delta"))
                    for choice in choices
                )
                meaningful = bool(choices)
            self.committed = self.committed or meaningful
            if content and self.first_token is None:
                self.first_token = time.monotonic()
            if terminal:
                self.complete = True
                self.terminal_type = event
            output += frame
        if len(self.pending) > self.max_frame_bytes:
            return bytes(output) + self._fail(
                "Upstream SSE frame exceeded the service limit; output is incomplete."
            )
        return bytes(output)

    def _fail(self, message):
        self.failed = True
        self.pending = b""
        return self.error(502, message)

    def finish(self):
        if not self.complete and not self.failed:
            return self._fail(
                "Requested model stream ended without its terminal event; output is incomplete."
            )
        self.pending = b""
        return b""


# Existing patch imports and tests use this name.
AnthropicFrames = StreamFrames
