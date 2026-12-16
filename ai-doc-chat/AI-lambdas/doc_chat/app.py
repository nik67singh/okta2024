import os
import json
import logging
import sys

# Add the parent directory to the sys.path to find local modules
current_dir = os.path.dirname(os.path.abspath(''))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.append(parent_dir)
if current_dir not in sys.path:
    sys.path.append(current_dir)

from src.doc_chat_rerank import DocChatRerank
# Example usage in any file:
from src.utils.logger_util import LoggerUtil

# Get a logger for the current module
logger = LoggerUtil.get_logger('LamdaLogger', level=logging.INFO, console_output=True)

is_local = os.getenv("IS_LOCAL", "false").lower() == "true"

if is_local:
    import dotenv

    dotenv.load_dotenv(override=True)


def lambda_handler(event, context=None):
    """AWS Lambda handler function."""
    try:
        docChat = DocChatRerank(event, is_local=is_local)
        response = docChat.process_request()

        logger.info("Request processed successfully.")
        return {
            "statusCode": 200,
            "body": json.dumps(response)
        }
    except Exception as e:
        logger.error(f"Error in lambda handler: {str(e)}", exc_info=True)
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)})
        }