"""Multi-angle query fan-out + merge tests (BTGAI-2806).

A single query phrasing can systematically miss the document that answers
it — not just from personalization (country/city/department fold-in
dragging a query toward the wrong document), but because knowledge-base
articles are frequently written procedurally ("Log in to Workday, search
'Request Reference Letter'...") and never mention the specific term the user
used ("No Objection Certification letter"). The fix: the reasoner/
FastPathQueryComposer supply up to MAX_KENDRA_QUERIES distinct phrasing
angles (skill_query_tool.compose_kendra_queries), retrieval_executor always
also adds the raw unpersonalized question as a backstop, dedupes, caps at
MAX_KENDRA_QUERIES, fires every query concurrently, and merges the results.

These tests cover:
  - _parse_result_items / _render_context / _merge_formatted_results
    (the merge-and-dedupe logic, backend-agnostic)
  - skill_query_tool.compose_kendra_queries (dedup, cap, list semantics)
  - RetrievalExecutorNode.__call__ fans out every query angle to Kendra and
    to UDP RAG, always backstops with the raw question, dedupes, and caps
    at MAX_KENDRA_QUERIES
"""

import os
from unittest.mock import AsyncMock, MagicMock

import pytest

os.environ.setdefault("SERVICE_NAME", "test-agent")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("AWS_REGION", "us-west-2")


def _kendra_payload(*items):
    """Build a raw Kendra MCP result payload from (title, uri, excerpt) tuples."""
    return {
        "result": [
            {"title": title, "uri": uri, "text": excerpt, "confidence": "HIGH"}
            for title, uri, excerpt in items
        ]
    }


# ── _parse_result_items / _render_context / _merge_formatted_results ──────


class TestMergeFormattedResults:
    def test_merges_and_interleaves_disjoint_results(self):
        from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results

        entity_phrased = _kendra_payload(
            ("Global Travel Support Letters", "https://sn/kb1", "NOC letter requirements..."),
        )
        procedural_phrased = _kendra_payload(
            ("Verifying Your Employment and Income", "https://sn/kb2", "Log in to Workday. Type 'Request Reference Letter'..."),
        )

        context_text, source_docs = _merge_formatted_results([entity_phrased, procedural_phrased])

        assert len(source_docs) == 2
        titles = {d["title"] for d in source_docs}
        assert titles == {"Global Travel Support Letters", "Verifying Your Employment and Income"}
        assert "Request Reference Letter" in context_text

    def test_dedupes_document_returned_by_multiple_queries(self):
        from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results

        shared = ("Global Travel Support Letters", "https://sn/kb1", "NOC letter requirements...")
        q1 = _kendra_payload(shared, ("Other Doc", "https://sn/kb3", "unrelated"))
        q2 = _kendra_payload(shared)
        q3 = _kendra_payload(shared)

        context_text, source_docs = _merge_formatted_results([q1, q2, q3])

        uris = [d["uri"] for d in source_docs]
        assert uris.count("https://sn/kb1") == 1
        assert len(source_docs) == 2

    def test_interleaves_round_robin_not_concatenated(self):
        """A document unique to a later query should not be buried behind
        every result from the first query — it should surface early."""
        from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results

        q1 = _kendra_payload(
            ("P1", "https://sn/p1", "p1 text"),
            ("P2", "https://sn/p2", "p2 text"),
            ("P3", "https://sn/p3", "p3 text"),
        )
        q2 = _kendra_payload(
            ("R1", "https://sn/r1", "r1 text"),
        )

        _, source_docs = _merge_formatted_results([q1, q2])

        titles = [d["title"] for d in source_docs]
        # Round-robin: q1#1, q2#1, q1#2, q1#3 — R1 lands second, not last.
        assert titles == ["P1", "R1", "P2", "P3"]

    def test_interleaves_three_way(self):
        from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results

        q1 = _kendra_payload(("A1", "https://sn/a1", "a1"))
        q2 = _kendra_payload(("B1", "https://sn/b1", "b1"))
        q3 = _kendra_payload(("C1", "https://sn/c1", "c1"))

        _, source_docs = _merge_formatted_results([q1, q2, q3])

        titles = [d["title"] for d in source_docs]
        assert titles == ["A1", "B1", "C1"]

    def test_single_query_payload_unaffected(self):
        from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results, _format_results

        payload = _kendra_payload(("Doc", "https://sn/doc", "some excerpt"))

        merged_text, merged_docs = _merge_formatted_results([payload])
        single_text, single_docs = _format_results(payload)

        assert merged_text == single_text
        assert merged_docs == single_docs

    def test_empty_results_list_returns_empty(self):
        from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results

        assert _merge_formatted_results([]) == ("", [])

    def test_all_empty_payloads_returns_empty(self):
        from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results

        assert _merge_formatted_results([{"result": []}, {"result": []}]) == ("", [])

    def test_dedup_falls_back_to_title_and_excerpt_when_uri_missing(self):
        from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results

        no_uri = {"result": [{"title": "Doc", "text": "same excerpt text"}]}
        assert _merge_formatted_results([no_uri, no_uri])[1] == _merge_formatted_results([no_uri])[1]

    def test_keeps_distinct_chunks_from_the_same_page(self):
        """Keying on (uri, title) kept only the first chunk of each page."""
        from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results

        page = ("Corporate Travel Card Program: American Express", "https://sn/amex")
        payload = _kendra_payload(
            (*page, "Mark as Personal: check the Personal Expense box..."),
            (*page, "If you receive a refund or credit on your corporate card, it will appear as a negative transaction..."),
            (*page, "Fraud Support: call the number on the back of your card."),
        )

        context_text, source_docs = _merge_formatted_results([payload])

        # One entry for the page, holding all three chunks' text.
        assert len(source_docs) == 1
        assert "refund or credit" in context_text
        assert "Mark as Personal" in context_text
        assert "Fraud Support" in context_text

    def test_collapses_same_chunk_returned_by_both_query_variants(self):
        """Identical chunks collapse despite whitespace or chunk Id differences."""
        from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results

        q1 = {"result": [{"id": "a-1", "title": "Doc", "uri": "https://sn/doc", "text": "refund  or\ncredit rule"}]}
        q2 = {"result": [{"id": "b-9", "title": "Doc", "uri": "https://sn/doc", "text": "refund or credit rule"}]}

        _, source_docs = _merge_formatted_results([q1, q2])

        assert len(source_docs) == 1

    def test_same_page_chunks_from_two_queries_keep_each_distinct_chunk_once(self):
        from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results

        page = ("Amex", "https://sn/amex")
        q1 = _kendra_payload((*page, "chunk A"), (*page, "chunk B"))
        q2 = _kendra_payload((*page, "chunk A"), (*page, "chunk C"))

        context_text, source_docs = _merge_formatted_results([q1, q2])

        assert len(source_docs) == 1
        for chunk in ("chunk A", "chunk B", "chunk C"):
            assert context_text.count(chunk) == 1


