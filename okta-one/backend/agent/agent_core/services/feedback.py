"""
Feedback Service - Record user feedback on agent responses.

Responsibilities:
  - Accept thumbs up/down and optional comment from user
  - Store feedback with session_id, skill_name, question, answer for traceability
  - Send to LangSmith as a run score (links feedback to the LangSmith trace)
  - Store in DynamoDB for internal analytics

Data classification: Okta Restricted — Okta Data Classification and Handling
Standard. The feedback record carries a free-text ``comment`` linked to
session_id/run_id identifiers that tie back to the conversation. Because the
conversation content it is derived from is Restricted (potential PII), the
feedback record is classified consistently as Restricted — not Internal.

Called by: API layer (not the graph) - user submits feedback after receiving a response.
"""
import os
import uuid
from observability import get_logger, emit_metric
import asyncio
from typing import Optional
from enum import Enum

import boto3

from agent_core.core.errors import ErrorCode, error_log_fields

logger = get_logger(__name__)


class FeedbackRating(str, Enum):
    POSITIVE = "positive"
    NEGATIVE = "negative"


class FeedbackService:
    """DynamoDB-backed feedback storage with LangSmith run scoring."""

    def __init__(self, region_name: Optional[str] = None):
        self.region_name = region_name or os.getenv("AWS_REGION", "us-west-2")
        self._dynamodb = None  # lazy-init on first use
        self._langsmith_client = None
        logger.info(f"FeedbackService initialized (region={self.region_name})")

    @property
    def dynamodb(self):
        """Lazy-init DynamoDB resource; avoids eager boto3 client creation on cold-start."""
        if self._dynamodb is None:
            self._dynamodb = boto3.resource("dynamodb", region_name=self.region_name)
        return self._dynamodb

    @property
    def langsmith_client(self):
        """Lazy-init LangSmith client for run scoring (uses self-hosted endpoint)."""
        if self._langsmith_client is None:
            try:
                from langsmith import Client

                langsmith_endpoint = os.getenv("LANGSMITH_ENDPOINT") or os.getenv("LANGCHAIN_ENDPOINT")
                if langsmith_endpoint:
                    self._langsmith_client = Client(api_url=langsmith_endpoint)
                else:
                    self._langsmith_client = Client()
            except Exception as e:
                logger.warning(f"Could not init LangSmith client for feedback: {e}")
        return self._langsmith_client

    async def record_feedback(
        self,
        session_id: str,
        run_id: str,
        rating: FeedbackRating,
        comment: Optional[str] = None,
        skill_name: Optional[str] = None,
    ) -> None:
        """
        Record user feedback for a response.
        Links to the LangSmith trace via run_id for observability.
        """
        helpful = rating == FeedbackRating.POSITIVE
        logger.info("User feedback received",
                    event_type="user_feedback",
                    helpful=helpful,
                    session_id=session_id,
                    skill_name=skill_name,
                    has_comment=bool(comment))
        emit_metric("UserFeedback", 1, unit="Count",
                    dimensions={"helpful": str(helpful).lower(), "skill_name": skill_name or "unknown"})

        # 1) Score on LangSmith
        try:
            if self.langsmith_client and run_id:
                score = 1.0 if rating == FeedbackRating.POSITIVE else 0.0
                await asyncio.to_thread(
                    self.langsmith_client.create_feedback,
                    run_id,
                    key="user_rating",
                    score=score,
                    comment=comment,
                )
                logger.info(f"LangSmith feedback recorded for run {run_id}")
        except Exception as e:
            logger.warning(f"Failed to send feedback to LangSmith: {e}")

        # 2) Store in DynamoDB
        try:
            table_name = os.getenv("dynamoDb_feedback_name", "feedback")
            table = self.dynamodb.Table(table_name)
            feedback_id = str(uuid.uuid4())

            item = {
                "id": feedback_id,
                "session_id": session_id,
                "run_id": run_id,
                "rating": rating.value,
            }
            if comment:
                item["comment"] = comment
            if skill_name:
                item["skill_name"] = skill_name

            await asyncio.to_thread(table.put_item, Item=item)
            logger.info(f"Feedback stored in DynamoDB: {feedback_id}")
        except Exception as e:
            logger.exception("Failed to store feedback in DynamoDB", **error_log_fields(e, default_code=ErrorCode.FEEDBACK_SUBMIT_FAILED))
