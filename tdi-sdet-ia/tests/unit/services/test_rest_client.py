"""Unit tests for tdi_ai_testing.services.rest_client.

Most tests here mock requests.Session.request directly — no network access.
The retry-policy tests near the bottom are a deliberate exception: they run
against a real local (loopback-only) HTTP server instead. Mocking at
Session.request (or even at HTTPAdapter.send) sits ABOVE urllib3's Retry
state machine, so a test written that way could never actually detect the
Retry(...) config in RestClient.__init__ being deleted, misconfigured, or
pointed at the wrong methods/statuses — only a real request/response
round-trip through the mounted HTTPAdapter exercises that code.
"""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import MagicMock, patch

import pytest
import requests

from tdi_ai_testing.services.rest_client import (
    RestClient,
    ServiceResponseError,
    ServiceUnreachableError,
)
from tdi_ai_testing.services.target import ServiceTarget


def _target(**overrides):
    defaults = dict(name="widget", base_url="https://widget.example.com", headers={})
    defaults.update(overrides)
    return ServiceTarget(**defaults)


def _make_response(status_code=200, json_body=None, text=""):
    resp = requests.Response()
    resp.status_code = status_code
    if json_body is not None:
        import json as _json
        resp._content = _json.dumps(json_body).encode("utf-8")
    else:
        resp._content = text.encode("utf-8")
    return resp


def test_get_json_returns_parsed_body():
    client = RestClient(_target())
    with patch.object(requests.Session, "request", return_value=_make_response(200, {"ok": True})) as mock_request:
        data = client.get_json("/health")

    assert data == {"ok": True}
    args, kwargs = mock_request.call_args
    assert args[0] == "GET"
    assert args[1] == "https://widget.example.com/health"


def test_url_joining_strips_slashes():
    client = RestClient(_target(base_url="https://widget.example.com/"))
    with patch.object(requests.Session, "request", return_value=_make_response(200, {})) as mock_request:
        client.get("/health")

    args, _ = mock_request.call_args
    assert args[1] == "https://widget.example.com/health"


def test_connection_error_raises_service_unreachable():
    client = RestClient(_target())
    with patch.object(requests.Session, "request", side_effect=requests.exceptions.ConnectionError("boom")):
        with pytest.raises(ServiceUnreachableError):
            client.get("/health")


def test_timeout_raises_service_unreachable():
    client = RestClient(_target())
    with patch.object(requests.Session, "request", side_effect=requests.exceptions.Timeout("boom")):
        with pytest.raises(ServiceUnreachableError):
            client.get("/health")


def test_non_2xx_raises_service_response_error_with_status_and_body():
    client = RestClient(_target())
    with patch.object(requests.Session, "request", return_value=_make_response(500, text="internal error")):
        with pytest.raises(ServiceResponseError) as exc_info:
            client.get_json("/health")

    assert exc_info.value.status_code == 500
    assert exc_info.value.body == "internal error"


def test_bad_json_body_raises_service_response_error():
    client = RestClient(_target())
    with patch.object(requests.Session, "request", return_value=_make_response(200, text="not json")):
        with pytest.raises(ServiceResponseError):
            client.get_json("/health")


def test_missing_base_url_raises_service_unreachable():
    client = RestClient(_target(base_url=None))
    with pytest.raises(ServiceUnreachableError):
        client.get("/health")


def test_headers_from_target_applied_to_session():
    client = RestClient(_target(headers={"X-Api-Key": "secret"}))
    assert client._session.headers["X-Api-Key"] == "secret"


def test_post_json_sends_body():
    client = RestClient(_target())
    with patch.object(requests.Session, "request", return_value=_make_response(200, {"id": "abc"})) as mock_request:
        data = client.post_json("/items", json={"name": "widget"})

    assert data == {"id": "abc"}
    _, kwargs = mock_request.call_args
    assert kwargs["json"] == {"name": "widget"}


# ───────────────────────── retry policy — real server, no mocks ─────────────────────────── #