class TestCollapseByUri:
    """A page reaches the merge once per query variant and chunk."""

    def test_pages_from_two_queries_become_one_entry_each(self):
        from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results

        page = ("Amex", "https://sn/amex")
        q1 = _kendra_payload((*page, "Mark as Personal.\n\nRefund rule."), ("Policy", "https://sn/policy", "Receipts."))
        q2 = _kendra_payload((*page, "Mark as Personal.\n\nFraud support."), ("Policy", "https://sn/policy", "Receipts."))

        context_text, source_docs = _merge_formatted_results([q1, q2])

        assert [d["uri"] for d in source_docs] == ["https://sn/amex", "https://sn/policy"]
        assert context_text.count("[1] Amex") == 1
        assert context_text.count("Mark as Personal.") == 1
        # Text unique to either query's copy of the page survives.
        assert "Refund rule." in context_text
        assert "Fraud support." in context_text

    def test_repeated_paragraphs_dropped_whitespace_insensitively(self):
        from agent_core.graph.nodes.retrieval_executor import _collapse_by_uri

        items = [
            {"title": "T", "uri": "u", "excerpt": "Same  paragraph\nhere.", "confidence": "HIGH"},
            {"title": "T", "uri": "u", "excerpt": "Same paragraph here.\n\nNew paragraph.", "confidence": "HIGH"},
        ]

        (only,) = _collapse_by_uri(items)

        assert only["excerpt"].count("paragraph") == 2  # "Same…paragraph here." + "New paragraph."
        assert "New paragraph." in only["excerpt"]

    def test_keeps_first_position_title_and_arrival_order(self):
        from agent_core.graph.nodes.retrieval_executor import _collapse_by_uri

        items = [
            {"title": "A", "uri": "ua", "excerpt": "a1", "confidence": "LOW"},
            {"title": "B", "uri": "ub", "excerpt": "b1", "confidence": "LOW"},
            {"title": "A (other title)", "uri": "ua", "excerpt": "a2", "confidence": "LOW"},
        ]

        out = _collapse_by_uri(items)

        assert [i["uri"] for i in out] == ["ua", "ub"]
        assert out[0]["title"] == "A"
        assert out[0]["excerpt"] == "a1\n\na2"

    def test_keeps_highest_confidence(self):
        from agent_core.graph.nodes.retrieval_executor import _collapse_by_uri

        items = [
            {"title": "T", "uri": "u", "excerpt": "x", "confidence": "MEDIUM"},
            {"title": "T", "uri": "u", "excerpt": "y", "confidence": "VERY_HIGH"},
            {"title": "T", "uri": "u", "excerpt": "z", "confidence": "LOW"},
        ]

        (only,) = _collapse_by_uri(items)

        assert only["confidence"] == "VERY_HIGH"

    def test_items_without_uri_are_never_merged(self):
        from agent_core.graph.nodes.retrieval_executor import _collapse_by_uri

        items = [
            {"title": "Same title", "uri": "", "excerpt": "first", "confidence": "HIGH"},
            {"title": "Same title", "uri": "", "excerpt": "second", "confidence": "HIGH"},
        ]

        out = _collapse_by_uri(items)

        assert [i["excerpt"] for i in out] == ["first", "second"]

    def test_does_not_mutate_input_items(self):
        from agent_core.graph.nodes.retrieval_executor import _collapse_by_uri

        items = [
            {"title": "T", "uri": "u", "excerpt": "p1", "confidence": "LOW"},
            {"title": "T", "uri": "u", "excerpt": "p2", "confidence": "HIGH"},
        ]

        _collapse_by_uri(items)

        assert items[0]["excerpt"] == "p1" and items[0]["confidence"] == "LOW"

    def test_collapse_frees_context_budget_so_later_pages_fit(self):
        """Repeated page text must not push another page past the character cap."""
        from agent_core.graph.nodes.retrieval_executor import _MAX_CONTEXT_CHARS, _merge_formatted_results

        big = "paragraph " * 400  # ~4k chars, repeated verbatim by both queries
        q1 = _kendra_payload(("Big", "https://sn/big", big), ("Other", "https://sn/other", "the answer"))
        q2 = _kendra_payload(("Big", "https://sn/big", big))

        context_text, source_docs = _merge_formatted_results([q1, q2])

        assert len(context_text) < _MAX_CONTEXT_CHARS
        assert "the answer" in context_text
        assert len(source_docs) == 2

    def test_duplicate_chunk_raises_reported_confidence(self):
        from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results

        def payload(confidence):
            return {"result": [{"title": "Doc", "uri": "https://sn/doc", "text": "same", "confidence": confidence}]}

        _, source_docs = _merge_formatted_results([payload("LOW"), payload("VERY_HIGH")])

        assert source_docs[0]["confidence"] == "VERY_HIGH"

    def test_one_long_page_does_not_push_another_querys_answer_out(self):
        """Collapsing puts a page's chunks together, so budget must be shared per
        page or the first page's text crowds out the second page entirely."""
        from agent_core.graph.nodes.retrieval_executor import _MAX_CONTEXT_CHARS, _merge_formatted_results

        long_page = [("A", "https://sn/a", f"chunk{i} " + "x" * 4090, "HIGH") for i in range(3)]
        q1 = _kendra_payload(*[(t, u, x) for t, u, x, _ in long_page])
        q2 = _kendra_payload(("B", "https://sn/b", "THE-ANSWER"))

        context_text, source_docs = _merge_formatted_results([q1, q2])

        assert "THE-ANSWER" in context_text
        assert len(context_text) <= _MAX_CONTEXT_CHARS
        assert [d["uri"] for d in source_docs] == ["https://sn/a", "https://sn/b"]

    def test_budget_counts_fallback_titles_and_missing_uri_like_the_renderer(self):
        from agent_core.graph.nodes.retrieval_executor import _MAX_CONTEXT_CHARS, _merge_formatted_results

        def payload(title, uri_prefix):
            pages = [
                (title, f"{uri_prefix}{i}" if uri_prefix else "", f"para{i}-" + "x" * 5000 + f"\n\nTAIL-{i}")
                for i in range(3)
            ]
            return {"result": [{"title": t, "uri": u, "text": x, "confidence": "HIGH"} for t, u, x in pages]}

        for title, uri_prefix in (("", "https://sn/p"), ("", ""), ("A long descriptive page title", "")):
            context_text, source_docs = _merge_formatted_results([payload(title, uri_prefix)])

            assert len(context_text) <= _MAX_CONTEXT_CHARS, (title, uri_prefix, len(context_text))
            assert not context_text.endswith("[truncated]")
            assert len(source_docs) == 3
            for i in range(3):
                assert f"para{i}-" in context_text

    def test_oversized_headers_drop_pages_instead_of_overflowing(self):
        from agent_core.graph.nodes.retrieval_executor import _MAX_CONTEXT_CHARS, _merge_formatted_results

        pages = [("T" * 100, "https://sn/" + "u" * 349 + str(i).zfill(2), f"body{i} " + "x" * 300) for i in range(30)]
        payload = {"result": [{"title": t, "uri": u, "text": x, "confidence": "HIGH"} for t, u, x in pages]}

        context_text, source_docs = _merge_formatted_results([payload])

        assert len(context_text) <= _MAX_CONTEXT_CHARS
        assert 0 < len(source_docs) < 30
        for n, doc in enumerate(source_docs):
            assert doc["uri"] == pages[n][1]
            assert f"body{n} " in context_text
        assert f"[{len(source_docs) + 1}] " not in context_text

    def test_hard_trim_suffix_stays_within_cap(self):
        from agent_core.graph.nodes.retrieval_executor import _MAX_CONTEXT_CHARS, _render_context

        text, _ = _render_context([{"title": "T", "uri": "u", "excerpt": "x" * 20000, "confidence": "HIGH"}])

        assert len(text) == _MAX_CONTEXT_CHARS
        assert text.endswith("[truncated]")

    def test_always_keeps_at_least_one_page(self):
        from agent_core.graph.nodes.retrieval_executor import _fit_to_budget

        items = [{"title": "T" * 500, "uri": "u" * 500, "excerpt": "x" * 400, "confidence": "HIGH"}]

        assert len(_fit_to_budget(items, budget=300)) == 1

    def test_short_intro_then_large_paragraph_keeps_body_text(self):
        from agent_core.graph.nodes.retrieval_executor import _MAX_CONTEXT_CHARS, _merge_formatted_results

        pages = [(f"P{i}", f"https://sn/p{i}", f"Intro-{i}:\n\nbody{i} " + "word " * 820) for i in range(3)]
        payload = {"result": [{"title": t, "uri": u, "text": x, "confidence": "HIGH"} for t, u, x in pages]}

        context_text, _ = _merge_formatted_results([payload])

        assert len(context_text) <= _MAX_CONTEXT_CHARS
        for i in range(3):
            assert f"Intro-{i}:" in context_text
            assert f"body{i} " in context_text

    def test_cut_paragraph_ends_at_a_word_and_is_marked(self):
        from agent_core.graph.nodes.retrieval_executor import _fit_to_budget

        items = [{"title": "T", "uri": "u", "excerpt": "Intro:\n\n" + "alpha beta " * 400, "confidence": "HIGH"}]
        items.append({"title": "U", "uri": "v", "excerpt": "other " * 400, "confidence": "HIGH"})

        first, _ = _fit_to_budget(items, budget=1500)

        assert first["excerpt"].endswith(" …")
        assert not first["excerpt"].removesuffix(" …").endswith(("alph", "bet", "alp"))

    def test_sliver_of_room_after_kept_paragraphs_adds_no_fragment(self):
        from agent_core.graph.nodes.retrieval_executor import _fit_to_budget

        intro = "a" * 280
        items = [{"title": "T", "uri": "u", "excerpt": f"{intro}\n\n" + "b" * 5000, "confidence": "HIGH"}]
        items.append({"title": "U", "uri": "v", "excerpt": "c" * 5000, "confidence": "HIGH"})
        headers = sum(len(f"[{n}] {t}\nURL: {u}\n") + 2 for n, (t, u) in enumerate((("T", "u"), ("U", "v")), 1))

        first, second = _fit_to_budget(items, budget=headers + 600)

        # Each page gets only its 300-char floor, leaving 18 chars after the intro.
        assert first["excerpt"] == intro
        assert second["excerpt"]

    def test_top_ranked_page_gets_most_room(self):
        from agent_core.graph.nodes.retrieval_executor import _allocate_chars

        allowance = _allocate_chars([6000, 6000, 6000, 6000], available=6000)

        assert allowance == sorted(allowance, reverse=True)
        assert allowance[0] > allowance[3]
        assert min(allowance) >= 300
        assert sum(allowance) == 6000

    def test_allocation_floor_protects_every_page_and_cap_stops_one_page_hogging(self):
        from agent_core.graph.nodes.retrieval_executor import _allocate_chars

        allowance = _allocate_chars([20000, 20000, 500], available=10000)

        assert allowance[2] == 500
        # The second page reaches the cap (40% of available) before any leftover
        # is handed back to the top-ranked page.
        assert allowance[1] == 4000
        assert allowance[0] >= allowance[1]
        assert sum(allowance) == 10000

    def test_allocation_spends_leftover_without_the_cap(self):
        from agent_core.graph.nodes.retrieval_executor import _allocate_chars

        assert _allocate_chars([20000], available=9000) == [9000]

    def test_answer_deep_in_top_ranked_page_survives_a_crowded_result_set(self):
        """Eight pages far over the cap; the answer sits ~1.8k chars into the
        top-ranked page. Equal shares (1.5k each) cut it off."""
        from agent_core.graph.nodes.retrieval_executor import _MAX_CONTEXT_CHARS, _merge_formatted_results

        def filler(tag: str, n: int) -> str:
            return "\n\n".join(f"{tag} paragraph {i} " + "y" * 400 for i in range(n))

        top = filler("top", 4) + "\n\nIf you receive a refund or credit, add it to a report totalling $0.00 or greater."
        pages = [("Top page", "https://sn/top", top + "\n\n" + filler("more", 2))]
        pages += [(f"Other {i}", f"https://sn/o{i}", filler(f"o{i}", 6)) for i in range(7)]
        payload = {"result": [{"title": t, "uri": u, "text": x, "confidence": "HIGH"} for t, u, x in pages]}

        context_text, source_docs = _merge_formatted_results([payload])

        assert len(context_text) <= _MAX_CONTEXT_CHARS
        assert "refund or credit" in context_text
        assert len(source_docs) == 8

    def test_budget_trim_keeps_each_pages_first_paragraphs_in_order(self):
        from agent_core.graph.nodes.retrieval_executor import _fit_to_budget

        paragraphs = [f"para{i} " + "y" * 900 for i in range(6)]
        items = [
            {"title": "A", "uri": "ua", "excerpt": "\n\n".join(paragraphs), "confidence": "HIGH"},
            {"title": "B", "uri": "ub", "excerpt": "\n\n".join(paragraphs), "confidence": "HIGH"},
        ]

        a, b = _fit_to_budget(items, budget=4000)

        for page in (a, b):
            assert page["excerpt"].startswith("para0 ")
            assert "para5" not in page["excerpt"]
            assert page["excerpt"].count("para") >= 1

    def test_budget_returns_unused_share_to_longer_pages(self):
        from agent_core.graph.nodes.retrieval_executor import _fit_to_budget

        items = [
            {"title": "Short", "uri": "us", "excerpt": "tiny", "confidence": "HIGH"},
            {"title": "Long", "uri": "ul", "excerpt": "\n\n".join(["z" * 500] * 10), "confidence": "HIGH"},
        ]

        short, long_ = _fit_to_budget(items, budget=3000)

        assert short["excerpt"] == "tiny"
        assert len(long_["excerpt"]) > 1500

    def test_fits_untouched_when_under_budget(self):
        from agent_core.graph.nodes.retrieval_executor import _fit_to_budget

        items = [{"title": "A", "uri": "ua", "excerpt": "short", "confidence": "HIGH"}]

        assert _fit_to_budget(items) is items


