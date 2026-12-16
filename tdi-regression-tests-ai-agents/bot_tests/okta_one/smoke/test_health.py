"""Health / connectivity pre-flight checks for Okta One.

These tests verify that the API layer is reachable and responding before
the heavier functional suites run. They are lightweight and complete quickly.
The stream test reads only the first SSE line then closes, so it completes quickly
regardless of model latency.
"""

import pytest
import requests


@pytest.mark.smoke
class TestOktaOneHealth:

    def test_base_url_reachable(self, client):
        """The configured base URL responds without a server-side error."""
        resp = requests.get(client.base_url, timeout=10)
        assert resp.status_code < 500, \
            f"Base URL unreachable or returned server error: HTTP {resp.status_code} — {client.base_url}"

    def test_authenticated_api_access(self, client):
        """Authenticated GET /api/langgraph/threads returns 200."""
        resp = client.session.get(
            f"{client.base_url}/api/langgraph/threads",
            timeout=10,
        )
        assert resp.status_code == 200, \
            f"Authenticated API access failed: HTTP {resp.status_code} — session cookie may be invalid"

    def test_stream_endpoint_opens(self, client, report_ctx):
        """The streaming endpoint accepts a request and emits at least one SSE line.

        Reads only the first non-empty line then closes — does not wait for
        a full LLM response, so this completes in seconds regardless of model latency.
        """
        thread_id = client.create_thread()
        resp = client.session.post(
            f"{client.base_url}/api/langgraph/threads/{thread_id}/runs/stream",
            json={"message": "hi"},
            stream=True,
            timeout=30,
        )
        resp.encoding = "utf-8"
        first_line = None
        try:
            assert resp.status_code == 200, \
                f"Stream endpoint returned HTTP {resp.status_code}"
            first_line = next(
                (line for line in resp.iter_lines(decode_unicode=True) if line),
                None,
            )
        finally:
            resp.close()

        report_ctx(
            {"final_answer": first_line or "", "_thread_id": thread_id},
            question="(health — stream endpoint opens)",
        )
        assert first_line is not None, \
            "Stream endpoint opened (HTTP 200) but returned no data within timeout"
