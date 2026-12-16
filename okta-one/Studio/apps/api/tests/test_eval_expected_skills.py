"""Tests for GET /api/eval/datasets/{dataset_id}/expected-skills and the counterpart
exclusion in POST /run-routing (BTGAI-3472).

* **names are read the way a run reads them** — metadata first, then outputs — so the agents the
  New experiment form pre-selects are the ones a run would score against.
* **the whole dataset is read**, not one page: the helper that pages through everything is the
  one called, so an agent named only in a late row is not missed.
* **distinct, trimmed, first-seen order**; blanks and non-strings are dropped.
* **a clone's live parent leaves the routing pool** — for explicit ids and for all_active — but
  only when the clone is itself in the pool; a parent chosen on its own stays.
"""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi import HTTPException

import eval_routes
from tests.sqlcapture import render

DATASET_ID = str(uuid.uuid4())


def _configured():
    return patch.multiple(
        eval_routes, LANGCHAIN_API_KEY="test-key", LANGSMITH_ENDPOINT="https://example.com"
    )


def _example(*, metadata=None, outputs=None):
    return {"id": str(uuid.uuid4()), "metadata": metadata, "outputs": outputs}


async def test_names_are_distinct_trimmed_and_in_first_seen_order():
    examples = [
        _example(metadata={"expected_skill": "Payroll"}),
        _example(metadata={"expected_skill": "  Benefits  "}),
        _example(metadata={"expected_skill": "Payroll"}),
        _example(outputs={"expected_skill": "Legal"}),
        _example(metadata={"expected_skill": "Benefits"}),
    ]
    with _configured(), patch.object(
        eval_routes, "_fetch_all_dataset_examples", AsyncMock(return_value=examples)
    ):
        result = await eval_routes.eval_dataset_expected_skills(DATASET_ID)

    assert result == {"skill_names": ["Payroll", "Benefits", "Legal"]}


async def test_metadata_wins_over_outputs_and_blank_or_non_string_values_are_dropped():
    examples = [
        _example(metadata={"expected_skill": "From metadata"}, outputs={"expected_skill": "From outputs"}),
        _example(metadata={"expected_skill": "   "}),
        _example(metadata={"expected_skill": 7}),
        _example(),
        {"id": "x"},
    ]
    with _configured(), patch.object(
        eval_routes, "_fetch_all_dataset_examples", AsyncMock(return_value=examples)
    ):
        result = await eval_routes.eval_dataset_expected_skills(DATASET_ID)

    assert result == {"skill_names": ["From metadata"]}


async def test_reads_the_whole_dataset_not_a_page():
    fetch = AsyncMock(return_value=[])
    with _configured(), patch.object(eval_routes, "_fetch_all_dataset_examples", fetch):
        assert await eval_routes.eval_dataset_expected_skills(DATASET_ID) == {"skill_names": []}

    fetch.assert_awaited_once_with(DATASET_ID)


async def test_invalid_dataset_id_is_a_400_and_missing_config_a_500():
    with _configured(), pytest.raises(HTTPException) as bad_id:
        await eval_routes.eval_dataset_expected_skills("not-a-uuid")
    assert bad_id.value.status_code == 400

    with patch.multiple(eval_routes, LANGCHAIN_API_KEY="", LANGSMITH_ENDPOINT=""), pytest.raises(
        HTTPException
    ) as unconfigured:
        await eval_routes.eval_dataset_expected_skills(DATASET_ID)
    assert unconfigured.value.status_code == 500


async def test_langsmith_failure_is_a_502():
    with _configured(), patch.object(
        eval_routes,
        "_fetch_all_dataset_examples",
        AsyncMock(side_effect=httpx.ConnectError("down")),
    ), pytest.raises(HTTPException) as caught:
        await eval_routes.eval_dataset_expected_skills(DATASET_ID)

    assert caught.value.status_code == 502


def _db_with_clones(pairs):
    """pairs: (clone_id, parent_id) rows the counterpart query returns."""
    result = MagicMock()
    result.fetchall.return_value = [(uuid.UUID(c), uuid.UUID(p)) for c, p in pairs]
    db = AsyncMock()
    db.execute = AsyncMock(return_value=result)
    return db


PARENT, CLONE, OTHER = (str(uuid.uuid4()) for _ in range(3))


async def test_parent_leaves_the_pool_when_its_clone_is_in_it():
    db = _db_with_clones([(CLONE, PARENT)])

    assert await eval_routes._without_counterparts(db, [PARENT, CLONE, OTHER]) == [CLONE, OTHER]


async def test_only_clones_in_the_pool_are_looked_up():
    """A parent chosen on its own stays because the lookup is limited to pooled clones: a clone
    outside the pool is never read, so its parent is never dropped on its account."""
    db = _db_with_clones([])

    assert await eval_routes._without_counterparts(db, [PARENT, OTHER]) == [PARENT, OTHER]

    sql, _ = render(db.execute.await_args.args[0], None)
    assert "skill.skill_id IN" in sql
    assert "skill.source_skill_id IS NOT NULL" in sql


async def test_a_clone_whose_parent_is_not_pooled_changes_nothing_and_logs_nothing():
    db = _db_with_clones([(CLONE, str(uuid.uuid4()))])

    with patch.object(eval_routes, "logger") as log:
        assert await eval_routes._without_counterparts(db, [CLONE, OTHER]) == [CLONE, OTHER]

    log.info.assert_not_called()


async def test_dropped_counterparts_are_logged():
    db = _db_with_clones([(CLONE, PARENT)])

    with patch.object(eval_routes, "logger") as log:
        await eval_routes._without_counterparts(db, [PARENT, CLONE])

    log.info.assert_called_once_with("eval_counterparts_excluded", counterpart_ids=[PARENT])


async def test_an_empty_pool_is_returned_as_is_without_querying():
    db = _db_with_clones([])

    assert await eval_routes._without_counterparts(db, []) == []
    db.execute.assert_not_awaited()


async def test_matches_ids_however_they_are_spelled():
    """The database returns lowercase hyphenated ids; the caller may send any valid spelling."""
    parent, clone = uuid.uuid4(), uuid.uuid4()
    db = _db_with_clones([(str(clone), str(parent))])

    # parent: unhyphenated upper-case; clone: hyphenated upper-case. The parent must still go.
    result = await eval_routes._without_counterparts(db, [parent.hex.upper(), str(clone).upper()])

    assert result == [str(clone).upper()]