# ── Grounding prompts ──────────────────────────────────────────────────────


class TestGroundingPrompts:
    """Grounding variants carry the no-derived-claims rule."""

    def test_all_variants_forbid_derived_claims(self):
        from agent_core.core.prompt_config import PromptConfig

        for variant in (PromptConfig.STRICT_RAG_RULES, PromptConfig.HYBRID_RAG_PREAMBLE):
            assert "No Derived Claims" in variant
        assert "NEVER derive a procedure" in PromptConfig.DATA_HONESTY

    def test_hybrid_no_context_block_forbids_answering_from_knowledge(self):
        from agent_core.core.prompt_config import PromptConfig

        assert "Do NOT answer policy" in PromptConfig.HYBRID_NO_CONTEXT_RULES


# ── skill_query_tool.compose_kendra_queries ────────────────────────────────


class TestComposeKendraQueries:
    def test_returns_query_and_queries_as_separate_entries(self):
        from agent_core.services.skills.skill_query_tool import compose_kendra_queries

        result = compose_kendra_queries({
            "query": "NOC letter for US employees",
            "queries": ["how to generate a letter in Workday"],
        })
        assert result == ["NOC letter for US employees", "how to generate a letter in Workday"]

    def test_dedupes_case_insensitively(self):
        from agent_core.services.skills.skill_query_tool import compose_kendra_queries

        result = compose_kendra_queries({
            "query": "NOC letter",
            "queries": ["noc letter", "how to generate a letter in Workday"],
        })
        assert result == ["NOC letter", "how to generate a letter in Workday"]

    def test_caps_at_max_kendra_queries(self):
        from agent_core.services.skills.skill_query_tool import compose_kendra_queries, MAX_KENDRA_QUERIES

        result = compose_kendra_queries({
            "query": "q1",
            "queries": ["q2", "q3", "q4", "q5"],
        })
        assert len(result) == MAX_KENDRA_QUERIES
        assert result == ["q1", "q2", "q3"]

    def test_drops_blank_entries(self):
        from agent_core.services.skills.skill_query_tool import compose_kendra_queries

        result = compose_kendra_queries({"query": "q1", "queries": ["", "   ", "q2"]})
        assert result == ["q1", "q2"]

    def test_empty_query_and_queries_returns_empty_list(self):
        from agent_core.services.skills.skill_query_tool import compose_kendra_queries

        assert compose_kendra_queries({}) == []

    def test_collapses_internal_whitespace(self):
        from agent_core.services.skills.skill_query_tool import compose_kendra_queries

        result = compose_kendra_queries({"query": "  how  do  i \n get a letter  "})
        assert result == ["how do i get a letter"]


