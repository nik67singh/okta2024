"""Tests for rebuilding flattened chunk rows as Markdown tables."""

import pytest

from agent_core.utils.table_text import flattened_rows_to_markdown

P = "[How to think about job level]"
SUP = "IC Track – Support Levels"
PRO = "IC Track – Professional Levels"
MGT = "Management Track"


def _row(sup: str, pro: str, mgt: str) -> str:
    return f"{P} | {SUP}: {sup} | {PRO}: {pro} | {MGT}: {mgt}"


CHUNK = "\n".join(
    [
        "For reference, here is how levels map across tracks:",
        _row("–", "–", "M6 – Sr Director"),
        _row("–", "P6 – Principal", "M5 – Director"),
        _row("–", "P2 – Developing", "M1 – Supervisor"),
        _row("S4 – Highly Skilled", "P1 – Entry", "–"),
        _row("S3 – Senior", "–", "–"),
        "NOTE: If the scope does not clearly land on one level, submit a Compensation Inquiry.",
    ]
)

EXPECTED = "\n".join(
    [
        "For reference, here is how levels map across tracks:",
        "",
        "How to think about job level",
        "",
        f"| {SUP} | {PRO} | {MGT} |",
        "| --- | --- | --- |",
        "| — | — | M6 – Sr Director |",
        "| — | P6 – Principal | M5 – Director |",
        "| — | P2 – Developing | M1 – Supervisor |",
        "| S4 – Highly Skilled | P1 – Entry | — |",
        "| S3 – Senior | — | — |",
        "",
        "NOTE: If the scope does not clearly land on one level, submit a Compensation Inquiry.",
    ]
)


def test_rows_become_table_with_empty_cells_kept_in_place() -> None:
    assert flattened_rows_to_markdown(CHUNK) == EXPECTED


def test_idempotent() -> None:
    once = flattened_rows_to_markdown(CHUNK)
    assert flattened_rows_to_markdown(once) == once


@pytest.mark.parametrize("empty", ["-", "–", "—", ""])
def test_empty_markers_all_become_one_marker(empty: str) -> None:
    text = "\n".join([_row(empty, "P1 – Entry", "M1 – Supervisor"), _row("S1", empty, empty)])
    out = flattened_rows_to_markdown(text).splitlines()
    assert out[-2] == "| — | P1 – Entry | M1 – Supervisor |"
    assert out[-1] == "| S1 | — | — |"


def test_value_keeps_dash_and_colon() -> None:
    text = "\n".join([f"[T] | A: x – y | B: 10:30", f"[T] | A: z | B: 11:45"])
    out = flattened_rows_to_markdown(text)
    assert "| x – y | 10:30 |" in out
    assert "| z | 11:45 |" in out


def test_pipe_inside_value_is_escaped() -> None:
    text = "\n".join(["[T] | A: a|b | B: c", "[T] | A: d | B: e"])
    assert "| a\\|b | c |" in flattened_rows_to_markdown(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "plain prose with a | pipe in it",
        "- bullet one\n- bullet two",
        "| a | b |\n| --- | --- |\n| 1 | 2 |",
        # a single flattened line is not a run
        _row("–", "P6 – Principal", "M5 – Director"),
        # different prefixes
        "[A] | X: 1 | Y: 2\n[B] | X: 3 | Y: 4",
        # different labels
        "[A] | X: 1 | Y: 2\n[A] | X: 3 | Z: 4",
        # a cell with no label
        "[A] | X: 1 | just text\n[A] | X: 3 | just text",
        # duplicate labels
        "[A] | X: 1 | X: 2\n[A] | X: 3 | X: 4",
        # blank line splits the run into singles
        _row("–", "–", "M6") + "\n\n" + _row("–", "P6", "M5"),
        # fenced code is left alone
        "```\n" + _row("–", "–", "M6") + "\n" + _row("–", "P6", "M5") + "\n```",
    ],
)
def test_non_matching_text_passes_through_unchanged(text: str) -> None:
    assert flattened_rows_to_markdown(text) == text


def test_two_separate_tables_are_each_converted() -> None:
    text = "[A] | X: 1 | Y: 2\n[A] | X: 3 | Y: 4\n\n[B] | P: 5 | Q: 6\n[B] | P: 7 | Q: 8"
    out = flattened_rows_to_markdown(text)
    assert "| X | Y |" in out and "| P | Q |" in out


def _merged(*texts: str) -> str:
    import json

    from agent_core.graph.nodes.retrieval_executor import _merge_formatted_results

    raw = [
        json.dumps({"results": [{"title": "Page", "uri": "https://x/page", "text": t}]})
        for t in texts
    ]
    return _merge_formatted_results(raw)[0]


def _section(name: str) -> str:
    return "\n".join(f"[{name}] | Level: L{i} | Role: R{i}" for i in (1, 2))


def test_identical_tables_under_different_sections_both_survive_retrieval() -> None:
    context = _merged(_section("US benefits") + "\n\n" + _section("UK benefits"))
    assert context.count("| L1 | R1 |") == 2
    assert context.index("US benefits") < context.index("| L1 | R1 |") < context.index("UK benefits")


def test_repeated_table_from_other_query_variants_still_collapses() -> None:
    text = _section("US benefits")
    assert _merged(text, text).count("| L1 | R1 |") == 1


def test_retrieval_output_is_a_markdown_table() -> None:
    context = _merged(CHUNK)
    assert "| — | — | M6 – Sr Director |" in context
    assert "| --- | --- | --- |" in context
