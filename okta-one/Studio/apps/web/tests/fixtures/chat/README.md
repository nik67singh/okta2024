# Chat Test Fixtures

Store static chat JSON fixtures here when tests need stable chat payloads.

Use JSON fixtures for realistic regression data or examples copied from mocked BFF/LangGraph responses. Prefer generated data inside test helpers for pure scale data, unless the generated data should be based on a realistic fixture.

Current chat E2E/performance coverage uses `e2e/chat-mock.json` as the realistic seed payload and expands it in the test harness for long-thread virtualization checks.