class TestDedupKey:
    def test_case_insensitive(self):
        from agent_core.services.skills.skill_query_tool import dedup_key

        assert dedup_key("NOC letter") == dedup_key("noc letter")

    def test_collapses_internal_whitespace(self):
        from agent_core.services.skills.skill_query_tool import dedup_key

        assert dedup_key("NOC  letter") == dedup_key("NOC letter")

    def test_strips_leading_trailing_whitespace(self):
        from agent_core.services.skills.skill_query_tool import dedup_key

        assert dedup_key("  NOC letter  ") == dedup_key("NOC letter")

    def test_empty_and_none_like_input(self):
        from agent_core.services.skills.skill_query_tool import dedup_key

        assert dedup_key("") == ""
        assert dedup_key("   ") == ""


# ── RetrievalExecutorNode.__call__ multi-angle fan-out ─────────────────────


def _make_node_with_kendra(results_by_query: dict[str, list[dict]]):
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode

    node = RetrievalExecutorNode.__new__(RetrievalExecutorNode)
    node._token_manager = MagicMock()
    node._session_pool = MagicMock()
    node._fast_path_query_composer = MagicMock()

    async def _fake_call_kendra_mcp(*, query, **kwargs):
        return {"result": results_by_query.get(query, [])}

    node._call_kendra_mcp = AsyncMock(side_effect=_fake_call_kendra_mcp)
    return node


