import json
import logging

# Configure logger
logger = logging.getLogger()
logger.setLevel(logging.INFO)


def lambda_handler(event, _) -> dict:
    """
    Simple feedback receiver - just validates and logs feedback from Salesforce.
    All feedback data is now stored in Salesforce, so no DynamoDB or Kendra calls needed.
    """
    try:
        body = json.loads(event["body"])

        # Set default source if not provided
        if "source" not in body["payload"]:
            body["payload"]["source"] = "csm"

        # Determine feedback type
        feedback_vote = body["payload"].get("vote", False)
        relevance_value = "RELEVANT" if feedback_vote else "NOT_RELEVANT"

        # Log feedback for monitoring/analytics
        logger.info(
            f"Feedback received - "
            f"feedback_id: {body['payload'].get('feedback_id')}, "
            f"vote: {relevance_value}, "
            f"source: {body['payload']['source']}, "
            f"raw_vote: {feedback_vote}"
        )

        return {
            'statusCode': 200,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({"feedbackRecorded": relevance_value})
        }
    except Exception as e:
        # Even if parsing fails, return success so Salesforce UI doesn't break
        logger.error(
            f"Error processing feedback: {str(e)}",
            extra={
                "error_type": type(e).__name__,
                "error_message": str(e)
            },
            exc_info=True
        )
        return {
            'statusCode': 200,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({
                "feedbackRecorded": "true",
                "message": "Feedback received"
            })
        }
