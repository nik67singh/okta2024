"""
DynamoDB Feedback Service

Handles feedback-related operations in DynamoDB.
Stores feedback IDs for tracking user feedback on agent responses.
"""
import boto3
import os
import random
import string
import logging
import asyncio
from typing import Optional

logger = logging.getLogger(__name__)


class FeedbackService:
    """
    Service for DynamoDB feedback operations.

    Keeps feedback functionality separate from RDS configuration data.
    """

    def __init__(self, boto_client: object = None, region_name: Optional[str] = None):
        """
        Initialize DynamoDB connection for feedback operations.

        Args:
            boto_client: Boto3 client (optional, creates new if not provided)
            region_name: AWS region (defaults to AWS_REGION env var or us-west-2)
        """
        if not boto_client:
            # Get region from environment or default to us-west-2
            self.region_name = region_name or os.environ.get('AWS_REGION', 'us-west-2')
            self.dynamodb = boto3.resource('dynamodb', region_name=self.region_name)
            logger.info(f"FeedbackService initialized for region: {self.region_name}")
        else:
            self.dynamodb = boto_client.resource('dynamodb')
            logger.info("FeedbackService initialized with provided boto_client")

    def get_dynamodb_table(self, table_name: str):
        """
        Get DynamoDB table reference.

        Args:
            table_name: Name of the DynamoDB table

        Returns:
            DynamoDB Table resource
        """
        return self.dynamodb.Table(table_name)

    async def store_feedback_id(self, query_id: str, result_id: str) -> str:
        """
        Store feedback ID in DynamoDB (async).

        Generates a unique feedback ID and stores the mapping between
        query_id and result_id for later feedback tracking.

        Args:
            query_id: Unique identifier for the query
            result_id: Unique identifier for the result/response

        Returns:
            str: Generated feedback ID (21 characters)
        """
        try:
            # Generate random feedback ID
            feedback_id = ''.join(random.choices(string.ascii_letters + string.digits, k=21))

            # Get table name from environment
            table_name = os.environ.get('dynamoDb_feedback_name')
            if not table_name:
                logger.warning("dynamoDb_feedback_name not set in environment, using default: 'feedback'")
                table_name = 'feedback'

            table = self.get_dynamodb_table(table_name)

            # Store feedback item (run in thread to avoid blocking)
            def _put_item():
                table.put_item(
                    Item={
                        "id": feedback_id,
                        "query_id": query_id,
                        "result_id": result_id
                    }
                )

            await asyncio.to_thread(_put_item)

            logger.info(f"Stored feedback_id: {feedback_id} for query_id: {query_id}")
            return feedback_id

        except Exception as e:
            logger.error(f"Failed to store feedback_id: {e}")
            # Return a placeholder feedback_id on error to avoid breaking the flow
            return "error-feedback-id"