BASE_STATE_TOOLS = [
    {
        "tool_name": "KendraAdvancedRAGQuery",
        "tool_server_name": "kendra-mcp",
        "tool_server_url": "http://kendra-mcp-test:8080/mcp",
    }
]


@pytest.mark.asyncio
async def test_fans_out_all_composer_angles_plus_raw_question():
    """FastPathQueryComposer returns multiple angles (entity-phrased +
    procedural-phrased); every angle must fire, plus the raw question."""
    entity_query = "How do I get a NOC letter for US employees in SF Total Rewards?"
    procedural_query = "how to generate a letter in Workday"
    raw_question = "how do i get a NOC letter"

    node = _make_node_with_kendra({
        entity_query: [{"title": "Global Travel Support Letters", "uri": "https://sn/kb1", "text": "NOC requirements"}],
        procedural_query: [{"title": "Global Travel Support Letters", "uri": "https://sn/kb1", "text": "Log in to Workday. Request Reference Letter steps"}],
        raw_question: [{"title": "Verifying Your Employment and Income", "uri": "https://sn/kb2", "text": "Request Reference Letter steps"}],
    })
    node._fast_path_query_composer.compose = AsyncMock(return_value=[entity_query, procedural_query])

    from langchain_core.messages import SystemMessage
    state = {
        "current_skill_type": "hybrid",
        "active_skill": {"skill_name": "PeopleOps", "category_name": "People"},
        "question": raw_question,
        "skill_messages": [SystemMessage(content="sys")],
        "skill_tool_configs": BASE_STATE_TOOLS,
    }

    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
    result = await RetrievalExecutorNode.__call__(node, state, config=None, runtime=None)

    assert node._call_kendra_mcp.await_count == 3
    called_queries = {c.kwargs["query"] for c in node._call_kendra_mcp.await_args_list}
    assert called_queries == {entity_query, procedural_query, raw_question}

    kendra_context = result["kendra_context"]
    titles = {d["title"] for d in kendra_context["source_docs"]}
    assert titles == {"Global Travel Support Letters", "Verifying Your Employment and Income"}
    assert "Request Reference Letter" in kendra_context["context_text"]


@pytest.mark.asyncio
async def test_skips_duplicate_calls_when_all_angles_equal_raw_question():
    """When the composer returns only the raw question (no distinct angle
    available), just one Kendra call should fire — not duplicates."""
    question = "how do i get a NOC letter"

    node = _make_node_with_kendra({
        question: [{"title": "Doc", "uri": "https://sn/doc", "text": "excerpt"}],
    })
    node._fast_path_query_composer.compose = AsyncMock(return_value=[question])

    from langchain_core.messages import SystemMessage
    state = {
        "current_skill_type": "hybrid",
        "active_skill": {"skill_name": "PeopleOps", "category_name": "People"},
        "question": question,
        "skill_messages": [SystemMessage(content="sys")],
        "skill_tool_configs": BASE_STATE_TOOLS,
    }

    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
    await RetrievalExecutorNode.__call__(node, state, config=None, runtime=None)

    assert node._call_kendra_mcp.await_count == 1


@pytest.mark.asyncio
async def test_caps_total_queries_at_max_kendra_queries():
    """Composer returns MAX_KENDRA_QUERIES distinct angles already — the raw
    question backstop must not push the total over the cap."""
    from agent_core.services.skills.skill_query_tool import MAX_KENDRA_QUERIES

    angles = [f"angle-{i}" for i in range(MAX_KENDRA_QUERIES)]
    raw_question = "how do i get a NOC letter"

    node = _make_node_with_kendra({a: [{"title": f"Doc-{a}", "uri": f"https://sn/{a}", "text": "x"}] for a in angles})
    node._fast_path_query_composer.compose = AsyncMock(return_value=angles)

    from langchain_core.messages import SystemMessage
    state = {
        "current_skill_type": "hybrid",
        "active_skill": {"skill_name": "PeopleOps", "category_name": "People"},
        "question": raw_question,
        "skill_messages": [SystemMessage(content="sys")],
        "skill_tool_configs": BASE_STATE_TOOLS,
    }

    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
    await RetrievalExecutorNode.__call__(node, state, config=None, runtime=None)

    assert node._call_kendra_mcp.await_count == MAX_KENDRA_QUERIES
    called_queries = {c.kwargs["query"] for c in node._call_kendra_mcp.await_args_list}
    assert raw_question not in called_queries  # cap already hit by the composer's own angles