class _ScriptedHandler(BaseHTTPRequestHandler):
    """Serves a scripted sequence of status codes, one per request received."""

    # BaseHTTPRequestHandler defaults to HTTP/1.0, which closes the connection
    # after every response. urllib3's Retry reuses the pooled connection for
    # the retry attempt (not a fresh TCP connect), so against an HTTP/1.0
    # server that reused connection is already closed and the retry itself
    # fails with a ConnectionError before ever reaching this handler again —
    # HTTP/1.1 keep-alive is what makes urllib3's actual retry path work here.
    protocol_version = "HTTP/1.1"

    # Bound per-connection socket reads (StreamRequestHandler.setup() calls
    # self.connection.settimeout(self.timeout) when this is not None). Without
    # it, if the client leaves a keep-alive connection open without sending
    # another request (e.g. because a retry-config regression made it send
    # fewer requests than this handler expects), the handler thread blocks
    # forever in a socket read waiting for the next request, and
    # HTTPServer.shutdown() in turn hangs waiting for serve_forever()'s loop
    # to notice — turning a clear test failure into a CI timeout. Confirmed
    # via faulthandler.dump_traceback_later that this read is exactly where
    # it blocks; also confirmed that HTTPServer.timeout (a different
    # attribute, governing serve_forever()'s own accept-loop polling) does
    # NOT fix this — it has to be set here, on the handler.
    #
    # Must exceed RestClient's own worst-case retry backoff, or this races
    # with (and can preempt) a legitimate in-progress retry: with
    # backoff_factor=0.5 and 3 retries, urllib3's schedule is 0s, 0s, 1.0s
    # (measured directly via Retry.get_backoff_time()) — a 1.0s value here
    # was intermittently closing the connection out from under a client still
    # in that 1.0s backoff sleep, surfacing as a flaky "got 3 requests,
    # expected 4" failure. 5s gives real margin above the measured 1.0s
    # worst case while still bounding the hang this exists to prevent.
    timeout = 5.0

    # NOTE: deliberately not named "responses" — BaseHTTPRequestHandler
    # already has a class attribute of that name (a dict mapping status code
    # -> reason phrase, used internally by send_response()). A same-named
    # subclass attribute shadows it, so send_response() ends up indexing into
    # THIS list instead of the real reason-phrase dict and raises IndexError
    # deep inside the stdlib — confirmed by reproducing it standalone.
    scripted_statuses: list = []
    request_count = 0

    def do_GET(self):
        idx = min(_ScriptedHandler.request_count, len(_ScriptedHandler.scripted_statuses) - 1)
        status = _ScriptedHandler.scripted_statuses[idx]
        _ScriptedHandler.request_count += 1
        body = b'{"ok": true}'
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        # HTTP/1.1 keep-alive requires Content-Length (or chunked encoding) so
        # the client knows where the body ends without relying on the
        # connection closing — omitting it corrupts the next request on the
        # same reused connection.
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass  # silence BaseHTTPRequestHandler's default stderr logging


@pytest.fixture
def scripted_server():
    """Start a local HTTP server whose responses are set via .set_responses([...]).

    Real TCP round-trips through the actual HTTPAdapter + Retry stack — this
    is the only way to genuinely exercise urllib3's retry state machine.
    """
    _ScriptedHandler.scripted_statuses = [200]
    _ScriptedHandler.request_count = 0
    server = HTTPServer(("127.0.0.1", 0), _ScriptedHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    class _Controller:
        base_url = f"http://127.0.0.1:{server.server_port}"

        @staticmethod
        def set_responses(statuses):
            _ScriptedHandler.scripted_statuses = statuses
            _ScriptedHandler.request_count = 0

        @staticmethod
        def request_count():
            return _ScriptedHandler.request_count

    try:
        yield _Controller
    finally:
        server.shutdown()
        thread.join(timeout=5)


@pytest.mark.localhost
def test_retries_on_5xx_then_succeeds(scripted_server):
    """A 500 followed by a 200 should be retried into a successful response —
    this only proves anything if it fails when Retry(...) is misconfigured or
    removed, which the next test below confirms by inverting the scenario.
    """
    scripted_server.set_responses([500, 200])
    client = RestClient(_target(base_url=scripted_server.base_url))

    response = client.get("/health")

    assert response.status_code == 200
    assert scripted_server.request_count() == 2, (
        "Expected exactly one retry (request 1: 500, request 2: 200)"
    )


@pytest.mark.localhost
def test_retries_are_bounded_not_infinite(scripted_server):
    """total=3 in RestClient's Retry config means at most 3 retries after the
    first attempt (4 requests total) before giving up — never an infinite
    loop, and never silently succeeding by retrying forever until the server
    happens to recover.
    """
    scripted_server.set_responses([500, 500, 500, 500, 500, 500, 200])
    client = RestClient(_target(base_url=scripted_server.base_url))

    response = client.get("/health")

    assert response.status_code == 500, (
        "Retry budget should be exhausted before the eventual 200 is reached"
    )
    assert scripted_server.request_count() == 4, (
        f"Expected exactly 4 requests (1 initial + 3 retries), got {scripted_server.request_count()}"
    )
