import asyncio
import json
import os
from functools import lru_cache
from tempfile import TemporaryFile
from typing import Literal, Callable, Any
from zipfile import ZipFile

from okta.tdi.external.common.aws.client import aws_client
from okta.tdi.external.common.utils import safe_len, check_true, check_false


@lru_cache(maxsize=1)
def s3():
    return aws_client("s3")


def bucket_and_key(s3_url: str) -> tuple[str, str]:
    check_true(s3_url.startswith("s3://"), f"Invalid S3 URL: {s3_url}")
    parts = s3_url[5:].split("/", 1)
    bucket = parts[0]
    key = parts[1] if len(parts) > 1 else ""
    return bucket, key


def s3_iterator(bucket: str, prefix: str = "",
                output: Literal["url", "key", "relative", "file"] = "relative",
                predicate: Callable[[str], bool] = None):
    """
    From boto3 docs: for directory buckets, only prefixes that end in a delimiter ( /) are supported.
    """
    paginator = s3().get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for it in page.get("Contents", []):
            key = it["Key"]
            if predicate is not None and not predicate(key):
                continue
            if output == "url":
                yield f"s3://{bucket}/{key}"
            elif output == "key":
                yield key
            elif output == "relative":
                if safe_len(prefix) == 0 or key == prefix:
                    yield key
                else:
                    offset = len(prefix) if prefix.endswith("/") else len(prefix) + 1
                    yield key[offset:]
            elif output == "file":
                yield key.split("/")[-1]
            else:
                raise ValueError(f"Invalid output type: {output}")


async def async_s3_list(bucket: str, prefix: str = "",
                        output: Literal["url", "key", "relative", "file"] = "relative",
                        predicate: Callable[[str], bool] = None) -> list[str]:
    return await asyncio.to_thread(lambda: list(s3_iterator(
        bucket=bucket,
        prefix=prefix,
        output=output,
        predicate=predicate
    )))


def s3_text(bucket: str, key: str) -> str:
    streaming_body = None
    try:
        # get_object is a blocking call
        streaming_body = s3().get_object(Bucket=bucket, Key=key).get("Body", None)
        return streaming_body.read().decode("utf-8")
    finally:
        if streaming_body is not None:
            streaming_body.close()


async def async_s3_text(bucket: str, key: str) -> str:
    return await asyncio.to_thread(s3_text, bucket, key)


def s3_text_lines(bucket: str, key: str) -> list[str]:
    streaming_body = None
    try:
        # get_object is a blocking call
        streaming_body = s3().get_object(Bucket=bucket, Key=key).get("Body", None)
        return [line.decode("utf-8").strip() for line in streaming_body.readlines()]
    finally:
        if streaming_body is not None:
            streaming_body.close()


async def async_s3_text_lines(bucket: str, key: str) -> list[str]:
    return await asyncio.to_thread(s3_text_lines, bucket, key)


def s3_json(bucket: str, key: str) -> dict[str, Any]:
    return json.loads(s3_text(bucket, key))


async def async_s3_json(bucket: str, key: str) -> dict[str, Any]:
    text = await async_s3_text(bucket, key)
    return json.loads(text)


def s3_json_upload(bucket: str, key: str, data: dict[str, Any]):
    s3().put_object(Bucket=bucket, Key=key, Body=json.dumps(data).encode("utf-8"))


async def async_s3_json_upload(bucket: str, key: str, data: dict[str, Any]):
    return await asyncio.to_thread(s3_json_upload, bucket, key, data)


def s3_download_folder(path: str, bucket: str, prefix: str = "", predicate: Callable[[str], bool] = None):
    """
    Downloads a single object or all objects in the specified S3 location that satisfy the given predicate function to the given local path.
    E.g. if path is "./data", bucket is "my-bucket", prefix is "folder/" and S3 object is my_file.txt, the file will be downloaded to "./data/my_file.txt"
    """
    check_false(os.path.isfile(path), f"Cannot download S3 folder to a file: {path}")
    for s3_path in s3_iterator(bucket=bucket, prefix=prefix, output="relative", predicate=predicate):
        file_path = os.path.join(path, s3_path)
        s3_key = os.path.join(prefix, s3_path) if safe_len(prefix) > 0 else s3_path
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        s3().download_file(Bucket=bucket, Key=s3_key, Filename=file_path)


def s3_zip_upload(path: str, bucket: str, key: str, predicate: Callable[[str], bool] = None):
    """
    Zips the given local folder and uploads it to the specified S3 location.
    E.g. if path is "./data", bucket is "my-bucket" and key is "folder.zip", the contents of "./data" will be zipped and uploaded to "s3://my-bucket/folder.zip"
    """
    check_true(os.path.exists(path), f"File or folder does not exist: {path}")
    with TemporaryFile() as stream:
        with ZipFile(stream, "w") as zstream:
            if os.path.isfile(path):
                zstream.write(path, os.path.basename(path))
            else:
                for root, _, files in os.walk(path):
                    for file in files:
                        file_path = os.path.join(root, file)
                        if predicate is None or predicate(file_path):
                            zstream.write(file_path, os.path.relpath(file_path, path))
        stream.seek(0)
        s3().upload_fileobj(stream, Bucket=bucket, Key=key)


def s3_download_unzip(path: str, bucket: str, key: str):
    """
    Downloads the specified zipped object from S3, unzips it and saves the contents to the given local path.
    E.g. if path is "./data", bucket is "my-bucket" and key is "folder.zip",
    the file "s3://my-bucket/folder.zip" will be downloaded, unzipped and its contents will be saved to "./data"
    """
    check_false(os.path.isfile(path), f"Cannot unzip S3 object to a file: {path}")
    with TemporaryFile() as stream:
        s3().download_fileobj(Bucket=bucket, Key=key, Fileobj=stream)
        stream.seek(0)
        with ZipFile(stream) as zstream:
            zstream.extractall(path)