@pytest.mark.asyncio
async def test_reasoner_enriched_queries_also_fan_out_against_raw_question():
    """On the reasoner path (_reasoner_kendra_queries set), the composer is
    skipped, but the raw question must still be fanned out alongside the
    reasoner's composed angles."""
    reasoner_query = "NOC letter US San Francisco Total Rewards"
    procedural_query = "how to generate a letter in Workday"
    raw_question = "how do i get a NOC letter"

    node = _make_node_with_kendra({
        reasoner_query: [{"title": "Travel Letters", "uri": "https://sn/kb1", "text": "NOC info"}],
        procedural_query: [{"title": "Travel Letters", "uri": "https://sn/kb1", "text": "Workday steps"}],
        raw_question: [{"title": "Employment Verification", "uri": "https://sn/kb2", "text": "Request Reference Letter steps"}],
    })

    from langchain_core.messages import SystemMessage
    state = {
        "current_skill_type": "hybrid",
        "active_skill": {"skill_name": "PeopleOps", "category_name": "People"},
        "question": raw_question,
        "resolved_request": raw_question,
        "_reasoner_kendra_queries": [reasoner_query, procedural_query],
        "skill_messages": [SystemMessage(content="sys")],
        "skill_tool_configs": BASE_STATE_TOOLS,
    }

    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
    result = await RetrievalExecutorNode.__call__(node, state, config=None, runtime=None)

    node._fast_path_query_composer.compose.assert_not_called()
    assert node._call_kendra_mcp.await_count == 3
    titles = {d["title"] for d in result["kendra_context"]["source_docs"]}
    assert titles == {"Travel Letters", "Employment Verification"}


@pytest.mark.asyncio
async def test_udp_rag_also_fans_out_multiple_angles():
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode

    entity_query = "expense policy for US employees in California"
    raw_question = "what is the expense policy"

    node = RetrievalExecutorNode.__new__(RetrievalExecutorNode)
    node._token_manager = MagicMock()
    node._session_pool = MagicMock()
    node._fast_path_query_composer = MagicMock()
    node._fast_path_query_composer.compose = AsyncMock(return_value=[entity_query])

    async def _fake_call_udp_rag_mcp(*, query, **kwargs):
        if query == entity_query:
            return {"results": [{"title": "CA Expense Addendum", "uri": "https://sn/ca", "text": "CA-specific rules"}]}
        return {"results": [{"title": "General Expense Policy", "uri": "https://sn/general", "text": "general rules"}]}

    node._call_udp_rag_mcp = AsyncMock(side_effect=_fake_call_udp_rag_mcp)

    from langchain_core.messages import SystemMessage
    state = {
        "current_skill_type": "hybrid",
        "active_skill": {"skill_name": "Expense", "category_name": "Finance", "skill_id": "skill-123"},
        "question": raw_question,
        "skill_messages": [SystemMessage(content="sys")],
        "skill_tool_configs": [
            {
                "tool_name": "search_knowledge_base",
                "tool_server_name": "UDP RAG MCP (OBT)",
                "tool_server_url": "http://udp-rag-test:8080/mcp",
            }
        ],
    }

    result = await RetrievalExecutorNode.__call__(node, state, config={"configurable": {}}, runtime=None)

    assert node._call_udp_rag_mcp.await_count == 2
    titles = {d["title"] for d in result["kendra_context"]["source_docs"]}
    assert titles == {"CA Expense Addendum", "General Expense Policy"}


# ── skill_query_tool.extract_search_guidance ───────────────────────────────


class TestExtractSearchGuidance:
    def test_extracts_section_up_to_next_heading(self):
        from agent_core.services.skills.skill_query_tool import extract_search_guidance

        prompt = (
            "You are a helper.\n\n"
            "## Search Guidance\n"
            "Articles document letters generically — also try the procedural angle.\n\n"
            "## Another Section\n"
            "Ignore this."
        )
        assert extract_search_guidance(prompt) == (
            "Articles document letters generically — also try the procedural angle."
        )

    def test_extracts_to_end_of_prompt_when_no_trailing_heading(self):
        from agent_core.services.skills.skill_query_tool import extract_search_guidance

        prompt = "Intro.\n\n## Search Guidance\nOnly guidance, no more sections."
        assert extract_search_guidance(prompt) == "Only guidance, no more sections."

    def test_returns_empty_when_marker_absent(self):
        from agent_core.services.skills.skill_query_tool import extract_search_guidance

        assert extract_search_guidance("No guidance section here.") == ""

    def test_returns_empty_for_falsy_input(self):
        from agent_core.services.skills.skill_query_tool import extract_search_guidance

        assert extract_search_guidance("") == ""


# ── retrieval_executor: skill-authored search guidance ─────────────────────


@pytest.mark.asyncio
async def test_fast_path_passes_search_guidance_to_composer():
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
    from langchain_core.messages import SystemMessage

    node = RetrievalExecutorNode.__new__(RetrievalExecutorNode)
    node._token_manager = MagicMock()
    node._session_pool = MagicMock()
    node._fast_path_query_composer = MagicMock()
    node._fast_path_query_composer.compose = AsyncMock(return_value=["q"])
    node._call_kendra_mcp = AsyncMock(return_value={"result": []})

    state = {
        "current_skill_type": "hybrid",
        "active_skill": {"skill_name": "PeopleOps", "category_name": "People"},
        "question": "how do i get a NOC letter",
        "skill_messages": [SystemMessage(
            content="You are a helper.\n\n## Search Guidance\nAlso try a procedural phrasing."
        )],
        "skill_tool_configs": BASE_STATE_TOOLS,
    }

    await RetrievalExecutorNode.__call__(node, state, config=None, runtime=None)

    node._fast_path_query_composer.compose.assert_awaited_once_with(
        "how do i get a NOC letter", state["active_skill"], "", "Also try a procedural phrasing."
    )


