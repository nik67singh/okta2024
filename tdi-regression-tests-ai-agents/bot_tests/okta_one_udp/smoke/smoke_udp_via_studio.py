"""Smoke test for Okta One UDP — Studio FastAPI RAG search.

Single sample P0 check: an authenticated RAG search must return a non-empty,
well-formed result set for a known-good query.

  POST https://studio.one.dev.atko.ai/api/fastapi/rag/search
  headers: x-skill-name: <skill>, cookie: __Secure-authjs.session-token=<session>
  payload: {"query": "What is procurement?", "k": 5, "collection_ids": null}
"""

import json

import pytest


@pytest.mark.smoke
@pytest.mark.p0
class TestStudioRagSmoke:

    def test_rag_search(self, client, report_ctx):
        query = "What is procurement?"
        payload = {"query": query, "k": 5, "collection_ids": None}

        # ── Request ──────────────────────────────────────────────────────────
        url = f"{client.base_url}/api/fastapi/rag/search"
        cookie_len = len(client.session.cookies.get(client.cookie_name) or "")
        request_text = (
            f"POST {url}\n"
            f"headers:\n"
            f"  x-skill-name: {client.skill_name}\n"
            f"  content-type: application/json\n"
            f"  cookie: {client.cookie_name}=<redacted len={cookie_len}>\n"
            f"body: {json.dumps(payload)}"
        )
        print("\n" + "=" * 70)
        print("REQUEST")
        print(request_text)

        result = client.rag_search(query, k=5, collection_ids=None)

        # ── Response ─────────────────────────────────────────────────────────
        response_text = json.dumps(result, indent=2, default=str)
        print("RESPONSE")
        print(response_text)
        print("=" * 70 + "\n")

        # Normalize whatever the API hands back into a list of hits. The exact
        # envelope key isn't contractually pinned here, so accept the common
        # shapes (top-level list, or a "results"/"documents"/"chunks" list).
        if isinstance(result, list):
            hits = result
        elif isinstance(result, dict):
            hits = (
                result.get("results")
                or result.get("documents")
                or result.get("chunks")
                or result.get("data")
                or []
            )
        else:
            hits = []

        # Surface the full Request + Response on the HTML report card (the "Agent
        # Response" field), followed by a custom summary message (the "Reason" field).
        report_ctx(
            {
                "final_answer": f"── REQUEST ──\n{request_text}\n\n── RESPONSE ──\n{response_text}",
                "reason": f"{len(hits)} result(s) for k=5",
            },
            question=query,
        )

        assert isinstance(hits, (list, tuple)), (
            f"Expected a list of RAG hits, got {type(result).__name__}: {str(result)[:200]!r}"
        )
        assert len(hits) > 0, f"RAG search returned no results for: {query!r}"
