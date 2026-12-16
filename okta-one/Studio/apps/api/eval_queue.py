"""The SQS side of the eval pipeline (BTGAI-3366): small JSON messages, one per unit of work.

Two kinds of message, both carrying only ids (never a credential or a question):

* ``{"kind": "start", "eval_id": ...}``: prepare a run and send one message per question.
* ``{"kind": "question", "eval_id": ..., "index": ...}``: answer and judge one question.

Messages are sent with ``MessageGroupId = eval_id`` so SQS fair queues keep one large run from
starving a small one (``EVAL_QUEUE_FAIR``; turn it off if the queue rejects the attribute).

boto3 is synchronous, so every call runs in a worker thread.
"""
import asyncio
import json
import threading
from typing import Any, Dict, List

import boto3
from botocore.config import Config

import config
import eval_secrets
import eval_storage

_client: Any = None
_client_lock = threading.Lock()

START = "start"
QUESTION = "question"
# SendMessageBatch takes at most 10 entries.
_BATCH = 10


def _sqs():
    global _client
    with _client_lock:
        if _client is None:
            if config.EVAL_AWS_ENDPOINT_URL:
                # A local emulator takes any credentials; do not depend on an SSO login for it.
                session = boto3.session.Session(
                    aws_access_key_id="local", aws_secret_access_key="local"
                )
            else:
                session = boto3.session.Session(profile_name=config.AWS_PROFILE)
            _client = session.client(
                "sqs",
                region_name=config.AWS_REGION,
                endpoint_url=config.EVAL_AWS_ENDPOINT_URL,
                config=Config(
                    max_pool_connections=50,
                    retries={"max_attempts": 3, "mode": "standard"},
                    connect_timeout=5,
                    # A receive long-polls for up to 20 seconds.
                    read_timeout=30,
                ),
            )
        return _client


def is_enabled() -> bool:
    """Whether new runs go through the queue: the flag is on and everything it needs is set."""
    return bool(
        config.EVAL_QUEUE_ENABLED
        and config.EVAL_QUEUE_URL
        and eval_storage.is_configured()
        and eval_secrets.is_configured()
    )


def _entry(body: Dict[str, Any], entry_id: str) -> Dict[str, Any]:
    entry: Dict[str, Any] = {"Id": entry_id, "MessageBody": json.dumps(body)}
    if config.EVAL_QUEUE_FAIR:
        entry["MessageGroupId"] = str(body["eval_id"])
    return entry


def _send_batch(bodies: List[Dict[str, Any]]) -> None:
    for start in range(0, len(bodies), _BATCH):
        chunk = bodies[start : start + _BATCH]
        entries = [_entry(body, str(n)) for n, body in enumerate(chunk)]
        pending = entries
        # A batch can partly fail; retry only the failed entries, a few times.
        for _ in range(3):
            response = _sqs().send_message_batch(QueueUrl=config.EVAL_QUEUE_URL, Entries=pending)
            failed = {item["Id"] for item in response.get("Failed", [])}
            if not failed:
                break
            pending = [entry for entry in pending if entry["Id"] in failed]
        else:
            raise RuntimeError(f"SQS refused {len(pending)} eval message(s)")


async def send_start(eval_id: str) -> None:
    await asyncio.to_thread(_send_batch, [{"kind": START, "eval_id": eval_id}])


async def send_questions(eval_id: str, indexes: List[int]) -> None:
    bodies = [{"kind": QUESTION, "eval_id": eval_id, "index": index} for index in indexes]
    await asyncio.to_thread(_send_batch, bodies)


def _receive(max_messages: int) -> List[Dict[str, Any]]:
    response = _sqs().receive_message(
        QueueUrl=config.EVAL_QUEUE_URL,
        MaxNumberOfMessages=max(1, min(10, max_messages)),
        WaitTimeSeconds=20,
        VisibilityTimeout=config.EVAL_QUEUE_VISIBILITY_SECONDS,
        MessageSystemAttributeNames=["ApproximateReceiveCount", "SentTimestamp"],
    )
    return response.get("Messages", [])


async def receive(max_messages: int) -> List[Dict[str, Any]]:
    return await asyncio.to_thread(_receive, max_messages)


async def delete(receipt_handle: str) -> None:
    await asyncio.to_thread(
        _sqs().delete_message, QueueUrl=config.EVAL_QUEUE_URL, ReceiptHandle=receipt_handle
    )


async def extend(receipt_handle: str) -> None:
    """Keep a message hidden while its work is still running."""
    await asyncio.to_thread(
        _sqs().change_message_visibility,
        QueueUrl=config.EVAL_QUEUE_URL,
        ReceiptHandle=receipt_handle,
        VisibilityTimeout=config.EVAL_QUEUE_VISIBILITY_SECONDS,
    )
