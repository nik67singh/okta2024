"""_save_utterances: add-only semantics, single multi-row INSERT, and the
MAX_UTTERANCES_PER_SKILL cap.

Regression cover for the "adding 3-4 utterances is slow" bug: the old PUT
/api/skills/{skill_id} handler deleted every existing 'utterance'-type row and
re-embedded the whole set on every save. _save_utterances itself was already
add-only and already batched the *embedding* computation (one model.embed(list)
call) — what it did NOT batch was the write: one INSERT round-trip per row. These
tests pin the write-side fix (one INSERT for the whole batch) and the new cap,
using a minimal capturing session rather than the full route, since the
call-order/locking behavior around PUT is already covered by
test_skill_utterance_delete.py.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import skills.helpers as helpers
from tests.sqlcapture import render

SKILL_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")


class Result:
    def __init__(self, rows=()):
        self._rows = list(rows)

    def __iter__(self):
        return iter(self._rows)


class CapturingSession:
    """Answers the SELECT _save_utterances issues to find existing texts;
    records every other execute() call for inspection."""

    def __init__(self, existing_texts=()):
        self.existing_texts = list(existing_texts)
        self.executed = []

    async def execute(self, stmt, params=None):
        sql, bound = render(stmt, params)
        self.executed.append((sql, bound))
        if sql.startswith("SELECT"):
            return Result([(t,) for t in self.existing_texts])
        return Result()


@pytest.fixture(autouse=True)
def embed(monkeypatch):
    """Deterministic embedding: one distinct vector per text, in call order."""
    def _embed(texts):
        return iter([SimpleNamespace(tolist=lambda i=i: [float(i), 0.0]) for i in range(len(texts))])
    mock = Mock(side_effect=_embed)
    monkeypatch.setattr(helpers, "_get_embedding_model", lambda: SimpleNamespace(embed=mock))
    return mock


def _inserts(db):
    return [e for e in db.executed if e[0].startswith("INSERT")]


async def test_new_texts_are_written_in_a_single_insert_statement():
    db = CapturingSession(existing_texts=["existing one", "existing two"])
    await helpers._save_utterances(db, SKILL_ID, ["Add A", "Add B", "Add C"], "tester@okta.com")

    inserts = _inserts(db)
    assert len(inserts) == 1, "adding N new rows must cost exactly one INSERT, not N"
    sql, bound = inserts[0]
    assert sql.count("VALUES") == 1
    # 3 rows -> 3 value tuples in one VALUES clause.
    assert sql.count("CAST(") == 3
    assert {bound["txt0"], bound["txt1"], bound["txt2"]} == {"Add A", "Add B", "Add C"}
    assert bound["utype0"] == "utterance"
    assert bound["usr0"] == "tester@okta.com"


async def test_existing_rows_are_never_deleted_or_touched():
    db = CapturingSession(existing_texts=["existing one"])
    await helpers._save_utterances(db, SKILL_ID, ["new text"], "tester@okta.com")

    kinds = [sql.split()[0] for sql, _ in db.executed]
    assert "DELETE" not in kinds
    assert "UPDATE" not in kinds


async def test_case_insensitive_duplicates_are_skipped_not_reinserted():
    db = CapturingSession(existing_texts=["Reset my password"])
    await helpers._save_utterances(
        db, SKILL_ID, ["reset MY password", "  ", "Genuinely new"], "tester@okta.com"
    )

    inserts = _inserts(db)
    assert len(inserts) == 1
    _, bound = inserts[0]
    # Only the genuinely-new, non-blank text should have been embedded/inserted.
    all_texts = {v for k, v in bound.items() if k.startswith("txt")}
    assert all_texts == {"Genuinely new"}


async def test_all_duplicates_or_blank_skips_the_insert_entirely():
    db = CapturingSession(existing_texts=["Reset my password"])
    await helpers._save_utterances(db, SKILL_ID, ["reset my password", "   ", ""], "tester@okta.com")
    assert _inserts(db) == []


@pytest.mark.parametrize(
    "existing_count,new_count,should_raise",
    [
        (helpers.MAX_UTTERANCES_PER_SKILL - 1, 1, False),   # lands exactly at the cap
        (helpers.MAX_UTTERANCES_PER_SKILL, 1, True),        # one over
        (helpers.MAX_UTTERANCES_PER_SKILL - 2, 5, True),    # batch pushes it over
    ],
)
async def test_max_utterances_cap_is_enforced(existing_count, new_count, should_raise):
    existing = [f"existing {i}" for i in range(existing_count)]
    new = [f"brand new {i}" for i in range(new_count)]
    db = CapturingSession(existing_texts=existing)

    if should_raise:
        with pytest.raises(helpers.UtteranceLimitExceeded) as exc:
            await helpers._save_utterances(db, SKILL_ID, new, "tester@okta.com")
        assert exc.value.current_count == existing_count
        assert exc.value.limit == helpers.MAX_UTTERANCES_PER_SKILL
        assert _inserts(db) == []  # cap check happens before any write
    else:
        await helpers._save_utterances(db, SKILL_ID, new, "tester@okta.com")
        assert len(_inserts(db)) == 1


async def test_cap_does_not_apply_to_topic_rows():
    """Topics are few and system-generated — the cap is about authored utterance
    volume, not topic rows, which _replace_topics manages separately."""
    existing = [f"topic {i}" for i in range(helpers.MAX_UTTERANCES_PER_SKILL)]
    db = CapturingSession(existing_texts=existing)
    await helpers._save_utterances(
        db, SKILL_ID, ["one more topic"], "tester@okta.com", utterance_type="topic"
    )
    assert len(_inserts(db)) == 1


async def test_large_batch_stays_within_a_single_statement():
    """Sanity check on the bind-parameter math backing 'one INSERT is always
    enough': MAX_UTTERANCES_PER_SKILL rows x 6 params/row must clear comfortably
    under asyncpg's ~32,767 parameter ceiling."""
    db = CapturingSession(existing_texts=[])
    new = [f"utterance number {i}" for i in range(helpers.MAX_UTTERANCES_PER_SKILL)]
    await helpers._save_utterances(db, SKILL_ID, new, "tester@okta.com")

    inserts = _inserts(db)
    assert len(inserts) == 1
    _, bound = inserts[0]
    # 5 distinct param names per row (sid, txt, emb, utype, usr) — usr is reused for
    # both created_by and last_updated_by in the same row's VALUES tuple, so it is
    # one bound param, not two.
    assert len(bound) == helpers.MAX_UTTERANCES_PER_SKILL * 5
