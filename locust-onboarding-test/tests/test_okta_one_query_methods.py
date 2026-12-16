"""Offline tests: no network, no framework needed."""
import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parent.parent
CONFIG = {
    "endpoints": {"thread": "/threads", "stream": "/threads/{thread_id}/stream"},
    "rate_limit_phrases": ["rate limit"],
}


@pytest.fixture
def qm(monkeypatch):
    # Make sure the removed framework module can't be imported.
    monkeypatch.setitem(sys.modules, "tdi_ai_testing.locust.stage_stats", None)
    spec = importlib.util.spec_from_file_location(
        "okta_one_qm", ROOT / "_locust_okta_one" / "query_methods.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ctx(resp):
    cm = MagicMock()
    cm.__enter__.return_value = resp
    cm.__exit__.return_value = False
    return cm


def _client(create_status, stream_status=200, lines=()):
    create = MagicMock(status_code=create_status, text="x")
    create.elapsed.total_seconds.return_value = 0.01
    create.json.return_value = {"thread_id": "t1"}
    create.request_meta = {}
    stream = MagicMock(status_code=stream_status, text="x")
    stream.elapsed.total_seconds.return_value = 0.01
    stream.iter_lines.return_value = list(lines)
    stream.request_meta = {}
    client = MagicMock()
    client.post.side_effect = [_ctx(create), _ctx(stream)][: (1 if create_status != 201 else 2)]
    return client, create, stream


def test_alias_is_same_entry_point(qm):
    assert qm.send_query is qm.combined_send_query


def test_success(qm):
    answer = 'data: {"final_answer": "a long enough answer"}'
    client, create, stream = _client(201, lines=[answer, "event: done"])
    qm.send_query(client, CONFIG, {"query": "hi"}, 0, "", {})
    create.success.assert_called_once()
    stream.success.assert_called_once()
    stream.failure.assert_not_called()


def test_create_failure(qm):
    client, create, _ = _client(500)
    qm.send_query(client, CONFIG, {"query": "hi"}, 0, "", {})
    create.failure.assert_called_once()
    assert client.post.call_count == 1


def test_stream_http_failure(qm):
    client, _, stream = _client(201, stream_status=503)
    qm.send_query(client, CONFIG, {"query": "hi"}, 0, "", {})
    stream.failure.assert_called_once()


def test_stream_rate_limit_failure(qm):
    line = 'data: {"final_answer": "You hit the rate limit, slow down"}'
    client, _, stream = _client(201, lines=[line])
    qm.send_query(client, CONFIG, {"query": "hi"}, 0, "", {})
    stream.failure.assert_called_once()
