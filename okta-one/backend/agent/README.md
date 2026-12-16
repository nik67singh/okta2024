# Okta One Orchestrator Agent

A multi-tenant, skill-based conversational AI agent built on [LangGraph](https://langchain-ai.github.io/langgraph/). It routes user questions to specialized skills (expense policy, password reset, knowledge base search, etc.), executes actions via MCP servers with human-in-the-loop (HITL) approval gates, and maintains strict identity propagation from end-user through to downstream APIs.

---

## Table of Contents

- [Architecture Overview](#architecture-overview)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Local Setup](#local-setup)
- [Environment Variables](#environment-variables)
- [Running Locally](#running-locally)
- [Docker Build & Run](#docker-build--run)
- [Graph Topology](#graph-topology)
- [Skill Configuration](#skill-configuration)
- [Key Concepts](#key-concepts)
- [Scripts & Utilities](#scripts--utilities)
- [Local Testing](#local-testing)
- [Interactive CLI Chat](#interactive-cli-chat)
- [Troubleshooting](#troubleshooting)

---

## Architecture Overview

The agent uses a **two-level LangGraph state machine**:

1. **Outer Graph** (8 nodes) — orchestrates the overall conversational flow (setup, routing, reasoning, post-processing).
2. **Inner Subgraph** (6 nodes) — executes a single skill end-to-end (load config → retrieve context → LLM reasoning → tool execution → collect result).

```
User Message
     │
     ▼
  ┌──────────┐
  │  setup   │  ← input guardrails, extract question, load agent config
  └────┬─────┘
       ▼
  ┌───────────┐
  │ summarize │  ← compress long history via langmem (pass-through if short)
  └────┬──────┘
       ▼
  ┌────────────────┐
  │ followup_check │  ← turn 2+: classify as followup / unrelated / smalltalk
  └───────┬────────┘
          ▼
  ┌──────────────┐
  │ intent_check │  ← 3-tier hybrid routing (embedding + LLM)
  └──────┬───────┘
         │
    ┌────┼─────────────┐
    ▼    ▼             ▼
 fast  reasoner     fallback
 path   loop       (no match)
    │    │             │
    ▼    ▼             ▼
  ┌──────────────────┐
  │ skill_execution  │  ← inner subgraph (runs in parallel for multi-skill)
  └────────┬─────────┘
           ▼
  ┌─────────────┐
  │ postprocess │  ← output guardrails, PII filtering, source extraction
  └─────────────┘
           ▼
      Final Answer
```

### LLM Models Used

| Role | Model | Purpose |
|------|-------|---------|
| Skill LLM | Claude Sonnet 4.6 (`us.anthropic.claude-sonnet-4-6`) | Main reasoning (tool calling, RAG grounding) |
| Router / Followup | Amazon Nova 2 Lite (`us.amazon.nova-2-lite-v1:0`) | Classification, small-talk |
| Reasoner | Claude Sonnet 4.6 (default, override with Opus) | Multi-skill orchestration |
| Embeddings | all-MiniLM-L6-v2 | Local CPU-based 384-dim embeddings for skill routing |
| Summarization | Amazon Nova 2 Lite (`us.amazon.nova-2-lite-v1:0`) | Conversation history compression |

---

## Project Structure

```
agent/
├── graph.py                          # Entry point — builds and exports compiled_graph
├── langgraph.json                    # LangGraph server config
├── Dockerfile                        # Container image definition
├── requirements.txt                  # Python dependencies
├── .env                              # Environment variables (not committed)
│
├── agent_core/                       # Main application package
│   ├── core/                         # Infrastructure & configuration
│   │   ├── config.py                 # Env var loading → config dict
│   │   ├── container.py              # Dependency injection (ServiceContainer)
│   │   ├── database.py               # PostgreSQL connection + LRU cache
│   │   ├── embeddings.py             # Sentence-transformer embedding service
│   │   ├── guardrails.py             # AWS Bedrock Guardrails wrapper
│   │   ├── llm.py                    # LLM factory (Bedrock / OpenAI routing)
│   │   ├── logging_config.py         # Structured JSON logging + ContextVar propagation
│   │   ├── prompt_config.py          # All prompts, model IDs, token limits
│   │   └── secrets.py                # AWS Secrets Manager wrapper
│   │
│   ├── graph/                        # Graph construction & state
│   │   ├── graph_builder.py          # Outer graph wiring (8 nodes)
│   │   ├── skill_subgraph.py         # Inner subgraph wiring (6 nodes)
│   │   ├── state.py                  # AgentState TypedDict + reducers
│   │   └── nodes/                    # Individual graph node implementations
│   │       ├── setup.py              # Input guardrails, per-turn reset
│   │       ├── summarize.py          # langmem conversation compression
│   │       ├── followup_check.py     # Follow-up vs new topic classification
│   │       ├── intent_check.py       # Hybrid routing (embedding + LLM)
│   │       ├── reasoner.py           # ReAct orchestrator (multi-skill)
│   │       ├── fallback.py           # No-match generic response
│   │       ├── postprocess.py        # Output guardrails, PII, sources
│   │       ├── load_skill.py         # Load skill config + MCP tools from DB
│   │       ├── retrieval_executor.py # Kendra RAG retrieval
│   │       ├── model_node.py         # Inner ReAct loop (LLM + tool calls)
│   │       ├── hitl_gate.py          # Human-in-the-loop approval gate
│   │       └── execute_mcp_tool.py   # MCP tool invocation
│   │
│   ├── services/                     # Business services
│   │   ├── skills/                   # Skill management
│   │   │   ├── router.py             # 3-tier hybrid routing
│   │   │   ├── loader.py             # Skill config + MCP server loader
│   │   │   └── registry.py           # Skill registry (DB-backed)
│   │   ├── tools/                    # Tool management
│   │   │   ├── client.py             # MCP client + parameter injection
│   │   │   └── ask_user.py           # HITL clarifying-question tool sentinel
│   │   ├── auth0_token_manager.py    # Auth0 M2M JWT generation
│   │   ├── feedback.py               # User feedback service
│   │   ├── kendra_query_service.py   # Kendra query expansion & reranking
│   │   ├── prompts.py                # LangSmith Hub prompt loading
│   │   └── status.py                 # Real-time status & thinking-step events
│   │
│   └── utils/                        # Shared utilities
│       ├── query_parser.py           # Query parsing helpers
│       └── utterance_generator.py    # Synthetic utterance generation
│
├── scripts/                          # Build & ops scripts
│   ├── build.sh                      # Docker build + ECR push
│   ├── create_skills_schema.sql      # Raw SQL schema for bootstrapping
│   ├── deploy.sh                     # ECS / Lambda deployment
│   └── local/                        # Local development helpers (not for production)
│
│   # DB migrations moved to db/ at the repo root — see db/manage_db.py
│       ├── generate_seed.py          # Extract skill tables from dev RDS → seed_data.sql
│       ├── apply_seed.py             # Apply seed_data.sql to local pgvector DB
│       ├── override_tool_url.sh      # Point local MCP tool_server_url to a custom endpoint
│       ├── run_agent_local_db.sh     # Run LangGraph dev server with local PostgreSQL
│       ├── refresh_ref_id.py         # Get a fresh token_ref_id for IDGW exchange
│       ├── refresh_embeddings.py     # Re-embed utterances + regenerate topics for all skills
│       ├── sync_utterances.py        # Copy utterances/topics from SOURCE DB to TARGET DB by skill name
│       └── seed_data.sql             # Seed data (generated from dev RDS — gitignored)
│
├── evals/                            # Offline evaluation pipeline
│   ├── run_local.py                  # Single entry point — run all evals
│   ├── calibrate_thresholds.py       # Fetch score distributions & suggest thresholds
│   ├── tracing.py                    # LangSmith tracing config (metadata tags)
│   ├── DATASET_CHANGELOG.md          # Audit trail for dataset / reference changes
│   ├── README.md                     # Eval-specific setup & usage guide
│   ├── datasets/
│   │   ├── seed_datasets.py          # Upload hand-crafted sanity datasets
│   │   ├── create_known_bad.py       # Upload known-bad regression dataset
│   │   ├── extract_production.py     # Production DB → LangSmith datasets
│   │   ├── build_phase2.py           # Build pr-regression / trajectory-regression datasets
│   │   └── refresh_references.py     # Two-step reference answer refresh (--dry-run / --approve)
│   └── evaluators/
│       ├── deterministic.py          # format_compliance
│       ├── semantic.py               # semantic_similarity (Bedrock Titan embeddings)
│       ├── llm_judge.py              # G-Eval: correctness, hallucination, relevance
│       ├── specificity.py            # specificity (G-Eval, skips ambiguous/smalltalk)
│       ├── retrieval_quality.py      # answer_grounding (G-Eval, uses retrieval_context)
│       ├── memory_quality.py         # context_retention (G-Eval, multi-turn only)
│       ├── conversation_quality.py   # fallback_quality (G-Eval)
│       ├── routing_quality.py        # clarification_check (G-Eval)
│       ├── trajectory.py             # routing_match, node_sequence, step_count, trajectory_score
│       └── tests/                    # Unit tests for all evaluators (95 tests)
│
```

---

## Prerequisites

| Requirement | Version | Notes |
|-------------|---------|-------|
| Python | 3.12+ | Required for the runtime |
| Docker | 20+ | For container builds |
| AWS CLI | v2 | Configured with appropriate credentials |
| PostgreSQL client | any | Optional — for direct DB access |
| LangGraph CLI | latest | `uv tool install langgraph-cli` |

### AWS Access

You need AWS credentials with access to:
- **AWS Bedrock** (Claude Sonnet 4.6, Nova 2 Lite, Guardrails) in `us-west-2`
- **AWS Secrets Manager** (DB credentials, Auth0 secrets)
- **Amazon Kendra** (for RAG-based skills)
- **Amazon ECR** (for pushing Docker images)

---

## Local Setup

### 1. Clone & Navigate

```bash
cd okta-one/agent
```

### 2. Create a Virtual Environment

```bash
uv venv --python 3.12
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
uv pip install -r requirements.txt
```

We are also using a module as a package - `observability`. To install it, run:

```bash
uv pip install --no-cache-dir ../../libs/python/observability/
```

### 4. Configure Environment Variables

Create a `.env` file in the project root (or copy from a teammate). See the [Environment Variables](#environment-variables) section for the full list.

```bash
# Minimal .env for local development
SERVICE_NAME=skills-agent
ENVIRONMENT=dev
AWS_REGION=us-west-2
DB_SECRET_NAME=your-db-secret-name
DB_HOST=langgraph-config-db.c3wmgeasolxo.us-west-2.rds.amazonaws.com
DB_PORT=5432

# LangSmith (tracing)
LANGSMITH_API_KEY=your-api-key
LANGSMITH_ENDPOINT=https://your-langsmith-endpoint
LANGSMITH_PROJECT=skills-agent-dev

# Guardrails (optional — disables guardrails if missing)
GUARDRAIL_IDENTIFIER=your-guardrail-id
GUARDRAIL_VERSION=1
```

### 5. Configure Eval Environment (Optional)

All variables needed for local evals are included in `env.sample` under the
`Evals / offline evaluation pipeline` section. Key variables:

| Variable | Description | Default |
|----------|-------------|---------|
| `LANGCHAIN_API_KEY` | LangSmith API key (same value as `LANGSMITH_API_KEY`) | — |
| `LANGSMITH_WORKSPACE_ID` | LangSmith workspace UUID for self-hosted instances | — |
| `LANGGRAPH_URL` | LangGraph Platform URL for `--remote` evals | — |
| `LANGGRAPH_GRAPH_NAME` | Deployed graph name | `okta-one-orchestrator` |
| `LANGCHAIN_EVAL_PROJECT` | LangSmith project for eval results | `offline_eval_<username>` |
| `EVAL_RUN_ID` | Unique suffix for experiment names (avoids concurrent-run collisions) | timestamp |
| `EVAL_LLM_JUDGE_CAP` | Max examples scored by G-Eval per evaluator | `10` |

See **[evals/README.md](evals/README.md)** for the full developer checklist.

### 6. Verify Setup

```bash
python -c "from agent_core.core.container import ServiceContainer; print('Import OK')"
```

### 7. Local Database (Optional)

By default the agent connects to the shared dev RDS instance (requires VPN). For isolated local testing — or to modify skill/tool configs without affecting dev — you can run a local PostgreSQL with pgvector.

#### Start the local database

```bash
cd backend/agent
docker compose up -d
```

This starts a `pgvector/pgvector:pg16` container on **port 5433** (to avoid conflicts with any system PostgreSQL on 5432).

#### Apply schema

```bash
psql postgresql://agent:localdev@localhost:5433/agent -f scripts/create_skills_schema.sql
```

#### Generate seed data from dev RDS (one-time, requires VPN + AWS)

This script connects to dev RDS, extracts all skill tables, and writes a SQL seed file to `scripts/local/seed_data.sql`. This file is **gitignored** — it is generated locally and not checked in (it contains dev data extracted from RDS):

```bash
cd backend/agent
PYTHONPATH=. python3 scripts/local/generate_seed.py
```

This creates `scripts/local/seed_data.sql`. The file contains only skill configs, tool URLs, categories, and utterances — no secrets.

#### Apply seed data

```bash
psql postgresql://agent:localdev@localhost:5433/agent -f scripts/local/seed_data.sql
```

#### Point tools to local MCP servers (optional)

If you're running an MCP server locally (e.g. ServiceNow on port 8084):

```bash
psql postgresql://agent:localdev@localhost:5433/agent -c "
  UPDATE agent_tools
  SET tool_server_url = 'http://0.0.0.0:8084/mcp'
  WHERE tool_server_name = 'servicenow';
"
```

Or use the helper script:

```bash
scripts/local/override_tool_url.sh http://0.0.0.0:8084/mcp servicenow
```

#### Configure the agent to use local DB

Add to your `.env`:

```bash
USE_LOCAL_DB=1
LOCAL_DB_HOST=localhost
LOCAL_DB_PORT=5433
```

When `USE_LOCAL_DB=1` is set, the agent bypasses AWS Secrets Manager for DB credentials and uses `LOCAL_DB_HOST` / `LOCAL_DB_PORT` / `LOCAL_DB_USER` / `LOCAL_DB_PASS` / `LOCAL_DB_NAME` (defaults: `localhost` / `5433` / `agent` / `localdev` / `agent`). `DB_HOST` and `DB_PORT` are left untouched so they can always point to the real dev RDS.

#### Quick start (all-in-one)

```bash
cd backend/agent
docker compose up -d
psql postgresql://agent:localdev@localhost:5433/agent -f scripts/create_skills_schema.sql
psql postgresql://agent:localdev@localhost:5433/agent -f scripts/local/seed_data.sql
```

Then run the agent with `USE_LOCAL_DB=1` in `.env`, or use the helper script:

```bash
scripts/local/run_agent_local_db.sh
```

---

## Environment Variables

### Required

| Variable | Description | Default |
|----------|-------------|---------|
| `SERVICE_NAME` | Logical service name for structured logging (e.g. `skills-agent`) | — |
| `ENVIRONMENT` | Deployment tier (`dev`, `uat`, `prod`) for structured logging | — |
| `AWS_REGION` | AWS region for Bedrock, Secrets Manager, Kendra | `us-west-2` |
| `DATABASE_URI` | Full connection URL (`postgresql://user:pass@host:5432/dbname`). Preferred for deployed environments — projected into the pod by the platform deployment chart. When set, takes precedence over `DB_SECRET_NAME`/`DB_HOST`/`DB_PORT`. | — |
| `DB_SECRET_NAME` | Secrets Manager secret name for DB credentials. Used only when `DATABASE_URI` is unset. | — |
| `DB_HOST` | PostgreSQL RDS host. Used only when `DATABASE_URI` is unset. | `langgraph-config-db...` |
| `DB_PORT` | PostgreSQL port. Used only when `DATABASE_URI` is unset. | `5432` |

### LangSmith (Tracing)

| Variable | Description | Default |
|----------|-------------|---------|
| `LANGSMITH_API_KEY` | Self-hosted LangSmith API key | — |
| `LANGSMITH_ENDPOINT` | Self-hosted LangSmith URL | — |
| `LANGSMITH_PROJECT` | LangSmith project name | `skills-agent-prod` |

### Model Overrides (Optional)

| Variable | Description | Default |
|----------|-------------|---------|
| `DEFAULT_MODEL` | Skill LLM model ID | `us.anthropic.claude-sonnet-4-6` |
| `DEFAULT_TEMPERATURE` | Skill LLM temperature | `0.0` |
| `DEFAULT_MAX_TOKENS` | Skill LLM max output tokens | `4096` |
| `ROUTER_MODEL` | Router / classification model | `us.amazon.nova-2-lite-v1:0` |
| `REASONER_MODEL` | Reasoner model (empty = use skill model) | `""` |
| `FOLLOWUP_MODEL` | Follow-up / small-talk model | `us.amazon.nova-2-lite-v1:0` |
| `ROUTER_TEMPERATURE` | Router LLM temperature | `0.0` |
| `ROUTER_MAX_TOKENS` | Router LLM max output tokens | `256` |
| `REASONER_MAX_TOKENS` | Reasoner LLM max output tokens | `4096` |
| `FOLLOWUP_TEMPERATURE` | Follow-up LLM temperature | `0.0` |
| `FOLLOWUP_MAX_TOKENS` | Follow-up LLM max output tokens | `128` |
| `THINKING_EFFORT` | Anthropic adaptive-thinking effort for Sonnet reasoner / skill / retrieval LLM calls. Values: `off`, `low`, `medium`, `high`. Ignored for Nova models. Setting to `off` disables thinking (identical to pre-BTGAI-1836 behavior). Enabling forces `temperature=None` on Anthropic calls (thinking is incompatible with sampling controls per AWS Bedrock). | `medium` |

### Execution Tuning (Optional)

| Variable | Description | Default |
|----------|-------------|---------|
| `TOOL_TIMEOUT` | MCP tool call timeout (seconds) | `60` |
| `LLM_TIMEOUT` | LLM invocation timeout (seconds) | `20` |
| `MAX_RETRIES` | Retry count for transient failures | `3` |
| `RETRY_DELAY` | Delay between retries (seconds) | `1.0` |
| `MAX_REASONER_STEPS` | Max reasoning iterations | `15` |
| `ENABLE_REASONER_ASK_USER` | Reasoner can ask the user a question when the admitted skills' descriptions leave the request ambiguous | `false` |

### Summarization (Optional)

| Variable | Description | Default |
|----------|-------------|---------|
| `SUMMARIZE_MAX_TOKENS` | Max tokens after summarization | `50000` |
| `SUMMARIZE_THRESHOLD_TOKENS` | Token count to trigger summarization | `50000` |
| `SUMMARIZE_SUMMARY_TOKENS` | Token budget for the compressed summary | `5000` |
| `SUMMARIZE_MODEL` | Model for summarization | `us.amazon.nova-2-lite-v1:0` |

### Guardrails (Optional)

| Variable | Description | Default |
|----------|-------------|---------|
| `GUARDRAIL_IDENTIFIER` | AWS Bedrock Guardrail ID | — |
| `GUARDRAIL_VERSION` | Guardrail version | — |

### Cache (Optional)

| Variable | Description | Default |
|----------|-------------|---------|
| `CACHE_TTL` | Config cache TTL in seconds | `300` |
| `CACHE_MAX_SIZE` | Max cache entries | `1000` |

### Identity Gateway — IDGW (Required for okta_bearer skills)

| Variable | Description | Default |
|----------|-------------|---------|
| `IDGW_BASE_URL` | IDGW base URL for token exchange
| `IDGW_TIMEOUT` | IDGW HTTP timeout in seconds | `10` |

For skills using `auth_method=okta_bearer`, the agent exchanges the user's Okta JWT for an app-specific token via IDGW before calling the MCP server. The resolved token is sent as `X-App-Token` header.

For skills using `auth_method=okta_agent_delegated`, the agent sends the category token as `Authorization: Bearer`. The token comes from the run config key `__category_access_token`. No IDGW exchange happens and no `X-App-Token` header is sent. If the token is missing, the connector is not connected.

### Local Database Override (Optional)

| Variable | Description | Default |
|----------|-------------|---------|
| `USE_LOCAL_DB` | Set to `1` to bypass AWS Secrets Manager for DB credentials | — |
| `LOCAL_DB_HOST` | Local PostgreSQL host | `localhost` |
| `LOCAL_DB_PORT` | Local PostgreSQL port | `5433` |
| `LOCAL_DB_USER` | Local PostgreSQL username | `agent` |
| `LOCAL_DB_PASS` | Local PostgreSQL password | `localdev` |
| `LOCAL_DB_NAME` | Local PostgreSQL database name | `agent` |

---

## Running Locally

### Option A: LangGraph Dev Server (Recommended)

The LangGraph CLI provides a local development server with a built-in Studio UI for debugging.

```bash
# From the backend/agent/ directory
cd backend/agent
langgraph dev
```

This starts the server at `http://localhost:2024` and opens LangGraph Studio.

> **Note**: The dev server must be running before executing smoke tests (see [Local Testing](#local-testing)).

### Option B: Direct Python Import

For scripting or debugging, import the compiled graph directly:

```python
from graph import compiled_graph

# Invoke synchronously
result = compiled_graph.invoke({
    "messages": [{"role": "user", "content": "How do I reset my password?"}],
    "agent_id": "your-agent-id",
    "auth_token": "user-jwt-token",
})

print(result["final_answer"])
```

### Option C: LangGraph API (cURL)

Once the server is running:

```bash
# Create a thread
curl -X POST http://localhost:2024/threads \
  -H "Content-Type: application/json" \
  -d '{}'

# Run the agent (replace THREAD_ID)
curl -X POST http://localhost:2024/threads/<THREAD_ID>/runs/stream \
  -H "Content-Type: application/json" \
  -d '{
    "assistant_id": "okta-one-orchestrator",
    "input": {
      "messages": [{"role": "user", "content": "What is the expense policy?"}],
      "agent_id": "your-agent-id"
    }
  }'
```

---

## Docker Build & Run

### Build the Image

```bash
# Run from the repo root (okta-one/) — the Dockerfile COPYs shared libs
docker build -f backend/agent/Dockerfile -t okta-one-agent:latest .
```

### Run with Docker

```bash
docker run -p 8000:8000 \
  -e AWS_REGION=us-west-2 \
  -e DB_SECRET_NAME=your-db-secret-name \
  -e LANGSMITH_API_KEY=your-key \
  -e LANGSMITH_ENDPOINT=https://your-endpoint \
  --env-file .env \
  okta-one-agent:latest
```

> **Note**: Never bake secrets into the Docker image. Pass them at runtime via `-e` flags or `--env-file`.

### Testing against a locally running MCP server (containerised agent)

Use this when the agent runs in the local Docker stack (`npm run dev:local`, compose file `scripts/docker-compose.local.yml`) and you want it to call an MCP server you are running from source on your host — e.g. a branch of `ai-agents/okta_mcp_servers/kendra-mcp-v2` on port 8082 — instead of the image the stack pulls.

> `http://0.0.0.0:<port>/...` (shown under [Point tools to local MCP servers](#7-local-database-optional)) only works when the agent itself runs on the host (`langgraph dev`). From inside the agent container `0.0.0.0` is the container, so the connection is refused, and the SSRF guard rejects it first (`URL resolves to a private/internal address`).

**1. Run the MCP server on the host** (from its repo, on a free port) and check it answers:

```bash
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8082/kendra/v2/mcp -d '{}'   # 400 = up
```

**2. Keep the stack's own container off that port.** `mcp-kendra-v2` in the compose file publishes `8082:8080`, so two listeners share the port. Stop that container or remap its `ports:` entry.

**3. Point the tool at the host, via `host.docker.internal`.** Update `agent_tools.tool_server_url` for the tool (the stack's DB, port 5433):

```bash
backend/agent/scripts/local/override_tool_url.sh http://host.docker.internal:8082/kendra/v2/mcp kendra-mcp-v2
```

Use the `tool_server_name` the skill's tool row has (`SELECT tool_server_name, tool_server_url FROM agent_tools;`).

**4. Allow that host in the SSRF guard.** Add `host.docker.internal:8082` to `SSRF_ALLOWLISTED_HOST_PORTS` in the `agent` service's `environment:` block of `scripts/docker-compose.local.yml`. It must go there: values under `environment:` take precedence over `env_file`, so setting it only in `backend/agent/.env` is ignored. The `agent` service also needs `extra_hosts: ["host.docker.internal:host-gateway"]` so the name resolves on native Linux Docker Engine (Docker Desktop resolves it on its own).

**5. Recreate the agent container** so it picks up the change (containers read `env_file` only when created):

```bash
docker compose -f scripts/docker-compose.local.yml up -d --force-recreate agent
docker exec okta-one-local-agent printenv SSRF_ALLOWLISTED_HOST_PORTS   # should include host.docker.internal:8082
```

**6. Confirm the request reaches your server**, then run the scenario:

```bash
cd backend/agent
printf '<your question>\nquit\n' | python3 -m evals.chat --ref-id <ref-id> --stream --print-response
```

Your MCP server's log should show the `CallToolRequest` for that run. If it stays silent, the agent is still hitting another server.

**Gotchas**

| Symptom | Cause / fix |
|---------|-------------|
| Override lost after a restart | `npm run dev:local:restart` rewrites `agent_tools.tool_server_url` to the compose hostnames. Re-apply step 3 after every restart. |
| `MCP_UNSAFE_URL` / `UnsafeUrlError` | The host:port is not in the container's `SSRF_ALLOWLISTED_HOST_PORTS` (step 4), or the container was not recreated (step 5). |
| "I seem to be facing a temporary access issue with the … agent" | The category token broker returned 401 before any skill ran. Log in through the local UI first so your user record exists (Redis has no volume, so a restart clears it), and check `OKTA_AGENT_CATEGORIES` is set when `AGENT_DELEGATION_ENABLED=true` (the agent and `api/` values must agree). |
| Changed `.env` has no effect | Recreate the container (step 5); a restart of the process inside it does not re-read `env_file`. |
| Results look unchanged after editing the MCP code | The host server is not running with `reload`; restart it. Compare its start time with your last commit. |

### Build & Push to ECR (LangSmith Deployment) - LOCAL ONLY GUIDELINES PRE-CICD SETUP

The standard deployment workflow builds the LangGraph image locally and pushes it to ECR, then triggers a new revision in LangSmith.

> **TODO:** Update `build.sh` to pull the fastembed model cache automatically from S3 instead of relying on a local copy. In the meantime, the model bundle can be downloaded in compressed zip format from the `tdi-ai-engineering-artifacts` S3 bucket. Extract it to `~/.cache/fastembed` and set `FASTEMBED_CACHE_PATH` accordingly.

**Prerequisites:**
- `FASTEMBED_CACHE_PATH` set in your `.env` (or the model cached at `~/.cache/fastembed`) — see [Embedding Model Cache](#embedding-model-cache)
- AWS SSO session active for `okta-bt-genai-infra-dev`

**Step 1 — Build & push:**

```bash
cd backend/agent/scripts
IMAGE_URI=050752611625.dkr.ecr.us-west-2.amazonaws.com/dev/okta-one:latest \
  AWS_PROFILE=okta-bt-genai-infra-dev \
  AWS_REGION=us-west-2 \
  ./build.sh
```

`build.sh` will:
1. Authenticate with ECR
2. Temporarily rename `.env` → `.env.bkp` so local values aren't baked into the image
3. Stage your local fastembed model cache into the build context
4. Build the LangGraph image via `langgraph build` (reads `langgraph.json`)
5. Push the image to the ECR repo
6. Restore `.env` and clean up the staged cache

**Step 2 — Deploy via LangSmith:**

1. Open the LangSmith UI and navigate to the **okta-one-orchestrator** deployment
2. Click **New Revision**
3. The new revision will pull the `latest` image just pushed to ECR and restart the deployment

---

## Graph Topology

![Agent graph](docs/agent_graph.png)

> Regenerate with `uv run python scripts/render_graph.py` (writes `docs/agent_graph.mmd` and `docs/agent_graph.png`).

### Outer Graph (8 Nodes)

| Node | Purpose |
|------|---------|
| `setup` | Extract user question, run input guardrails, load agent config, reset per-turn state |
| `summarize` | Compress long conversation history via langmem (pass-through if under token threshold) |
| `followup_check` | Turn 2+: classify message as followup / unrelated / smalltalk (Nova 2 Lite) |
| `intent_check` | 3-tier hybrid routing → fast path (1 skill) / reasoner (multi-skill) / fallback |
| `reasoner_think` | ReAct orchestrator: flush results, invoke LLM, dispatch parallel skills via `Send()` |
| `skill_execution` | Compiled subgraph — executes one skill (or runs multiple in parallel) |
| `fallback` | No skill matched → Nova 2 Lite generic response |
| `postprocess` | Output guardrails, PII filtering, source extraction, format final answer |

### Inner Subgraph (6 Nodes per Skill)

| Node | Purpose |
|------|---------|
| `load_skill` | Fetch full skill config + tools from DB; connect MCP servers |
| `retrieval_executor` | Kendra RAG (query expansion, reranking, context injection) |
| `model_node` | Inner ReAct loop: LLM with tools, iterates until done or max iterations |
| `hitl_gate` | HITL approval: pause for sensitive tools, auto-approve low-risk |
| `execute_tool` | Call MCP tool, capture result, handle timeouts/errors |
| `collect_result` | Extract final answer and route to output (fast-path → `final_answer`, reasoner → idempotent merge into `reasoning_steps` keyed by `step_id`) |

### Execution Paths

| Scenario | Path |
|----------|------|
| **Turn 1 (first message)** | setup → summarize → followup_check (skip) → intent_check → skill / reasoner / fallback → postprocess |
| **Turn 2+ follow-up** | setup → summarize → followup_check → skill_execution → postprocess |
| **Turn 2+ smalltalk** | setup → summarize → followup_check → fallback → postprocess |
| **Fast path** (1 high-confidence match) | intent_check → skill_execution → postprocess |
| **Reasoner** (multi-skill) | reasoner_think → Send(skill_execution) × N → reasoner_think (loop) → postprocess |

---

## Skill Configuration

### Adding a New Skill

1. **Create a skill YAML file** with at minimum:
   - `skill_name` — unique identifier
   - `skill_description` — 1-2 sentences describing what the skill does
   - `skill_type` — `rag` (retrieval only), `action` (tool-based), or `hybrid`
   - `utterances` — 5-10 diverse example user queries
   - `tools` — list of MCP tools the skill can call
   - `category_name` — routing category (e.g., "IT", "HR", "Sales")

2. **Insert the skill and its utterances into the database** (e.g. via SQL
   against `skill` / `skill_category` / `skill_utterance`, or the local seed
   helpers), then generate embeddings and routing topics:
   ```bash
   uv run scripts/local/refresh_embeddings.py --skill "<Skill Name>"
   ```
   This populates, for `skill_utterance`:
   - `embedding` — pgvector vectors for similarity search
   - `utterance_type='topic'` rows — high-level topics for topic-to-topic routing

3. **Test routing**:
   Send a test message and verify the agent routes to your skill.

### Skill Types

| Type | Behavior |
|------|----------|
| `rag` | Retrieves context from Kendra, answers from context only |
| `action` | Calls MCP tools to perform actions (no retrieval) |
| `hybrid` | Retrieves context AND can call tools |

---

## Key Concepts

### 3-Tier Hybrid Routing

The router uses three tiers to match user queries to skills:

1. **Tier 1 — Utterance Embeddings (pgvector)**: Compares query embedding against 20-30 hand-crafted utterances per skill. High-confidence threshold: 0.82.
2. **Tier 2 — Skill Description Embedding**: Falls back to matching against skill descriptions (threshold: 0.75).
3. **Tier 3 — LLM Fallback (Nova 2 Lite)**: When embeddings are ambiguous, an LLM classifies the query.

### Parallel Skill Execution

When the reasoner identifies multiple skills needed, it dispatches them **in parallel** using LangGraph's `Send()` API. Each skill runs as an independent subgraph instance, and results are collected via an `operator.add` reducer.

### Human-in-the-Loop (HITL)

Each tool can declare `hitl_rules` (per-rule decisions: `approve` / `reject` / `respond`). When a tool call matches a rule, the agent pauses via `interrupt()` in `human_input` and waits for the user's decision before proceeding. Use `[{"type": "always"}]` to always gate a tool. Skills with `allow_ask_user=true` also get an `ask_user` tool the model can call to request a single clarifying detail.

The `hitl_gate` node enriches each interrupt with a `title` (from `u_category` or the tool name) and a one-sentence `summary` (extracted from tool args / `collected_data`, no LLM call), and `human_input` embeds the agent's pre-rendered `prompt` — all included directly in the interrupt payload so the API and UI render the card without any additional LLM call.

### Guardrails

- **Input guardrails** (setup node): AWS Bedrock Guardrails check user input for prompt injection and profanity
- **PII detection** (load_skill node): Per-skill PII masking on the user's question before it reaches the LLM/tools
- **Output guardrails** (postprocess node): Bedrock profanity check on final answer, blocked topics

### PII Detection

Local PII detection and anonymization using Presidio + spaCy NLP. Applied at **input** (in `load_skill`) so the LLM and tools never see raw PII.

**Module**: `agent_core/core/pii/` (PIIAnonymizer, PIIService, patterns)

#### How it works

1. **Load Skill** (`graph/nodes/load_skill.py`) fetches the skill's `guardrail_config` from the database, which includes `pii_policy` and `pii_entities`.

2. **PII check runs on the user's question** before any LLM/tool execution:
   ```python
   pii_result = await self.guardrails.check_pii(question, pii_policy, pii_entities)
   ```
   - If policy is `"allow"`: skip detection entirely (~1ms fast path)
   - If policy is `"mask-and-log"`: mask PII in the question, overwrite `state["question"]`
   - If policy is `"block"`: reject the request entirely (PII in user input not allowed)

3. **Downstream nodes** (`model_node`, `retrieval_executor`) read `state["question"]` — they see only the masked version. The LLM never receives raw PII.

4. **PIIAnonymizer** (`core/pii/anonymizer.py`) runs two-pass detection:
   - **Pass 1 (Presidio + spaCy NER)**: Detects PERSON, EMAIL_ADDRESS, PHONE_NUMBER
   - **Pass 2 (Custom regex)**: Detects ORG_ID, SKU_ID, IP_ADDRESS, TOKEN, PHONE_NUMBER (enhanced)

#### Per-Skill Configuration

Each skill has a `guardrail_config` JSONB field in the database:

```json
{
  "pii_policy": "mask-and-log",
  "pii_entities": ["EMAIL_ADDRESS", "PHONE_NUMBER"]
}
```

- `pii_entities: null` or omitted → detects all 7 supported types
- `pii_entities: ["EMAIL_ADDRESS"]` → only detects specified types (names preserved)

#### spaCy Model

Uses `en_core_web_md` with NER-only optimization (~50-70MB memory, 84.73% F1). Lazy-loaded on first PII detection call. Model stored in S3 and staged into Docker image during build. See `dev_analysis/BENCHMARK_RESULTS.md` for selection rationale.

#### Environment Variables (PII-specific)

| Variable | Default | Purpose |
|----------|---------|---------|
| `SPACY_MODEL_PATH` | `en_core_web_md` | Path to cached spaCy model |
| `PATTERN_CONFIDENCE_SCORE` | `0.8` | Confidence threshold for regex matches |
| `*_PATTERN` | (see `pii/patterns.py`) | Custom regex per entity type |
| `*_VALUE_TO_REPLACE` | `<ENTITY_TYPE>` | Replacement placeholder per entity |

### Conversation Summarization

Long conversation histories are compressed using `langmem.short_term.summarize_messages`. This runs early in the pipeline (after setup) using Nova 2 Lite to keep costs minimal. Messages under the token threshold pass through untouched.

### Real-Time Thinking Steps

The agent surfaces its reasoning to the client via `push_thinking_step()`, which accumulates steps into a single persistent UI message (`state["ui"]`). The client sees one growing "Agent Thinking" card (like Claude/Gemini thinking indicators). Steps are reset at the start of each turn in the `setup` node and persisted in `AIMessage.response_metadata` by the `postprocess` node.

### Structured JSON Logging

All log output is structured JSON via `logging_config.py`. Key features:
- **ContextVar propagation**: Request context (`user_id`, `session_id`, `thread_id`, `agent_id`) and skill context (`skill_id`, `skill_name`) automatically enrich every log line across async/await boundaries.
- **DiagnosticBufferHandler**: DEBUG records are silently buffered in a ring buffer (default 200 entries). When an ERROR record arrives, the buffer is flushed to stdout — giving full debug context around failures without noise during normal operation.
- **Static fields**: `SERVICE_NAME` and `ENVIRONMENT` are embedded in every log line for filtering in log aggregation systems.

### Error Logging & Error Codes

Every classifiable error is tagged with a stable `error_code` from `agent_core/core/errors.py`, so failures are grep-able in CloudWatch (e.g. `error_code = "MCP_CALL_FAILED"`) instead of relying on free-text messages or bare `type(e).__name__`.

- **`ErrorCode`** — a flat `str, Enum` of grep-able codes, namespaced by subsystem (`MCP_*`, `LLM_*`, `DB_*`, `AUTH_*`, `SKILL_*`, `PII_*`, `EMBEDDING_*`, `RETRIEVAL_*`, `SECRET_*`, `TOKEN_*`, `PROMPT_*`, `FEEDBACK_*`), plus `UNCLASSIFIED` as a catch-all.
- **`AgentError`** — base exception class (`message`, `error_code`, `context`, `cause`). Existing typed exceptions (`MCPNotConnectedError`, `MCPToolNotFoundError`, `SkillNotFoundError`) inherit from it. Add a new `AgentError` subclass only when a distinct raise-site benefits from a typed exception; otherwise just raise with an `error_code`.
- **`error_log_fields(exc, *, default_code)`** — builds consistent structlog kwargs for any exception: `{"error_code", "error_class", "error", **context}`. Use it at every `except Exception as e:` catch-all so the log line is classified whether or not `e` is an `AgentError`.

Conventions to follow when adding or touching error-handling code:
- At a typed raise-site: `raise SomeAgentError(msg, error_code=ErrorCode.X, context={...})`.
- At a generic `except Exception as e:`: `logger.exception("...", **error_log_fields(e, default_code=ErrorCode.X), <other structured fields>)`.
- Use `logger.exception(...)` (auto `exc_info=True`) instead of manually passing `exc_info=True` to `logger.error(...)` inside an `except` block.
- Never log a bare f-string with an embedded exception (`logger.error(f"... {e}")`) — let `error_log_fields` supply `error`/`error_class`/`error_code` as separate structured fields so they're queryable, and always preserve the traceback.
- At a defensive log site with no caught exception (e.g. a logic-error guard), just add `error_code=ErrorCode.X.value` as an extra kwarg — no need for `error_log_fields`.

This convention has been applied across the MCP tool-calling path, `auth.py`, `database.py`, and the rest of `agent_core/**`. When adding new error-handling code, follow the same pattern rather than introducing a new logging style.

### Dependency Injection

All services are wired in `ServiceContainer` at startup and injected into graph nodes. This makes unit testing straightforward — swap any service with a mock before building the graph:

```python
container = ServiceContainer()
container.db = MockDatabaseManager()
graph = GraphBuilder(container).build()
```

---

## Scripts & Utilities

| Script | Usage |
|--------|-------|
| `scripts/local/refresh_embeddings.py` | Re-embed skill utterances and regenerate routing topics |
| `db/manage_db.py` | CLI wrapper around Alembic (upgrade, downgrade, revision, history) — lives at repo root `db/` |
| `scripts/render_graph.py` | Render the compiled agent graph as Mermaid (`.mmd`) and PNG into `docs/` |
| `scripts/create_skills_schema.sql` | Raw SQL schema for bootstrapping a fresh database |
| `scripts/build.sh` | Build Docker image and push to ECR |
| `scripts/deploy.sh` | ECS / Lambda deployment |
| `docker-compose.yml` | Local PostgreSQL with pgvector for development |
| **Local development helpers (`scripts/local/`)** | |
| `scripts/local/generate_seed.py` | Extract all skill tables from dev RDS and write `seed_data.sql` (requires VPN + AWS) |
| `scripts/local/apply_seed.py` | Apply `seed_data.sql` to the local pgvector DB |
| `scripts/local/seed_data.sql` | Seed data for local development (generated from dev RDS — gitignored, not committed) |
| `scripts/local/override_tool_url.sh` | Point a local MCP `tool_server_url` to a custom endpoint |
| `scripts/local/run_agent_local_db.sh` | Run the LangGraph dev server pointed at the local PostgreSQL DB |
| `scripts/local/refresh_ref_id.py` | Get a fresh `token_ref_id` for IDGW token exchange (cookie-based) |
| `scripts/local/refresh_embeddings.py` | Re-embed utterances with the current model and regenerate topics for all skills |
| `scripts/local/sync_utterances.py` | Copy utterances and topics from a SOURCE DB to a TARGET DB for named skills |
| `scripts/local/download_thread_traces.py` | Download all LangSmith run traces for one or more LangGraph thread IDs to `.localdev/agent/` |

### Refreshing Utterance Embeddings and Topics

`scripts/local/refresh_embeddings.py` does two things in a single pass over all enabled skills:

1. **Re-embed utterances** — fetches every `utterance_type='utterance'` row per skill, re-encodes the stored `utterance_text` with the current embedding model, and `UPDATE`s the `embedding` column in-place. Utterance text is never modified.
2. **Regenerate topics** — calls Bedrock Claude directly to extract fresh high-level topics from the current `skill_description` and existing utterances, embeds them, and replaces all existing `utterance_type='topic'` rows. Topic count auto-scales with utterance coverage (roughly 1 topic per 5 utterances, minimum `--topic-count`, capped at 30). Regular utterances are untouched.

The script is self-contained — it does not import from `agent_core`. It reads `DEFAULT_MODEL`, `AWS_REGION`, `EMBEDDING_MODEL_NAME`, and `FASTEMBED_CACHE_PATH` directly from `.env`.

Run this after changing the embedding model, updating skill descriptions, or when topic rows are stale.

**Usage:**

```bash
# Re-embed utterances + regenerate topics for all skills (default)
uv run backend/agent/scripts/local/refresh_embeddings.py

# Dry run — print what would change without writing to the DB
uv run backend/agent/scripts/local/refresh_embeddings.py --dry-run

# Only process active skills (default: all non-deleted skills regardless of status)
uv run backend/agent/scripts/local/refresh_embeddings.py --only-active

# Only re-embed utterances (skip topic regeneration)
uv run backend/agent/scripts/local/refresh_embeddings.py --skip-topics

# Only regenerate topics (skip utterance re-embedding)
uv run backend/agent/scripts/local/refresh_embeddings.py --skip-utterances

# Scope to a single skill by name
uv run backend/agent/scripts/local/refresh_embeddings.py --skill Expensepert

# Scope to specific skills by ID (comma-separated UUIDs)
uv run backend/agent/scripts/local/refresh_embeddings.py --skill-ids uuid1,uuid2,uuid3

# Override the database URL directly
uv run backend/agent/scripts/local/refresh_embeddings.py \
    --database-url postgresql://agent:localdev@localhost:5433/agent
```

**Flags:**

| Flag | Description |
|------|-------------|
| `--dry-run` | Print what would change without writing anything to the DB |
| `--only-active` | Only process skills with `status='active'`; by default all non-deleted skills are processed regardless of status |
| `--skill <name>` | Only process the skill with this exact name |
| `--skill-ids <csv>` | Comma-separated skill UUIDs to process; exits with an error if any ID is not found |
| `--skip-utterances` | Skip re-embedding existing utterances |
| `--skip-topics` | Skip topic regeneration |
| `--topic-count <N>` | Minimum topics to generate per skill (default: `15`); auto-scales up to `30` based on utterance count (~1 per 5 utterances) |
| `--database-url <url>` | Override the DB connection string (else resolved from `LOCAL_DB_*` / `DATABASE_URL` / `DATABASE_URI`) |

**Connection resolution order:** `--database-url` → `$DATABASE_URL` → `$DATABASE_URI` → built from `LOCAL_DB_*` env vars read from `backend/agent/.env`:

```bash
LOCAL_DB_HOST=localhost   # default: localhost
LOCAL_DB_PORT=5433        # default: 5433
LOCAL_DB_USER=agent       # default: agent
LOCAL_DB_PASS=localdev    # default: localdev
LOCAL_DB_NAME=agent       # default: agent
```

---

### Syncing Utterances and Topics Between Databases

`scripts/local/sync_utterances.py` copies all utterances and topics for one or more named skills from a SOURCE database to a TARGET database, overwriting what is in TARGET. Embeddings are copied verbatim — no re-encoding. Useful for promoting curated utterances from dev to local, or from one environment to another.

**Setup:**

Add the following to `backend/agent/.env` (see `env.sample` for the full block):

```bash
# Source DB (reads utterances from here)
SYNC_SOURCE_DB_URL=postgresql://agent:pass@source-host:5433/agent
# or split form:
# SYNC_SOURCE_DB_HOST=source-host
# SYNC_SOURCE_DB_PORT=5433
# SYNC_SOURCE_DB_USER=agent
# SYNC_SOURCE_DB_PASS=pass
# SYNC_SOURCE_DB_NAME=agent

# Target DB (overwrites utterances here)
SYNC_TARGET_DB_URL=postgresql://agent:localdev@localhost:5433/agent
```

**Usage:**

```bash
# Sync one skill
uv run backend/agent/scripts/local/sync_utterances.py "Expensepert"

# Sync multiple skills
uv run backend/agent/scripts/local/sync_utterances.py "Expensepert" "Password Reset" "ServiceNow"

# Preview changes without writing (dry run)
uv run backend/agent/scripts/local/sync_utterances.py --dry-run "Expensepert"

# Override DB URLs directly on the command line
uv run backend/agent/scripts/local/sync_utterances.py \
    --source-db-url postgresql://agent:pass@dev-host:5433/agent \
    --target-db-url postgresql://agent:localdev@localhost:5433/agent \
    "Expensepert"
```

**Flags:**

| Flag | Description |
|------|-------------|
| `SKILL_NAME ...` | One or more skill names (positional) — must exist in both SOURCE and TARGET |
| `--dry-run` | Print what would change without writing to TARGET |
| `--source-db-url URL` | Override SOURCE connection URL (else `SYNC_SOURCE_DB_URL` / `SYNC_SOURCE_DB_*`) |
| `--target-db-url URL` | Override TARGET connection URL (else `SYNC_TARGET_DB_URL` / `SYNC_TARGET_DB_*`) |

**Connection resolution order (per side):** `--source-db-url` / `--target-db-url` → `SYNC_SOURCE_DB_URL` / `SYNC_TARGET_DB_URL` → `SYNC_SOURCE_DB_HOST/PORT/USER/PASS/NAME` / `SYNC_TARGET_DB_HOST/PORT/USER/PASS/NAME` → defaults (`localhost:5433 / agent / localdev / agent`).

> Skills are matched by **name** across the two databases — the `skill_id` UUIDs may differ and that is handled automatically.

---

### Downloading LangSmith Thread Traces

`scripts/local/download_thread_traces.py` fetches all LangSmith run spans for one or more LangGraph thread IDs and saves them as JSON files in `.localdev/agent/` (gitignored). Useful for offline debugging of production or dev traces without needing the LangSmith UI.

**Setup (once):**

Ensure `LANGSMITH_ENDPOINT`, `LANGSMITH_API_KEY`, and `LANGSMITH_WORKSPACE_ID` are set in `backend/agent/.env`.

**Usage:**

1. Open `scripts/local/download_thread_traces.py` and set `THREAD_IDS` to the thread UUIDs you want:

   ```python
   THREAD_IDS = [
       "019ed166-c102-7b50-86d3-5f4af0ba115c",
   ]
   ```

2. Optionally override the LangSmith project (default: `okta-one-dev`):

   ```bash
   export DOWNLOAD_TRACE_LANGSMITH_PROJECT=okta-one-uat
   ```

3. Run from the repo root:

   ```bash
   uv run backend/agent/scripts/local/download_thread_traces.py
   ```

Output files are written to `.localdev/agent/traces_<thread_id>.json` — one file per thread. The `.localdev/` directory is gitignored so trace dumps are never committed.

---

## Local Testing

See the **[Testing Guide](tests/README.md)** for unit tests (not yet run in CI) and the
local flow/smoke evals that exercise the graph against a running dev server.

**Quick start (from `backend/agent/`):**

```bash
python3 -m pytest tests/unit -q          # unit tests — no server needed
langgraph dev --no-browser               # start the dev server (separate terminal)
make eval-smoke                          # single-turn smoke test
make eval-flows                          # full graph-path regression suite
```

## Interactive CLI Chat

`evals/chat.py` provides an interactive multi-turn REPL for exploring and manually testing the agent against your local dev server. It shares the same Okta auth flow as the eval scripts — no extra setup needed beyond the agent `.env`.

### Starting a session

```bash
# 1. Start the LangGraph dev server (separate terminal)
cd backend/agent/
langgraph dev

# 2. In another terminal, launch the chat REPL
cd backend/agent/
source .venv/bin/activate

make chat           # blocking mode  — waits for the full response, then prints it
make chat-stream    # streaming mode — prints interim status events as the agent thinks
```

Or run directly:

```bash
python3 -m evals.chat                         # blocking
python3 -m evals.chat --stream                # streaming
python3 -m evals.chat --login                 # force fresh Okta browser login
python3 -m evals.chat --auth-token <tok>      # use an explicit bearer token
python3 -m evals.chat --user-id alice@example.com
python3 -m evals.chat --stream --print-response  # print full API payloads for every send/HITL
```

### Session commands

| Command | Action |
|---------|--------|
| `quit` / `exit` | End the session |
| `clear` | Start a fresh thread (new conversation) |
| `help` | Show available commands |

### CLI flags

| Flag | Description |
|------|-------------|
| `--stream` | Stream responses; print interim status events as the agent thinks |
| `--print-response` | Print the full API payload for every send and every HITL interrupt/resume — useful for verifying that `title`, `summary`, and `prompt` fields reach the API correctly |
| `--debug` | Print all raw LangGraph SSE stream events (low-level event structure) |
| `--login` | Force a fresh Okta browser login (ignores cached token) |
| `--auth-token <tok>` | Use an explicit bearer token — skips Okta login entirely |
| `--user-id <id>` | Set the `user_id` in the LangGraph runtime context |
| `--ref-id <id>` | Set the `ref_id` for IDGW token exchange |
| `--pinned-skill-ids <ids>` | Comma-separated skill UUIDs to force routing (bypasses active filter) |
| `--assistant-id <name>` | LangGraph assistant / graph name (default: `okta-one-orchestrator`) |
| `--server-url <url>` | LangGraph dev server URL (default: `http://localhost:2024`) |

### What streaming mode looks like

```
You> How do I submit an expense report?

  ⚙  [setup] Running input guardrails
  🔍 [intent_check] Routing your question...
  ⚡ [skill_execution] Loading EXPENSE skill
  📚 [retrieval_executor] Searching Kendra for context
  💬 [model_node] Reasoning with skill LLM
  ✅ [collect_result] Skill complete

────────────────────────────────────────────────────────────
Agent> To submit an expense report, navigate to the Okta Expenses portal...

  Sources (2)
  ──────────────────────────────────────
  • Expense Policy 2024 (HR Portal)
  • Travel & Entertainment Guide
────────────────────────────────────────────────────────────
```

See **[evals/README.md — Interactive Chat](evals/README.md)** for the full flag reference and troubleshooting tips.

## Offline Evaluation Suite

The `evals/` folder contains the offline evaluation pipeline for scoring agent quality against LangSmith datasets. It uses deterministic, semantic (Bedrock Titan), trajectory, and LLM-as-judge (G-Eval via Bedrock Claude) evaluators. See the **[Eval Pipeline Guide](evals/README.md)** for the full developer checklist and dataset schema.

**Quick start:**

```bash
cd agent/
source .venv/bin/activate

# Fast smoke test — no G-Eval, no Bedrock cost
make eval-local-no-judge

# Full run with G-Eval (requires AWS SSO)
aws sso login --profile okta-genai-dev
make eval-local

# Run against the deployed agent (requires LANGGRAPH_URL in .env)
make eval-remote

# Run evaluator unit tests
python -m pytest evals/evaluators/tests/ -v
```

Each run creates a uniquely named experiment in LangSmith (`local-dev-<username>-<run_id>`) so concurrent runs never collide. Set `EVAL_RUN_ID` in `.env` to use a stable identifier (e.g. your feature branch name) instead of the default timestamp.

---

## Troubleshooting

### Common Issues

| Issue | Cause | Fix |
|-------|-------|-----|
| `ModuleNotFoundError: agent_core` | Virtual env not activated or deps not installed | `source .venv/bin/activate && pip install -r requirements.txt` |
| `botocore.exceptions.NoCredentialsError` | AWS credentials not configured | Run `aws configure` or set `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` |
| DB connection timeout | Not on VPN or DB host unreachable | Ensure VPN is connected; verify `DB_HOST` in `.env` |
| Local DB: `connection refused` on port 5433 | Docker container not running | Run `docker compose up -d` from `backend/agent/` |
| Local DB: tables don't exist | Schema not applied | Run `psql postgresql://agent:localdev@localhost:5433/agent -f scripts/create_skills_schema.sql` |
| Local DB: no skills found | Seed data not applied | Run `generate_seed.py` then apply `seed_data.sql` (see [Local Database](#7-local-database-optional)) |
| Guardrail errors (missing identifier) | `GUARDRAIL_IDENTIFIER` not set | Set it in `.env` or remove guardrail checks for local dev |
| `langgraph dev` fails with port conflict | Port 8000 already in use | Kill the other process or use `langgraph dev --port 8001` |
| Skill not being routed | Utterances missing embeddings or low confidence | Add more diverse utterances, then run `scripts/local/refresh_embeddings.py` |
| `EnvironmentError: SERVICE_NAME not set` | `SERVICE_NAME` or `ENVIRONMENT` env var missing | Set both in `.env` (required for structured logging) |
| IDGW token exchange fails (410 `ref_id expired`) | `TEST_REF_ID` has expired (~15 min TTL) | Log out of `okta-one-dev.atko.ai`, log back in (or use incognito), copy the new `okta1_session` cookie, run `scripts/local/refresh_ref_id.py`. A fresh browser login is required — the ref_id is created server-side during `/auth/callback` and cannot be refreshed from scripts alone. |
| Embedding model fails (`Could not find model in cache_dir`) | `FASTEMBED_CACHE_PATH` uses `~` which Python doesn't expand, or model hasn't been downloaded yet | See [Embedding Model Cache](#embedding-model-cache) below |

### Embedding Model Cache

The agent uses `fastembed` with `sentence-transformers/all-MiniLM-L6-v2` for local CPU-based skill routing. By default fastembed caches models in `$TMPDIR/fastembed_cache`, which **macOS clears on every reboot**.

**One-time setup (requires VPN off to reach HuggingFace):**

```bash
# 1. Download the model (only needed once — VPN must be off)
cd backend/agent/
uv run python -c "
from fastembed import TextEmbedding
TextEmbedding('sentence-transformers/all-MiniLM-L6-v2')
print('Download complete')
"

# 2. Move the model to a persistent location
mkdir -p ~/.cache/fastembed
cp -r "$(python3 -c "import tempfile,os; print(os.path.join(tempfile.gettempdir(),'fastembed_cache'))")/models--qdrant--all-MiniLM-L6-v2-onnx" \
    ~/.cache/fastembed/

# 3. Set FASTEMBED_CACHE_PATH in backend/agent/.env
# Use an absolute path — tilde (~) is NOT expanded by Python's pathlib
echo "FASTEMBED_CACHE_PATH=$HOME/.cache/fastembed" >> .env
```

After this, the embedding model loads from `~/.cache/fastembed` on every run without needing a network connection.

> **Important:** Always use the expanded absolute path (e.g. `/Users/your-username/.cache/fastembed`) in `.env` — a leading `~` is treated as a literal directory name by Python and the model will not be found.

### Logs

The agent uses structured JSON logging (see [Structured JSON Logging](#structured-json-logging)). Every log line is a single-line JSON object with deployment metadata, request context, and skill context. Set log level via:

```bash
export LOG_LEVEL=DEBUG  # DEBUG, INFO, WARNING, ERROR
```

DEBUG records are silently buffered and only flushed to stdout when an ERROR occurs, providing full diagnostic context without runtime noise.

### LangSmith Tracing

LangGraph Platform auto-traces the whole turn (setup, summarize, follow-up/intent checks, reasoner, fallback, postprocess) as one root trace in `LANGSMITH_PROJECT`. The `skill_execution` subgraph is detached from that trace and recorded as its own root trace, routed by `TracingProjectRouter` (`agent_core/core/tracing.py`): each skill goes to `Okta_one_{category_name}` (`Okta_one_Uncategorized` if it has no category), and `eval_runs` / `organic_testers` traffic to the sandbox project. The main trace keeps `skill_execution` as a single leaf node. Check your LangSmith project dashboard for:
- One main trace per turn, plus one skill trace per skill run
- Token usage and latency per node
- Error traces with stack traces

Set `DISABLE_SELF_MANAGED_TRACING=true` to keep the skill subgraph inside the main trace instead (no per-category routing).

---

## External Dependencies

| Service | Usage |
|---------|-------|
| **AWS Bedrock** | Claude Sonnet 4.6 (skills/reasoner), Nova 2 Lite (router/followup/summarization), Guardrails |
| **Amazon Kendra** | Knowledge base retrieval for RAG-based skills |
| **MCP Servers** | Kendra, ServiceNow, Okta, Salesforce, custom internal APIs |
| **Auth0** | M2M JWT generation (client_credentials flow for MCP auth) |
| **AWS Secrets Manager** | DB credentials, API keys, Auth0 client secrets |
| **PostgreSQL (RDS)** | Skill configs, embeddings, utterances, agent metadata |
| **LangSmith** | Tracing, prompt management, observability |

---

## Further Reading

- [LangGraph Documentation](https://langchain-ai.github.io/langgraph/)
- [LangMem Documentation](https://langchain-ai.github.io/langmem/)
