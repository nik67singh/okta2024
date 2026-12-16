# Chat E2E Fixtures

Put Gemini-generated chat JSON fixtures for Playwright tests in this folder.

Current filename used by tests:

```text
chat-mock.json
```

Expected message format:

```json
[
  {
    "id": "test-human-001",
    "type": "human",
    "content": "Can you help me check why the Salesforce connector is not syncing users?"
  },
  {
    "id": "test-ai-002",
    "type": "ai",
    "content": "Yes. Start by checking connector health, recent sync errors, and integration permissions."
  },
  {
    "id": "test-tool-003",
    "type": "tool",
    "content": "Connector health check completed. Status: degraded."
  }
]
```

Keep large scale/performance data generated in test helpers. Use JSON here for realistic regression payloads and mocked BFF/LangGraph responses.

The virtualization perf harness imports `chat-mock.json`, repeats it to 1000 messages, and varies row length in code. Keep the fixture itself human-sized and readable.