@pytest.mark.asyncio
async def test_reasoner_path_makes_supplementary_composer_call_only_when_guidance_present():
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
    from langchain_core.messages import SystemMessage

    node = _make_node_with_kendra({
        "reasoner query": [{"title": "Doc", "uri": "https://sn/doc", "text": "x"}],
    })
    node._fast_path_query_composer.compose = AsyncMock(return_value=["procedural angle"])

    state = {
        "current_skill_type": "hybrid",
        "active_skill": {"skill_name": "PeopleOps", "category_name": "People"},
        "question": "how do i get a NOC letter",
        "resolved_request": "how do i get a NOC letter",
        "_reasoner_kendra_queries": ["reasoner query"],
        "skill_messages": [SystemMessage(
            content="You are a helper.\n\n## Search Guidance\nAlso try a procedural phrasing."
        )],
        "skill_tool_configs": BASE_STATE_TOOLS,
    }

    await RetrievalExecutorNode.__call__(node, state, config=None, runtime=None)

    node._fast_path_query_composer.compose.assert_awaited_once_with(
        "how do i get a NOC letter", state["active_skill"], "", "Also try a procedural phrasing."
    )
    called_queries = {c.kwargs["query"] for c in node._call_kendra_mcp.await_args_list}
    assert "procedural angle" in called_queries


@pytest.mark.asyncio
async def test_guidance_queries_survive_the_cap_when_reasoner_already_fills_budget():
    """Regression: guidance queries must not be silently discarded by the
    MAX_KENDRA_QUERIES cap just because the reasoner's own angles already
    fill the budget — the supplementary composer call cost an LLM round trip
    and the reasoner never had this guidance available in the first place."""
    from agent_core.services.skills.skill_query_tool import MAX_KENDRA_QUERIES
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
    from langchain_core.messages import SystemMessage

    reasoner_angles = [f"reasoner-angle-{i}" for i in range(MAX_KENDRA_QUERIES)]
    guidance_query = "procedural angle from guidance"

    node = _make_node_with_kendra({
        **{a: [{"title": f"Doc-{a}", "uri": f"https://sn/{a}", "text": "x"}] for a in reasoner_angles},
        guidance_query: [{"title": "Guidance Doc", "uri": "https://sn/guidance", "text": "x"}],
    })
    node._fast_path_query_composer.compose = AsyncMock(return_value=[guidance_query])

    state = {
        "current_skill_type": "hybrid",
        "active_skill": {"skill_name": "PeopleOps", "category_name": "People"},
        "question": "how do i get a NOC letter",
        "resolved_request": "how do i get a NOC letter",
        "_reasoner_kendra_queries": reasoner_angles,
        "skill_messages": [SystemMessage(
            content="You are a helper.\n\n## Search Guidance\nAlso try a procedural phrasing."
        )],
        "skill_tool_configs": BASE_STATE_TOOLS,
    }

    await RetrievalExecutorNode.__call__(node, state, config=None, runtime=None)

    called_queries = {c.kwargs["query"] for c in node._call_kendra_mcp.await_args_list}
    assert guidance_query in called_queries
    assert len(called_queries) == MAX_KENDRA_QUERIES


@pytest.mark.asyncio
async def test_duplicate_guidance_angle_does_not_consume_a_reserved_slot():
    """Regression: when the supplementary guidance composer call falls back
    to the raw question (or otherwise returns a duplicate of an existing
    angle), that duplicate must not reserve a slot at the expense of a
    genuinely distinct reasoner angle — the dedup at the end would have
    collapsed the duplicate anyway, so reserving space for it just drops a
    real angle for nothing."""
    from agent_core.services.skills.skill_query_tool import MAX_KENDRA_QUERIES
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
    from langchain_core.messages import SystemMessage

    raw_question = "how do i get a NOC letter"
    reasoner_angles = [f"reasoner-angle-{i}" for i in range(MAX_KENDRA_QUERIES)]

    node = _make_node_with_kendra({
        **{a: [{"title": f"Doc-{a}", "uri": f"https://sn/{a}", "text": "x"}] for a in reasoner_angles},
    })
    # Guidance composer "fails" and falls back to the raw question — a
    # guaranteed duplicate of base_question, not a genuinely new angle.
    node._fast_path_query_composer.compose = AsyncMock(return_value=[raw_question])

    state = {
        "current_skill_type": "hybrid",
        "active_skill": {"skill_name": "PeopleOps", "category_name": "People"},
        "question": raw_question,
        "resolved_request": raw_question,
        "_reasoner_kendra_queries": reasoner_angles,
        "skill_messages": [SystemMessage(
            content="You are a helper.\n\n## Search Guidance\nAlso try a procedural phrasing."
        )],
        "skill_tool_configs": BASE_STATE_TOOLS,
    }

    await RetrievalExecutorNode.__call__(node, state, config=None, runtime=None)

    called_queries = {c.kwargs["query"] for c in node._call_kendra_mcp.await_args_list}
    # All 3 reasoner angles must survive — none dropped for the duplicate.
    assert called_queries == set(reasoner_angles)


