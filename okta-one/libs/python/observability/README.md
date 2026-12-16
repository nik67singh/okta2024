# observability

Shared structured logging (via [structlog](https://www.structlog.org/)) and CloudWatch Embedded Metric Format (EMF) utilities for Okta One Python services.

## Features

- **Structured JSON logging** — single-line JSON to stdout enriched with deployment metadata and request context
- **DiagnosticBufferHandler** — silently captures DEBUG records, flushes them to stdout when an ERROR arrives
- **Request / skill context** — ContextVar-based fields that propagate through asyncio/await
- **CloudWatch EMF metrics** — emit metrics as structured JSON logs; CloudWatch auto-extracts them as custom metrics
- **Dev mode** — coloured console output when `log_json=False`

## Installation (monorepo local path)

**API** (`api/pyproject.toml`):
```toml
dependencies = [
    "observability @ file:../libs/python/observability",
]
```

**Agent** (`backend/agent/requirements.txt`):
```
observability @ file:../../libs/python/observability
```

## Quick start

```python
from observability import configure_logging, set_request_context, emit_metric
import structlog

configure_logging(service_name="my-service", environment="dev")

logger = structlog.get_logger(__name__)
logger.info("Service started")

set_request_context(user_id="u123", session_id="s456")
logger.info("Processing request", action="search")

emit_metric("RequestLatency", 42.5, unit="Milliseconds", dimensions={"method": "GET"})
```

## Client and traffic tags

Every log line carries two tags so logs can be split by who sent a request and
what kind of traffic it is:

| Field | Meaning | Allowed values | Default |
| --- | --- | --- | --- |
| `client` | Which interface sent the request | `okta-one-web`, `studio-web`, `studio-api`, `okta-one-cli`, `okta-one-mcp`, `slack`, `unknown` | `unknown` |
| `traffic_type` | What kind of traffic it is | `organic`, `eval_runs`, `organic_testers` | `organic` |

- Clients send them as the `X-Okta-One-Client` and `X-Okta-One-Traffic` headers
  (`CLIENT_HEADER`, `TRAFFIC_HEADER`). The registry and `normalize_client()` /
  `normalize_traffic()` live in `observability.client_context`.
- Slack is tagged inside the BFF (`CLIENT_SLACK`): it receives events over Slack
  Socket Mode, not HTTP, so it does not send the `X-Okta-One-Client` header. It
  is always `traffic_type=organic`.
- Bind them with `set_request_context(client=..., traffic_type=...)` or
  `bind_context(...)`. `ensure_request_context(state)` re-binds them from graph
  state like the other request keys.
- A logging processor runs on every line (including foreign stdlib records). A
  missing value becomes the default, and a value outside the registry is
  replaced by the default, so the raw value is never logged and the fields are
  always present with a valid value.
- The tags are advisory log labels only. Never use them for authorization, rate
  limiting or billing, because a caller can set any allowed value.
- `channel` is unchanged. It is the auth mechanism (web / bearer / slack), not
  the client.
