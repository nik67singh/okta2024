# Agent Tests — Okta One Orchestrator Agent

Two layers of testing live in `backend/agent/`:

| Layer | Where | Needs | Runs in CI |
|---|---|---|---|
| Unit tests | `tests/unit/` | Nothing external — all services mocked | Not yet — the `pytest` step in `.github/workflows/agent.yml` is disabled |
| Flow / smoke evals | `evals/` | Local `langgraph dev` server, Okta login, VPN | No — run locally |

---

## Unit tests

Fast (~10s), deterministic, no network or AWS credentials. They test node logic,
routing rules, HITL payloads, PII redaction, auth/SSRF guards and utilities in
isolation.

```bash
cd backend/agent
python3 -m pytest tests/unit -q
```

`tests/unit/conftest.py` provides what the app normally gets at startup
(`IDGW_BASE_URL`, the EMF metric namespace) and stubs DNS resolution, so the
suite passes without a `.env`.

### Optional dependencies

- **spaCy model** — `test_pii.py` skips itself when `en_core_web_md` is not
  installed. Install it to run the PII tests:
  `uv pip install en_core_web_md==3.8.0` (or set `SPACY_MODEL_PATH`).
- **Live classifier tier** — 17 tests in `test_followup_resolution.py` grade the
  real follow-up classifier. They skip unless `RUN_LIVE_FOLLOWUP=1` and AWS
  credentials are available.

### Adding unit tests

- Put them in `tests/unit/test_<module>.py`.
- Mock every external dependency (`ServiceContainer`, MCP loaders, AWS clients,
  DB, LLMs). A unit test must never make a network call.
- When you change behaviour a test asserts on, update the test in the same PR.
  CI does not run them yet, so run the suite locally before pushing.

---

## Flow and smoke evals (local, against a running server)

These exercise the real graph end to end, including multi-turn HITL flows, so
they need the full local stack.

### 1. Environment

All runtime and eval settings live in a single gitignored `backend/agent/.env`:

```bash
cp backend/agent/env.sample backend/agent/.env
```

Fill in AWS, database, LangSmith and Okta values (see `env.sample` for the full
list). You also need the VPN for RDS and internal endpoints.

### 2. Start the dev server

```bash
cd backend/agent
langgraph dev --no-browser     # serves http://localhost:2024
```

Override the URL with `LANGGRAPH_DEV_URL` if needed.

### 3. Run evals (second terminal, from `backend/agent/`)

| Command | What it does |
|---|---|
| `make eval-smoke` | Single-turn smoke test (`evals/smoke.py`) |
| `make eval-flows` | Graph-path regression suite (`evals/run_flows.py`) — ~51 scenarios, ~50 min |
| `python3 -m evals.run_flows --filter hitl_combinations` | Run a subset by category or name |
| `make chat` / `make chat-stream` | Interactive multi-turn chat, including HITL prompts |

`run_flows` notes:

- Auth uses the cached Okta token (`.okta_token_cache.json`), refreshing silently
  or opening a browser login when needed. `--login` forces a fresh login.
- `hitl_combinations` scenarios call real ServiceNow / People Ops MCP servers and
  need a fresh `TEST_REF_ID`; the runner offers to refresh it. Use
  `--skip-ref-refresh` to keep the value in `.env`.
- Set `EVAL_JUDGE_MODEL` to enable LLM-judge assertions; otherwise they WARN.
- Run one suite at a time — parallel runs against one dev server slow every turn
  to a crawl.

See `evals/README.md` for LangSmith-dataset quality evals (`run_local.py`).