@pytest.mark.asyncio
async def test_final_query_dedup_is_case_insensitive():
    """Regression: an LLM angle that differs only in case from the raw
    question (or another angle) must not consume a separate query slot."""
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
    from langchain_core.messages import SystemMessage

    node = _make_node_with_kendra({
        "NOC letter": [{"title": "Doc", "uri": "https://sn/doc", "text": "x"}],
    })
    node._fast_path_query_composer.compose = AsyncMock(return_value=["NOC letter"])

    state = {
        "current_skill_type": "hybrid",
        "active_skill": {"skill_name": "PeopleOps", "category_name": "People"},
        "question": "noc letter",  # same as the composed angle, differing only in case
        "skill_messages": [SystemMessage(content="sys")],
        "skill_tool_configs": BASE_STATE_TOOLS,
    }

    await RetrievalExecutorNode.__call__(node, state, config=None, runtime=None)

    assert node._call_kendra_mcp.await_count == 1


@pytest.mark.asyncio
async def test_final_query_dedup_collapses_internal_whitespace():
    """Regression: an LLM angle differing from the raw question only in
    internal whitespace (e.g. a double space) must not consume a separate
    query slot — dedup must collapse whitespace, not just strip+lowercase."""
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
    from langchain_core.messages import SystemMessage

    node = _make_node_with_kendra({
        "NOC letter": [{"title": "Doc", "uri": "https://sn/doc", "text": "x"}],
    })
    node._fast_path_query_composer.compose = AsyncMock(return_value=["NOC  letter"])  # double space

    state = {
        "current_skill_type": "hybrid",
        "active_skill": {"skill_name": "PeopleOps", "category_name": "People"},
        "question": "NOC letter",  # single space — same phrasing, different whitespace
        "skill_messages": [SystemMessage(content="sys")],
        "skill_tool_configs": BASE_STATE_TOOLS,
    }

    await RetrievalExecutorNode.__call__(node, state, config=None, runtime=None)

    assert node._call_kendra_mcp.await_count == 1


@pytest.mark.asyncio
async def test_guidance_reservation_dedup_collapses_internal_whitespace():
    """Regression: a guidance angle differing from a reasoner angle only in
    internal whitespace must be recognized as a duplicate during capacity
    reservation — not counted as new and allowed to displace a distinct
    reasoner angle."""
    from agent_core.services.skills.skill_query_tool import MAX_KENDRA_QUERIES
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
    from langchain_core.messages import SystemMessage

    reasoner_angles = ["NOC letter", "reasoner-angle-1", "reasoner-angle-2"]
    assert len(reasoner_angles) == MAX_KENDRA_QUERIES
    raw_question = "how do i get a NOC letter"

    node = _make_node_with_kendra({
        **{a: [{"title": f"Doc-{a}", "uri": f"https://sn/{a}", "text": "x"}] for a in reasoner_angles},
    })
    # Guidance composer returns a whitespace-variant duplicate of the first
    # reasoner angle ("NOC  letter" with a double space vs "NOC letter").
    node._fast_path_query_composer.compose = AsyncMock(return_value=["NOC  letter"])

    state = {
        "current_skill_type": "hybrid",
        "active_skill": {"skill_name": "PeopleOps", "category_name": "People"},
        "question": raw_question,
        "resolved_request": raw_question,
        "_reasoner_kendra_queries": reasoner_angles,
        "skill_messages": [SystemMessage(
            content="You are a helper.\n\n## Search Guidance\nAlso try a procedural phrasing."
        )],
        "skill_tool_configs": BASE_STATE_TOOLS,
    }

    await RetrievalExecutorNode.__call__(node, state, config=None, runtime=None)

    called_queries = {c.kwargs["query"] for c in node._call_kendra_mcp.await_args_list}
    # All 3 reasoner angles must survive — the whitespace-variant duplicate
    # must not have reserved a slot at their expense.
    assert called_queries == set(reasoner_angles)


# ── FastPathQueryComposer.compose: search_guidance fold-in ─────────────────


@pytest.mark.asyncio
async def test_composer_folds_search_guidance_into_llm_instruction():
    from agent_core.services.skills.fast_path_query_composer import FastPathQueryComposer

    composer = FastPathQueryComposer()
    captured_messages = []

    async def _fake_get_llm():
        llm = MagicMock()

        def _bind_tools(tools, tool_choice):
            bound = MagicMock()

            async def _ainvoke(messages):
                captured_messages.extend(messages)
                response = MagicMock()
                response.tool_calls = [{"args": {"query": "how do i get a NOC letter"}}]
                return response

            bound.ainvoke = _ainvoke
            return bound

        llm.bind_tools = _bind_tools
        return llm

    composer._get_llm = _fake_get_llm

    await composer.compose(
        "how do i get a NOC letter",
        {"skill_name": "PeopleOps", "skill_description": "HR knowledge"},
        "  - country: US",
        "Also try a procedural phrasing of the request.",
    )

    system_text = captured_messages[0].content
    assert "Skill-specific search guidance" in system_text
    assert "Also try a procedural phrasing of the request." in system_text


@pytest.mark.asyncio
async def test_composer_returns_raw_question_without_context_or_guidance():
    from agent_core.services.skills.fast_path_query_composer import FastPathQueryComposer

    composer = FastPathQueryComposer()
    result = await composer.compose("how do i get a NOC letter", {"skill_name": "PeopleOps"}, "")
    assert result == ["how do i get a NOC letter"]


@pytest.mark.asyncio
async def test_composer_runs_with_guidance_alone_even_without_user_info():
    from agent_core.services.skills.fast_path_query_composer import FastPathQueryComposer

    composer = FastPathQueryComposer()

    async def _fake_get_llm():
        llm = MagicMock()

        def _bind_tools(tools, tool_choice):
            bound = MagicMock()

            async def _ainvoke(messages):
                response = MagicMock()
                response.tool_calls = [{"args": {"query": "procedural angle"}}]
                return response

            bound.ainvoke = _ainvoke
            return bound

        llm.bind_tools = _bind_tools
        return llm

    composer._get_llm = _fake_get_llm

    result = await composer.compose(
        "how do i get a NOC letter", {"skill_name": "PeopleOps"}, "", "Try a procedural phrasing.",
    )
    assert result == ["procedural angle"]
