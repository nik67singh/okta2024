"""The S3 helpers for eval results (BTGAI-3366), against a fake client."""
import gzip
import json

import pytest
from botocore.exceptions import ClientError

import config
import eval_storage


def _error(code):
    return ClientError({"Error": {"Code": code, "Message": code}}, "op")


class FakeS3:
    def __init__(self):
        self.objects = {}
        self.puts = []
        self.fail_with = None

    def put_object(self, **kw):
        self.puts.append(kw)
        if self.fail_with:
            raise _error(self.fail_with)
        if kw.get("IfNoneMatch") == "*" and kw["Key"] in self.objects:
            raise _error("PreconditionFailed")
        self.objects[kw["Key"]] = kw["Body"]

    def get_object(self, Bucket, Key):
        if self.fail_with:
            raise _error(self.fail_with)
        if Key not in self.objects:
            raise _error("NoSuchKey")

        class _Body:
            def __init__(self, data):
                self._d = data

            def read(self):
                return self._d

        return {"Body": _Body(self.objects[Key])}


@pytest.fixture
def s3(monkeypatch):
    fake = FakeS3()
    monkeypatch.setattr(eval_storage, "_client", fake)
    monkeypatch.setattr(config, "EVAL_BUCKET", "bucket")
    monkeypatch.setattr(config, "EVAL_S3_PREFIX", "eval-answers")
    return fake


def test_keys_are_laid_out_by_dataset_user_and_run():
    prefix = eval_storage.run_prefix("ds-1", "user-9", "run-3")

    assert prefix == "eval-answers/ds-1/user-9/run-3/"
    assert eval_storage.answer_key(prefix, 7) == "eval-answers/ds-1/user-9/run-3/a/000007.json"
    assert eval_storage.result_key(prefix, 7) == "eval-answers/ds-1/user-9/run-3/r/000007.json"
    assert eval_storage.results_archive_key(prefix).endswith("/run-3/results.json.gz")


@pytest.mark.parametrize("hostile", ["../../other", "a/b", "a\\b", "..", "", "a b\n"])
def test_an_outside_value_cannot_climb_or_split_the_key(hostile):
    prefix = eval_storage.run_prefix(hostile, hostile, "run")

    # prefix / dataset / user / run, and nothing an outside value supplied can add a level or climb one.
    segments = prefix.rstrip("/").split("/")
    assert len(segments) == 4 and segments[0] == "eval-answers" and segments[3] == "run"
    assert all(segment not in ("", ".", "..") for segment in segments)


async def test_put_if_absent_writes_once(s3):
    assert await eval_storage.put_json_if_absent("k", {"n": 1}) is True
    assert await eval_storage.put_json_if_absent("k", {"n": 2}) is False

    assert json.loads(s3.objects["k"]) == {"n": 1}
    assert all(p["IfNoneMatch"] == "*" for p in s3.puts)


async def test_a_plain_put_overwrites_and_is_not_conditional(s3):
    await eval_storage.put_json("k", {"n": 1})
    await eval_storage.put_json("k", {"n": 2})

    assert json.loads(s3.objects["k"]) == {"n": 2}
    assert all("IfNoneMatch" not in p for p in s3.puts)


async def test_an_unconditional_write_never_treats_a_conflict_as_success(s3):
    # Only a write-if-absent may read "already there" as fine; a plain write that hits one failed.
    s3.fail_with = "PreconditionFailed"

    with pytest.raises(ClientError):
        await eval_storage.put_json("k", {})


async def test_a_conditional_write_that_fails_for_another_reason_still_raises(s3):
    s3.fail_with = "AccessDenied"

    with pytest.raises(ClientError):
        await eval_storage.put_json_if_absent("k", {})


async def test_a_missing_object_reads_as_none_and_other_errors_are_not_hidden(s3):
    assert await eval_storage.get_json("nope") is None

    s3.fail_with = "InternalError"
    with pytest.raises(ClientError):
        await eval_storage.get_json("nope")


async def test_gzip_round_trip(s3):
    await eval_storage.put_gzip_json("k", [{"a": 1}])

    assert json.loads(gzip.decompress(s3.objects["k"])) == [{"a": 1}]
    assert await eval_storage.get_gzip_json("k") == [{"a": 1}]


async def test_metadata_carries_user_details_and_drops_what_s3_cannot_hold(s3):
    await eval_storage.put_json(
        "k", {}, {"user_id": "u1", "user_email": "a@x.com", "user_name": "José", "eval_id": "e"}
    )

    sent = s3.puts[0]["Metadata"]
    assert sent["user_id"] == "u1" and sent["user_email"] == "a@x.com"
    assert "user_name" not in sent  # non-ASCII is dropped rather than failing the write
