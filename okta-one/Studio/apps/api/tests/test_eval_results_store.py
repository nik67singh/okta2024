"""Reading a run's results from S3 or, for older runs, from the row (BTGAI-3366)."""
import uuid
from types import SimpleNamespace

import pytest

import eval_results
import eval_storage


def job(**kw):
    base = dict(eval_id=uuid.uuid4(), status="completed", results=[{"q": "from the row"}])
    base.update(kw)
    return SimpleNamespace(**base)


@pytest.fixture(autouse=True)
def _clean():
    eval_results.clear_cache()
    yield
    eval_results.clear_cache()


@pytest.fixture
def archive(monkeypatch):
    state = {"rows": [{"q": "from s3"}], "reads": 0}

    async def get(key):
        state["reads"] += 1
        return state["rows"]

    monkeypatch.setattr(eval_storage, "get_gzip_json", get)
    return state


async def test_an_older_run_reads_the_rows_it_always_had():
    assert await eval_results.load_results(job()) == [{"q": "from the row"}]


async def test_a_run_with_an_archive_reads_it_from_s3(archive):
    assert await eval_results.load_results(job(results_key="k")) == [{"q": "from s3"}]


async def test_a_finished_run_is_read_once_then_served_from_memory(archive):
    j = job(results_key="k")

    await eval_results.load_results(j)
    await eval_results.load_results(j)

    assert archive["reads"] == 1


@pytest.mark.parametrize("status", ["running", "queued", "cancelling"])
async def test_a_run_still_going_is_never_cached(archive, status):
    j = job(results_key="k", status=status)

    await eval_results.load_results(j)
    archive["rows"] = [{"q": "newer"}]

    assert await eval_results.load_results(j) == [{"q": "newer"}]
    assert archive["reads"] == 2


async def test_an_archive_that_expired_falls_back_to_the_row_and_does_not_cache_the_gap(monkeypatch):
    async def gone(key):
        return None

    monkeypatch.setattr(eval_storage, "get_gzip_json", gone)

    assert await eval_results.load_results(job(results_key="k")) == [{"q": "from the row"}]


async def test_an_unreadable_store_is_an_error_not_an_empty_run(monkeypatch):
    async def boom(key):
        raise RuntimeError("s3 down")

    monkeypatch.setattr(eval_storage, "get_gzip_json", boom)

    with pytest.raises(RuntimeError):
        await eval_results.load_results(job(results_key="k"))


async def test_an_archive_that_is_not_a_list_is_rejected(archive):
    archive["rows"] = {"not": "a list"}

    with pytest.raises(ValueError):
        await eval_results.load_results(job(results_key="k"))


async def test_the_cache_is_bounded(archive):
    for _ in range(eval_results._CACHE_SIZE + 5):
        await eval_results.load_results(job(results_key="k"))

    assert len(eval_results._cache) == eval_results._CACHE_SIZE


async def test_archiving_writes_the_compacted_file_and_returns_its_key(monkeypatch):
    written = {}

    async def put(key, value, metadata=None):
        written.update(key=key, value=value, metadata=metadata)

    monkeypatch.setattr(eval_storage, "put_gzip_json", put)

    key = await eval_results.archive_results("p/", [{"a": 1}], {"user_id": "u"})

    assert key == "p/results.json.gz" == written["key"]
    assert written["value"] == [{"a": 1}] and written["metadata"] == {"user_id": "u"}



async def test_an_attempt_gets_its_own_archive_name(monkeypatch):
    written = []

    async def put(key, rows, metadata=None):
        written.append(key)

    monkeypatch.setattr(eval_results.eval_storage, "put_gzip_json", put)
    a = await eval_results.archive_results("p/", [], {}, attempt="one")
    b = await eval_results.archive_results("p/", [], {}, attempt="two")

    assert a != b and a.endswith("results-one.json.gz") and written == [a, b]
