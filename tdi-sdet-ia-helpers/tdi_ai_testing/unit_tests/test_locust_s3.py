"""Offline coverage for shared config/query S3 isolation and default behavior."""

import io
import json
from unittest.mock import Mock

from botocore.exceptions import ClientError
import pytest
import yaml

from tdi_ai_testing.locust import s3


STORES = [
    (s3.load_config, s3.fetch_config, s3.save_config, s3.S3_CONFIG_KEY,
     {"test_mode": "rps"}, {"test_mode": "stress"}, yaml.safe_dump, yaml.safe_load),
    (s3.load_queries, s3.fetch_queries, s3.save_queries, s3.S3_QUERIES_KEY,
     [{"query": "local"}], [{"query": "shared"}], json.dumps, json.loads),
]


@pytest.fixture(autouse=True)
def s3_client(monkeypatch):
    monkeypatch.delenv("TDI_LOCUST_LOCAL_CONFIG_ONLY", raising=False)
    client = Mock()
    factory = Mock(return_value=client)
    monkeypatch.setattr(s3, "_client", factory)
    # Defense in depth: even a newly introduced Session path must remain offline.
    monkeypatch.setattr(s3.boto3, "Session", Mock(side_effect=AssertionError("AWS is forbidden")))
    return client, factory


@pytest.mark.parametrize("load,fetch,save,key,local,remote,dumps,loads", STORES)
@pytest.mark.parametrize("force_sync", [False, True])
def test_local_only_loads_local_without_overrides_seeds_or_force_sync(
        monkeypatch, s3_client, load, fetch, save, key, local, remote, dumps, loads, force_sync):
    monkeypatch.setenv("TDI_LOCUST_LOCAL_CONFIG_ONLY", "1")
    client, factory = s3_client
    client.get_object.return_value = {"Body": io.BytesIO(dumps(remote).encode())}
    assert load("fixture-bucket", local, force_sync=force_sync) is local
    factory.assert_not_called()
    client.get_object.assert_not_called()
    client.put_object.assert_not_called()


@pytest.mark.parametrize("load,fetch,save,key,local,remote,dumps,loads", STORES)
def test_local_only_blocks_direct_probes_and_saves(
        monkeypatch, s3_client, load, fetch, save, key, local, remote, dumps, loads):
    monkeypatch.setenv("TDI_LOCUST_LOCAL_CONFIG_ONLY", "1")
    with pytest.raises(FileNotFoundError, match="TDI_LOCUST_LOCAL_CONFIG_ONLY=1"):
        fetch("fixture-bucket", region="offline-region")
    save("fixture-bucket", local, region="offline-region")
    s3_client[1].assert_not_called()


@pytest.mark.parametrize("value", [None, "", "0", "false"])
def test_switch_is_default_off_and_requires_explicit_one(monkeypatch, value):
    if value is not None:
        monkeypatch.setenv("TDI_LOCUST_LOCAL_CONFIG_ONLY", value)
    assert s3.local_config_only() is False


@pytest.mark.parametrize("load,fetch,save,key,local,remote,dumps,loads", STORES)
def test_default_load_prefers_shared_s3_data(
        s3_client, load, fetch, save, key, local, remote, dumps, loads):
    client, _ = s3_client
    client.get_object.return_value = {"Body": io.BytesIO(dumps(remote).encode())}
    assert load("fixture-bucket", local) == remote
    client.get_object.assert_called_once_with(Bucket="fixture-bucket", Key=key)
    client.put_object.assert_not_called()


@pytest.mark.parametrize("load,fetch,save,key,local,remote,dumps,loads", STORES)
def test_default_missing_data_seeds_from_local(
        s3_client, load, fetch, save, key, local, remote, dumps, loads):
    client, _ = s3_client
    client.get_object.side_effect = ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
    assert load("fixture-bucket", local) is local
    saved = client.put_object.call_args.kwargs
    assert saved["Bucket"] == "fixture-bucket" and saved["Key"] == key
    assert loads(saved["Body"]) == local


@pytest.mark.parametrize("load,fetch,save,key,local,remote,dumps,loads", STORES)
def test_default_force_sync_and_direct_save_still_write(
        s3_client, load, fetch, save, key, local, remote, dumps, loads):
    client, _ = s3_client
    assert load("fixture-bucket", local, force_sync=True) is local
    save("fixture-bucket", remote)
    assert client.put_object.call_count == 2
    assert loads(client.put_object.call_args.kwargs["Body"]) == remote
    client.get_object.assert_not_called()


@pytest.mark.parametrize("load,fetch,save,key,local,remote,dumps,loads", STORES)
def test_default_read_error_falls_back_without_seeding(
        s3_client, load, fetch, save, key, local, remote, dumps, loads):
    client, _ = s3_client
    client.get_object.side_effect = ClientError({"Error": {"Code": "AccessDenied"}}, "GetObject")
    assert load("fixture-bucket", local) is local
    client.put_object.assert_not_called()
    with pytest.raises(ClientError):
        fetch("fixture-bucket")


@pytest.mark.parametrize("load,fetch,save,key,local,remote,dumps,loads", STORES)
def test_no_bucket_keeps_local_behavior(
        s3_client, load, fetch, save, key, local, remote, dumps, loads):
    assert load("", local) is local
    s3_client[1].assert_not_called()
