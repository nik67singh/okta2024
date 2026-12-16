"""SQS queue operations for KB ingestion orchestration."""

import json
from typing import List, Optional
from config import logger, sqs, SQS_QUEUE_URL, MAX_SQS_RECEIVE_COUNT
from models import SQSMessage


def send_to_sqs(messages: List[SQSMessage]) -> None:
    """Send multiple datasource ingestion tasks to SQS queue."""
    if not messages:
        logger.info("No messages to send to SQS")
        return

    logger.info(f"Sending {len(messages)} messages to SQS: {SQS_QUEUE_URL}")

    for msg in messages:
        try:
            response = sqs.send_message(
                QueueUrl=SQS_QUEUE_URL,
                MessageBody=json.dumps(msg.to_dict())
            )
            logger.debug(f"Sent message: KB={msg.kb_id}, DS={msg.data_source_id}, MessageId={response.get('MessageId')}")
        except Exception as e:
            logger.error(f"Failed to send message for DS {msg.data_source_id}: {e}")
            raise

    logger.info(f"Successfully sent {len(messages)} messages to SQS")


def receive_from_sqs() -> Optional[SQSMessage]:
    """
    Receive next datasource ingestion task from SQS queue.

    Returns:
        SQSMessage if available, None if queue is empty
    """
    try:
        response = sqs.receive_message(
            QueueUrl=SQS_QUEUE_URL,
            MaxNumberOfMessages=1,
            WaitTimeSeconds=0  # Short poll
        )

        messages = response.get("Messages", [])
        if not messages:
            logger.info("SQS queue is empty")
            return None

        msg = messages[0]
        body = json.loads(msg["Body"])
        receipt_handle = msg["ReceiptHandle"]

        sqs_msg = SQSMessage.from_dict(body, receipt_handle)
        logger.info(f"Received message from SQS: KB={sqs_msg.kb_id}, DS={sqs_msg.data_source_id}")
        return sqs_msg

    except Exception as e:
        logger.error(f"Error receiving message from SQS: {e}")
        raise


def delete_from_sqs(message: SQSMessage) -> None:
    """Delete message from SQS queue after successful processing."""
    if not message.receipt_handle:
        logger.warning("Cannot delete message - no receipt handle")
        return

    try:
        sqs.delete_message(
            QueueUrl=SQS_QUEUE_URL,
            ReceiptHandle=message.receipt_handle
        )
        logger.info(f"Deleted message from SQS: DS={message.data_source_id}")
    except Exception as e:
        logger.error(f"Failed to delete message from SQS: {e}")
        raise


def get_queue_status() -> dict:
    """Get SQS queue statistics."""
    try:
        response = sqs.get_queue_attributes(
            QueueUrl=SQS_QUEUE_URL,
            AttributeNames=["ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible"]
        )
        attrs = response.get("Attributes", {})
        return {
            "messages_visible": int(attrs.get("ApproximateNumberOfMessages", 0)),
            "messages_in_flight": int(attrs.get("ApproximateNumberOfMessagesNotVisible", 0))
        }
    except Exception as e:
        logger.error(f"Failed to get queue attributes: {e}")
        return {"messages_visible": 0, "messages_in_flight": 0}
