"""Loading, sampling and partitioning LangSmith examples — shared by every case.

A case always materializes an explicit example list rather than handing
``aevaluate`` a dataset name. Three reasons: ``--limit`` has to sample
reproducibly (each row drives real MCP calls, so smoking one row before a full
run matters), ``--rerun-experiment`` supplies its own subset of rows, and
``--split`` carves the dataset into equal parts that run as separate
experiments.

Splits are computed here rather than stored on the dataset. A LangSmith
*dataset split* is a persistent tag, which suits a durable grouping (by form
family, by expected_status); ``--split`` instead exists to fit a run inside a
credential window, so the division is positional and derived — nothing is
written back to the dataset, and the same ``p2`` means the same rows for any
dataset of the same length.
"""
from __future__ import annotations

import random
from typing import Callable, Sequence

from langsmith import Client


def partition_examples(examples: Sequence, parts: int) -> list[list]:
    """Split ``examples`` into ``parts`` contiguous, near-equal chunks.

    Dataset order is preserved and the remainder is spread over the leading
    chunks, so sizes differ by at most one and every row lands in exactly one
    part. Positional by design: ``p1..pN`` over an unchanged dataset is a stable
    cover, and re-running one part re-runs the same rows.
    """
    if parts < 1:
        raise ValueError(f"parts must be >= 1, got {parts}")
    rows = list(examples)
    if parts > len(rows):
        raise ValueError(
            f"cannot split {len(rows)} example(s) into {parts} part(s) — "
            "every part would have to be non-empty"
        )
    base, extra = divmod(len(rows), parts)
    out: list[list] = []
    start = 0
    for i in range(parts):
        size = base + (1 if i < extra else 0)
        out.append(rows[start:start + size])
        start += size
    return out


def parse_split_spec(spec: str) -> tuple[list[int], int]:
    """Parse a ``--split`` value into (selected 1-based indices, total parts).

    Accepts the shapes a caller actually types::

        p2            -> ([2], 3)      # default total of 3
        p1,p3         -> ([1, 3], 3)
        p2/4          -> ([2], 4)
        p1,p2/4       -> ([1, 2], 4)
        2/4           -> ([2], 4)      # bare index, `p` optional

    The total comes from the ``/N`` suffix when present; otherwise it defaults
    to the highest index named, so ``p1,p2`` means halves and ``p2`` alone means
    thirds only if nothing larger was asked for. Being explicit (``p2/4``) is
    always unambiguous and is what the runner echoes back.
    """
    text = (spec or "").strip().replace(" ", "")
    if not text:
        raise ValueError("--split was empty; try p1/3 or p1,p2/4")

    total: int | None = None
    if "/" in text:
        text, _, total_text = text.rpartition("/")
        if not total_text.isdigit():
            raise ValueError(f"split total must be a number, got '{total_text}'")
        total = int(total_text)

    # Brackets are stripped after the /N split so `[p1,p2]/4` works as well as
    # the bare `p1,p2/4` — the list form is what reads naturally in a shell.
    text = text.strip("[]()")
    if not text:
        raise ValueError("--split named no parts; try p1/3 or p1,p2/4")

    indices: list[int] = []
    for token in text.split(","):
        token = token.strip()
        if not token:
            continue
        body = token[1:] if token[:1].lower() == "p" else token
        if not body.isdigit():
            raise ValueError(
                f"bad split part '{token}' — use p1, p2, … optionally with /N"
            )
        value = int(body)
        if value < 1:
            raise ValueError(f"split parts are 1-based, got '{token}'")
        if value not in indices:
            indices.append(value)

    if not indices:
        raise ValueError("--split named no parts; try p1/3 or p1,p2/4")

    total = total if total is not None else max(max(indices), 3)
    if any(i > total for i in indices):
        raise ValueError(
            f"--split asked for part {max(indices)} of {total}; "
            f"parts must be within 1..{total}"
        )
    return sorted(indices), total


def select_split(
    examples: Sequence,
    spec: str,
    *,
    log: Callable[[str], None] = print,
    log_prefix: str = "[eval]",
) -> list:
    """Return the rows named by a ``--split`` spec, in dataset order."""
    indices, total = parse_split_spec(spec)
    chunks = partition_examples(examples, total)
    picked = [row for i in indices for row in chunks[i - 1]]
    label = ",".join(f"p{i}" for i in indices)
    # Summarize the shape rather than listing every part — at --split p1/70 the
    # per-part listing was longer than the rest of the run's output.
    counts = sorted({len(c) for c in chunks})
    shape = f"{total} parts of {counts[0]}" if len(counts) == 1 else \
            f"{total} parts of {counts[0]}–{counts[-1]}"
    log(f"{log_prefix} --split {label}/{total}: {len(picked)} of {len(examples)} "
        f"example(s) [{shape}]")
    return picked


def sample_examples(examples: Sequence, limit: int, seed: int) -> list:
    """Pick ``limit`` examples, seeded so ``(limit, seed)`` always reproduces.

    Returned in the original dataset order rather than shuffled, so logs stay
    readable and two runs of the same subset line up row for row.
    """
    if limit >= len(examples):
        return list(examples)
    indices = sorted(random.Random(seed).sample(range(len(examples)), limit))
    return [examples[i] for i in indices]


def load_examples(
    dataset_name: str,
    limit: int | None = None,
    seed: int = 42,
    *,
    split: str | None = None,
    client: Client | None = None,
    log: Callable[[str], None] = print,
    log_prefix: str = "[eval]",
) -> list:
    """Fetch a dataset's examples, optionally split and/or capped.

    ``split`` is applied first so ``--limit`` samples within the chosen part —
    ``--split p2/4 --limit 5`` smoke-tests 5 rows of the part you are about to
    run, rather than 5 rows of the whole dataset.
    """
    client = client or Client()
    examples = list(client.list_examples(dataset_name=dataset_name))
    if split:
        examples = select_split(examples, split, log=log, log_prefix=log_prefix)
    if limit is not None and limit < len(examples):
        log(f"{log_prefix} --limit {limit} (seed={seed}): randomly sampling {limit} of "
            f"{len(examples)} examples.")
        examples = sample_examples(examples, limit, seed)
    return examples


def load_examples_by_id(example_ids: Sequence[str], *, client: Client | None = None) -> list:
    """Read specific examples by id — used by the re-run path."""
    client = client or Client()
    return [client.read_example(eid) for eid in example_ids]
