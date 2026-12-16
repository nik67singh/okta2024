"""
Thread conversation test case.

Creates a thread, sends a single user message, and validates the response.
This is a pytest-based async test using langgraph_sdk.
"""

import logging
import os
import time
from pathlib import Path

import pytest
from dotenv import load_dotenv
from langgraph_sdk import get_client
from tdi_ai_testing.utils.report_publisher import publish_named_json_report


# Load environment from config/.env relative to repository root
# override=False means shell env vars take precedence over .env file
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
ENV_FILE = PROJECT_ROOT / "config" / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=False)

DEPLOYMENT_API_URL = (
    "http://ad48b0b4dedce433bab0acc792c52384-fe1a880b5b6ae70d.elb.us-west-2.amazonaws.com/"
    "lgp/okta-react-agent-v3-bcb3a95891495fc9a4716ab2dcc0145d"
)


@pytest.mark.asyncio
async def test_new_thread_single_question():
    # Pass API key via headers for authentication
    from tdi_ai_testing.auth import get_auth_headers

    auth_headers = get_auth_headers(endpoint=DEPLOYMENT_API_URL)
    if auth_headers:
        client = get_client(url=DEPLOYMENT_API_URL, headers=auth_headers)
    else:
        api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
        client = get_client(url=DEPLOYMENT_API_URL, api_key=api_key)

    # 1. Create new thread
    thread = await client.threads.create()
    logging.info("Thread creation response: %s", thread)
    assert "thread_id" in thread, "Thread creation failed: 'thread_id' not found"
    logging.info("Thread created with ID: %s", thread["thread_id"])
    logging.info("===============================Step 1===================================")

    input_message = {
        "messages": [
            {
                "type": "user",
                "content": [
                    {
                        "text": "How to request new Okta Service Account For Test Automation User?",
                        "type": "text",
                    }
                ],
            }
        ]
    }

    config = {
        "configurable": {
            "agent_id": "270a41cc-9d83-4836-b3aa-643ce9a03d36",
        },
        "assistant_id": "react_agent",
    }

    logging.info("Sending Input Message to Agent: %s", input_message)
    logging.info("Sending Config to Agent: %s", config)

    try:
        response = await client.runs.wait(
            thread["thread_id"],
            "react_agent",
            input=input_message,
            config=config,
        )
        final_message = response["messages"][-1]["content"]
        logging.info("Agent: %s", final_message)

        publish_named_json_report(
            "thread_conversation_report.json",
            {
                "source": "thread_conversation",
                "test": "test_new_thread_single_question",
                "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "thread_id": thread["thread_id"],
                "agent_id": config["configurable"]["agent_id"],
                "assistant_id": config["assistant_id"],
                "request": input_message,
                "response": response,
            },
            category="thread-tests",
        )

        assert "Lighthouse Portal" in final_message  # Example assertion
    except Exception as exc:
        logging.error("Error during agent run: %s", exc)
        import traceback

        traceback.print_exc()
        raise
