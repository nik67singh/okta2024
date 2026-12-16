"""Tests for --limit example sampling and --split partitioning.

Reproducibility is the point: each HR-case row drives real MCP calls, so a
``--limit 1`` smoke run has to be re-runnable against the *same* row, and a
``--limit N`` calibration run has to be comparable across two invocations.

``--split`` carries a stronger obligation than ``--limit``: the parts are
combined back into one score by ``--merge-experiments``, so they must form an
exact cover of the dataset — every row in exactly one part. A gap silently
under-reports the dataset; an overlap double-counts rows in the combined mean.
"""
from __future__ import annotations

import pytest

from evals.mcp.servicenow.hr_case.src.langsmith.examples import (
    parse_split_spec,
    partition_examples,
    sample_examples,
    select_split,
)


class TestSampleExamples:
    def test_limit_at_or_above_size_returns_everything(self):
        examples = list(range(5))
        assert sample_examples(examples, 5, seed=42) == examples
        assert sample_examples(examples, 99, seed=42) == examples

    def test_returns_requested_count(self):
        assert len(sample_examples(list(range(100)), 7, seed=42)) == 7

    def test_same_seed_and_limit_reproduce_the_same_subset(self):
        examples = list(range(100))
        first = sample_examples(examples, 10, seed=42)
        second = sample_examples(examples, 10, seed=42)
        assert first == second

    def test_different_seed_draws_a_different_subset(self):
        examples = list(range(100))
        assert sample_examples(examples, 10, seed=42) != \
               sample_examples(examples, 10, seed=43)

    def test_dataset_order_is_preserved(self):
        # Sampled, not shuffled — so logs line up row for row between runs.
        picked = sample_examples(list(range(100)), 10, seed=42)
        assert picked == sorted(picked)

    def test_returns_actual_elements_not_indices(self):
        examples = [f"ex-{i}" for i in range(50)]
        for item in sample_examples(examples, 5, seed=7):
            assert item in examples

    def test_does_not_mutate_the_input(self):
        examples = list(range(20))
        before = list(examples)
        sample_examples(examples, 5, seed=1)
        assert examples == before

    def test_no_duplicates(self):
        picked = sample_examples(list(range(100)), 25, seed=3)
        assert len(set(picked)) == len(picked)


class TestPartitionExamples:
    # The live dataset sizes, plus shapes that exercise the remainder.
    @pytest.mark.parametrize("size,parts", [
        (139, 2), (139, 3), (139, 4), (307, 4), (307, 8),
        (10, 3), (7, 7), (1, 1), (100, 1),
    ])
    def test_parts_are_an_exact_cover_in_dataset_order(self, size, parts):
        chunks = partition_examples(list(range(size)), parts)
        flat = [row for chunk in chunks for row in chunk]
        assert len(chunks) == parts
        assert flat == list(range(size))          # cover, no gap, order kept
        assert len(set(flat)) == size             # no overlap

    @pytest.mark.parametrize("size,parts", [(139, 4), (307, 4), (10, 3)])
    def test_part_sizes_differ_by_at_most_one(self, size, parts):
        sizes = [len(c) for c in partition_examples(list(range(size)), parts)]
        assert max(sizes) - min(sizes) <= 1

    def test_remainder_goes_to_the_leading_parts(self):
        sizes = [len(c) for c in partition_examples(list(range(10)), 3)]
        assert sizes == [4, 3, 3]

    def test_more_parts_than_rows_is_rejected(self):
        # Silently returning empty parts would make a combined run look complete.
        with pytest.raises(ValueError, match="cannot split"):
            partition_examples(list(range(3)), 5)

    def test_zero_parts_is_rejected(self):
        with pytest.raises(ValueError, match="must be >= 1"):
            partition_examples(list(range(10)), 0)

    def test_does_not_mutate_the_input(self):
        examples = list(range(20))
        before = list(examples)
        partition_examples(examples, 4)
        assert examples == before


class TestParseSplitSpec:
    @pytest.mark.parametrize("spec,expected", [
        ("p1", ([1], 3)),                   # bare part, default total of 3
        ("p2/4", ([2], 4)),
        ("p1,p3", ([1, 3], 3)),
        ("p1,p2/4", ([1, 2], 4)),
        ("2/4", ([2], 4)),                  # the `p` is optional
        ("[p1,p2,p3]", ([1, 2, 3], 3)),     # list form, as typed in a shell
        ("[p1,p2]/4", ([1, 2], 4)),
        ("(p1,p3)/5", ([1, 3], 5)),
        (" p3 / 5 ", ([3], 5)),             # whitespace tolerated
        ("p1,p1/3", ([1], 3)),              # repeats collapse
        ("p3,p1/4", ([1, 3], 4)),           # returned sorted
    ])
    def test_accepted_shapes(self, spec, expected):
        assert parse_split_spec(spec) == expected

    @pytest.mark.parametrize("spec,match", [
        ("", "empty"),
        ("[]", "no parts"),
        ("p0/3", "1-based"),
        ("p5/4", "within 1..4"),
        ("px", "bad split part"),
        ("p1/abc", "must be a number"),
    ])
    def test_rejected_shapes(self, spec, match):
        with pytest.raises(ValueError, match=match):
            parse_split_spec(spec)


class TestSelectSplit:
    def test_selected_part_matches_the_partition(self):
        rows = list(range(139))
        chunks = partition_examples(rows, 4)
        assert select_split(rows, "p2/4", log=lambda _m: None) == chunks[1]

    def test_multiple_parts_concatenate_in_dataset_order(self):
        rows = list(range(100))
        picked = select_split(rows, "p1,p3/4", log=lambda _m: None)
        chunks = partition_examples(rows, 4)
        assert picked == chunks[0] + chunks[2]
        assert picked == sorted(picked)

    def test_every_part_together_reconstructs_the_dataset(self):
        """The contract --merge-experiments depends on."""
        rows = list(range(307))
        picked = select_split(rows, "p1,p2,p3,p4/4", log=lambda _m: None)
        assert picked == rows

    def test_parts_are_disjoint_across_separate_invocations(self):
        rows = list(range(139))
        seen: list = []
        for part in range(1, 5):
            seen += select_split(rows, f"p{part}/4", log=lambda _m: None)
        assert sorted(seen) == rows
        assert len(set(seen)) == len(rows)
