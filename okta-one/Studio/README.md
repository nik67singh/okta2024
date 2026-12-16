# Open Agent Platform

Enterprise AI agent management platform for building, deploying, and governing LangGraph agents without code.

## Problem Statement

Organizations building AI-powered workflows face a common set of challenges:

- **No centralized agent management** -- agents are scattered across teams with no unified way to create, configure, version, or retire them.
- **Unsafe tool integration** -- connecting LLMs to external services (APIs, databases, search) requires per-agent plumbing with no standard auth or discovery.
- **Technical barrier** -- configuring models, prompts, temperature, RAG sources, and guardrails requires developer involvement for every change.
- **No access control** -- there is no way to restrict which users can see or use which agents.
- **No audit trail** -- who changed what, when, and why is invisible.

Open Agent Platform (OAP) solves these by providing a single web interface where teams can build agents, attach tools and knowledge bases, define reusable skills, and govern access -- all backed by a PostgreSQL database, AWS services, and LangGraph for agent execution.

## Key Capabilities

- **Agent Management** -- Create and configure agents with LLM settings (model, temperature, system prompt), then chat with them in real time.
- **MCP Tool Integration** -- Register external services as MCP (Model Context Protocol) servers. OAP discovers available tools and lets you attach them to agents with secure credential storage.
- **RAG Collections** -- Manage document knowledge bases backed by AWS Kendra. Attach collections to agents for Retrieval-Augmented Generation.
- **Skills System** -- Define discrete, reusable agent capabilities. Each skill has its own tools, sample utterances, guardrails, and system prompt.
- **AI Skill Generation** -- Describe what you need in plain English; AWS Bedrock (Claude) generates skill scaffolds, prompts, and utterances.
- **Real-Time Chat** -- Stream responses from LangGraph deployments with full tool-call visibility and message history.
- **Access Control** -- Fine-grained authorization via OpenFGA. Control which users can see and use which agents.
- **Audit & Governance** -- Every create, update, and delete records who made the change and when. Soft deletes preserve history.

## Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                       OPEN AGENT PLATFORM                            │
│                                                                      │
│  ┌─────────────────────┐          ┌─────────────────────┐           │
│  │   Browser            │          │   Okta OAuth2        │           │
│  │   (React 19 /        │◄────────►│   (Identity)         │           │
│  │    Next.js 15)        │          └─────────────────────┘           │
│  └──────────┬───────────┘                                            │
│             │                                                        │
│     ┌───────▼───────────┐          ┌─────────────────────┐           │
│     │  Next.js API       │────────►│  FastAPI Backend     │           │
│     │  Routes (proxy)    │         │  (Python, async)     │           │
│     └───────┬───────────┘          └──────┬──────────────┘           │
│             │                             │                          │
│  ┌──────────▼──────────┐    ┌─────────────▼──────────────────┐      │
│  │  LangGraph SDK       │    │  PostgreSQL    AWS Bedrock     │      │
│  │  (streaming chat)    │    │  (RDS)         (Claude LLM)    │      │
│  │         │            │    │       │                        │      │
│  │         ▼            │    │       │   AWS Secrets Manager  │      │
│  │  LangGraph Deploy-   │    │       │   (tool credentials)   │      │
│  │  ment (AWS ELB)      │    │       │                        │      │
│  └──────────────────────┘    │       │   AWS Kendra (RAG)     │      │
│                              └───────┴────────────────────────┘      │
│                                                                      │
│  ┌──────────────────────────────────────────────────────────────┐    │
│  │  OpenFGA  (fine-grained access control per user / agent)     │    │
│  └──────────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────────┘
```

**Request flow**: Browser makes API calls to Next.js proxy routes (`/api/fastapi/*`), which add auth headers and forward to the FastAPI backend on port 8000. For chat, the browser connects directly to AWS-hosted LangGraph deployments via the LangGraph SDK.

## Tech Stack

| Layer         | Technology                       | Purpose                                   |
| ------------- | -------------------------------- | ----------------------------------------- |
| Frontend      | Next.js 15, React 19, TypeScript | UI framework, SSR, API proxy routes       |
| Styling       | Tailwind CSS 4, Shadcn/Radix     | Utility-first CSS, accessible components  |
| Client State  | Zustand, React Query, nuqs       | State management, server cache, URL state |
| Backend       | FastAPI, SQLAlchemy (async)      | REST API, async ORM                       |
| Database      | PostgreSQL (AWS RDS)             | Agents, tools, skills, collections        |
| Auth          | Okta OAuth2 + NextAuth           | Identity, JWT verification                |
| AI            | AWS Bedrock (Claude)             | Prompt generation, skill generation       |
| Knowledge     | AWS Kendra                       | Document retrieval (RAG)                  |
| Agent Runtime | LangGraph SDK                    | Agent orchestration, streaming            |
| Secrets       | AWS Secrets Manager              | DB passwords, tool credentials            |
| Authorization | OpenFGA                          | Fine-grained access control               |
| Deployment    | Docker, ECS Fargate, ECR         | Containerization, hosting                 |

## Key Domain Concepts

| Concept                  | Description                                                                                                                                |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------ |
| **Space**                | Organizational container that groups related agents.                                                                                       |
| **Agent**                | A configured LLM assistant with model settings, tools, and an optional RAG collection. Belongs to a Space.                                 |
| **LLM Config**           | Per-agent settings: model name, temperature, max tokens, system prompt. Stored as `question` and `answer` config types.                    |
| **Tool**                 | A registered MCP server (URL + auth method). Contains one or more discovered tool names. Auth credentials stored in Secrets Manager.       |
| **Collection**           | A document knowledge base. Contains references to Kendra indexes and datasources for RAG.                                                  |
| **Skill**                | A discrete, reusable agent capability with its own tools, sample utterances, guardrails, and system prompt. Used for orchestrator routing. |
| **LangGraph Deployment** | A remote execution environment (AWS ELB) where agents run. Configured via `NEXT_PUBLIC_DEPLOYMENTS`.                                       |

**Relationships:**

```
Space
└── Agent
    ├── LLM Config (model, temperature, prompt)
    ├── Tool bindings (MCP servers)
    └── Collection (RAG knowledge base)
        └── Documents (Kendra indexes)

Skill (independent entity)
├── Skill Tools (MCP server bindings)
├── Skill Utterances (sample user inputs)
├── Skill Category
└── Guardrail Config (PII, blocked topics, HITL)
```

## Data Flow

### Authentication

1. User clicks "Sign In" and is redirected to Okta OAuth2.
2. After login, Okta redirects back with an authorization code.
3. NextAuth exchanges the code for JWT tokens (access, ID, refresh).
4. JWT is stored in a secure session cookie.
5. Next.js middleware checks the session on every protected route.
6. API proxy routes extract the Okta ID token and forward it as `Authorization: Bearer <token>` to FastAPI.
7. FastAPI verifies the token's signature against Okta's JWKS endpoint and checks its issuer (`OKTA_ISSUER`) and audience (`OKTA_AUDIENCE`). Tokens that fail, or any request when these are not configured, are rejected.

### Agent Creation

1. User fills the "Create Agent" form (name, space, model, prompt, tools, collection).
2. Frontend POSTs to `/api/fastapi/agents/create-config`.
3. Next.js proxy adds the JWT and forwards to FastAPI.
4. FastAPI creates `Agent`, `AgentLLMConfig`, and `AgentToolConfig` rows in PostgreSQL.
5. If a system prompt is provided, FastAPI pushes it to LangSmith as a versioned prompt.
6. The new agent appears in the dashboard.

### Chat Streaming

1. User opens a chat page with URL params: `?agentId=X&sourceId=Y&deploymentId=Z`.
2. `FGAStreamProvider` resolves the deployment URL from environment config.
3. The LangGraph SDK `useStream` hook connects to the deployment.
4. On first message, a new thread is created via `client.threads.create()` with user/agent metadata.
5. The message is submitted to the LangGraph deployment with the agent's configurable (tools, RAG, LLM settings).
6. Responses stream back chunk-by-chunk. Tool calls and their results are rendered inline.
7. On completion, the sidebar refreshes to show the new thread.

### Skill Generation (AI-Assisted)

1. User enters a natural-language requirement (e.g., "I need a skill to search company docs and summarize findings").
2. Frontend POSTs to `/api/fastapi/skills/generate`.
3. FastAPI sends the requirement to AWS Bedrock (Claude 3.5 Sonnet) along with context about existing tools and skills.
4. Bedrock returns a structured JSON with skill definitions, tool suggestions, and implementation notes.
5. The user reviews, edits, and confirms. FastAPI creates `Skill`, `SkillToolConfig`, and `SkillUtterance` rows.
6. If fewer than 12 utterances were provided, Bedrock auto-generates additional ones.

## Getting Started

### Prerequisites

- Docker Desktop (recommended) or Node.js 22.23.4+ / Yarn and Python 3.11+
- PostgreSQL database (local or AWS RDS)
- AWS credentials with SSO profile (`aws sso login --profile okta-bt-genai-infra-dev`)
- Okta OAuth2 application configured with correct redirect URIs
- LangGraph deployment accessible (ELB URL)

### Quick Start

```bash
cd Studio

# 1. Copy and configure environment
cp .env.local.example .env.local
# Edit .env.local — fill in Okta, LangSmith, and deployment values

# 2. Ensure AWS session is active
aws sso login --profile okta-bt-genai-infra-dev

# 3. Start services
docker-compose -f docker-compose.dev.yml up --build -d

# 4. Verify
open http://localhost:3000   # Frontend
open http://localhost:8000/docs  # API Swagger
```

See **[Running the Application](#running-the-application)** for detailed instructions and troubleshooting.

For component-specific documentation:

- **Frontend**: [apps/web/README.md](./apps/web/README.md)
- **Backend**: [apps/api/README.md](./apps/api/README.md)

## Environment Variables (Overview)

| Category     | Key Variables                                                            | Configured In                    |
| ------------ | ------------------------------------------------------------------------ | -------------------------------- |
| Okta / Auth  | `OKTA_ISSUER`, `OKTA_CLIENT_ID`, `OKTA_CLIENT_SECRET`, `NEXTAUTH_SECRET` | `.env.local`, `apps/api/.env`    |
| AWS          | `AWS_REGION`, `AWS_PROFILE`                                              | Both                             |
| Database     | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_SECRET_NAME`                        | `apps/api/.env`                  |
| API          | `API_PORT`, `CORS_ORIGINS`, `FASTAPI_BASE_URL`                           | `apps/api/.env`, `apps/web/.env` |
| LangGraph    | `NEXT_PUBLIC_DEPLOYMENTS`, `LANGSMITH_API_KEY`                           | `apps/web/.env`                  |
| AI (Bedrock) | `BEDROCK_PROMPT_MODEL_ID`, `BEDROCK_SKILLS_MODEL_ID`                     | `apps/api/.env`                  |
| FGA          | `FGA_ENABLED`, `FGA_API_URL`, `FGA_STORE_ID`                             | `apps/api/.env`                  |
| MCP          | `NEXT_PUBLIC_MCP_SERVER_URL`, `NEXT_PUBLIC_MCP_AUTH_REQUIRED`            | `apps/web/.env`                  |

See the app-specific READMEs for complete variable documentation.

## Running the Application

### Local Development (Docker Compose — Recommended)

Docker Compose starts both the Next.js frontend and FastAPI backend as linked containers with hot-reload:

```bash
cd Studio

# Copy environment templates
cp .env.local.example .env.local      # Frontend secrets (Okta, LangSmith, etc.)
# Edit .env.local to fill in real values

# Start everything
docker-compose -f docker-compose.dev.yml up --build -d

# Follow logs
docker-compose -f docker-compose.dev.yml logs -f
```

| Service  | URL                        | Description                                       |
| -------- | -------------------------- | ------------------------------------------------- |
| Frontend | http://localhost:3000      | Next.js dev server (hot-reload via volume mounts) |
| Backend  | http://localhost:8000      | FastAPI with auto-reload                          |
| API Docs | http://localhost:8000/docs | Swagger UI                                        |

**What Docker Compose does:**

1. Builds the web container from `Dockerfile.dev` (Node 22 Alpine + yarn).
2. Builds the API container from `apps/api/Dockerfile` (Python 3.11-slim; pip wheels only, no apt).
3. Mounts `apps/web/src` and `apps/web/public` for frontend hot-reload.
4. Mounts `apps/api/` into the API container for live reload.
5. Mounts `~/.aws` (read-only) into the API container so it can access AWS services via SSO profile.
6. Creates a bypass middleware in the web container (disables auth for local dev).
7. The web container connects to the API container via Docker networking (`FASTAPI_BASE_URL=http://api:8000`).

**Prerequisites:**

- Docker Desktop running
- AWS SSO session active: `aws sso login --profile okta-bt-genai-infra-dev`
- `.env.local` filled with Okta/LangSmith/deployment values

### Local Development (Without Docker)

```bash
# Terminal 1: FastAPI Backend
cd Studio/apps/api
pip install -r requirements.txt
# Configure environment (copy apps/api/.env.example → .env and fill values)
./start.sh  # uvicorn on port 8000

# Terminal 2: Next.js Frontend
cd Studio/apps/web
yarn install
yarn dev    # Next.js on port 3000
```

### Rebuilding After Code Changes

```bash
# After Python dependency changes (requirements.txt)
docker-compose -f docker-compose.dev.yml build --no-cache api
docker-compose -f docker-compose.dev.yml up -d

# After Node dependency changes (package.json)
docker-compose -f docker-compose.dev.yml build --no-cache web
docker-compose -f docker-compose.dev.yml up -d

# Full rebuild (both services)
docker-compose -f docker-compose.dev.yml down
docker-compose -f docker-compose.dev.yml up --build -d
```

### Stopping

```bash
docker-compose -f docker-compose.dev.yml down       # Stop containers
docker-compose -f docker-compose.dev.yml down -v    # Stop + remove volumes
```

## Local UI Development: Docker DB + Backend, Local Web

Use this flow when you want to work on the Studio UI locally while keeping PostgreSQL and FastAPI in Docker.

### Start the backend and database

From the repo root:

```bash
npm run backend-local
```

This starts the Docker Postgres/pgvector database and the FastAPI backend, initializes the local schema, seeds sample local data, and verifies the key backend APIs.

| Service | URL |
| ------- | --- |
| FastAPI backend | http://localhost:8000 |
| API docs | http://localhost:8000/docs |
| Postgres | localhost:5433 |

Local database credentials:

```text
user: agent
password: localdev
database: agent
```

If you delete the DB container or volume, run `npm run backend-local` again. The script recreates the schema and seed data.

To intentionally reset the local DB:

```bash
docker compose -f docker-compose.local.yml down -v
npm run backend-local
```

### Start the frontend locally

In a second terminal, from the repo root:

```bash
npm run frontend-local
```

This verifies that the backend is reachable at `http://localhost:8000/health`, checks that `apps/web/.env.local` points to the local backend, and then runs the Next.js dev server in `apps/web`.

The UI runs at:

```text
http://localhost:3000
```

Make sure `apps/web/.env.local` contains the local backend URL:

```bash
FASTAPI_BASE_URL=http://localhost:8000
NEXTAUTH_URL=http://localhost:3000
NEXT_PUBLIC_BASE_API_URL=http://localhost:3000/api
NEXT_PUBLIC_RAG_API_URL=http://localhost:8000
```

### Files used by this local rig

| File | Purpose |
| ---- | ------- |
| `docker-compose.local.yml` | Local Postgres/pgvector and FastAPI containers. |
| `apps/api/Dockerfile.local` | Local FastAPI Docker image. |
| `apps/api/scripts/local/init_local_db.py` | Local schema creation and sample seed data. |
| `scripts/local/start-backend-local.sh` | Starts DB/API, initializes DB, and verifies backend APIs. |
| `scripts/local/start-frontend-local.sh` | Verifies backend health and starts local Next.js. |
| `package.json` | Adds `backend-local` and `frontend-local` scripts. |


### Local development with OpenSearch over SSM tunnel

```bash
# 1. Start SSM port forward:
aws ssm start-session --target <instance-id> \
  --document-name AWS-StartPortForwardingSession \
  --parameters "localPortNumber=9200,portNumber=9200"

# 2. Set environment:
export OPENSEARCH_USE_SSL=true
export OPENSEARCH_URL=https://localhost:9200

# 3. Start backend:
yarn backend-local
```

## Testing

Run Studio web tests from the `Studio` workspace root:

```bash
# Unit/component tests
yarn workspace @open-agent-platform/web test

# Browser smoke/performance tests
yarn workspace @open-agent-platform/web playwright install chromium
PLAYWRIGHT_START_SERVER=1 yarn workspace @open-agent-platform/web test:e2e
```

The web E2E suite includes mock-backed chat fixture and virtualization performance coverage. The live expert-agent test is skipped by default unless `PLAYWRIGHT_LIVE_STUDIO=1` is set.

The platform PR pipeline runs web format and lint with `make ci-web` (Node 22) on every PR that touches Studio. `next build` is gated by the web image validation (`apps/web/Dockerfile`), which runs in parallel with those checks. Unit tests and E2E are not part of that gate — run them locally per the commands above.

---

## Docker Image Configuration & BFF API Connectivity

This section documents exactly how the two Docker containers are built and how the Studio web container communicates with the Okta One BFF API (chat backend) vs. its own FastAPI backend.

### Services Overview

| Service | Container name          | Image source                       | Exposed port | Hot-reload mounts                   |
| ------- | ----------------------- | ---------------------------------- | ------------ | ----------------------------------- |
| `web`   | Studio Next.js frontend | Built from `Dockerfile.dev` (root) | `3000:3000`  | `apps/web/src/`, `apps/web/public/` |
| `api`   | Studio FastAPI backend  | Built from `apps/api/Dockerfile`   | `8000:8000`  | `apps/api/`                         |

### How Containers are Built

**`web` container (`Dockerfile.dev`)**

- Base image: `public.ecr.aws/docker/library/node:22.23.4-alpine`
- Installs Node 22, `aws-cli`, `python3`, `postgresql-client`
- Runs `yarn install` in `/app/web` then copies the Next.js source
- **Auth bypass for local dev:** `Dockerfile.dev` overwrites `web/src/middleware.ts` with a stub that always calls `NextResponse.next()` — Okta authentication is disabled inside Docker so the app is immediately accessible without Okta credentials
- Starts: `npx next dev --hostname 0.0.0.0`

**`api` container (`apps/api/Dockerfile`)**

- Python 3.11-slim, pip-installed from `requirements.txt`
- Mounts `~/.aws` (read-only) → `/root/.aws` so the running container can call AWS services using the host SSO profile (`okta-bt-genai-infra-dev`)
- Mounts `../backend/agent/.okta_token_cache.json` → `/root/.okta_token_cache.json` (read-write) for Okta refresh-token reuse across token refreshes during eval runs
- Starts via `uvicorn` with `--reload`

### Environment Variable Sources

Both containers load from **`.env.local`** (root of `Studio/`) via `env_file:`. Additional values can be set inline in the `environment:` block (these override `.env.local`).

```
Priority: environment: block  >  env_file: (.env.local)
```

### `web` → `api` Connection (Container-to-Container)

The Next.js frontend never calls the Studio FastAPI backend directly from the browser. It uses **Next.js API proxy routes** (`/api/fastapi/*`). These server-side routes read `FASTAPI_BASE_URL` and forward requests with the user's JWT:

```
Browser → Next.js API route (/api/fastapi/agents, /api/fastapi/skills, …)
  → FASTAPI_BASE_URL/api/<resource>  (Studio FastAPI backend)
```

| Where                           | Value                                                                              |
| ------------------------------- | ---------------------------------------------------------------------------------- |
| Docker Compose (`environment:`) | `FASTAPI_BASE_URL=http://api:8000` — uses Docker internal hostname `api`           |
| Local dev (no Docker)           | `FASTAPI_BASE_URL=http://localhost:8000` (default fallback in each route file)     |
| Deployed (EKS)                  | Set via Kubernetes secret `okta-one-studio-web-config` to the internal service DNS |

Docker places both containers on the same network, so `http://api:8000` resolves correctly inside the `web` container without going through the host.

### `api` → Okta One BFF API Connection (Eval routes)

For running skill routing evaluations, the Studio **FastAPI backend** (`api` container) calls the **Okta One BFF** — the chat API that sits in front of the LangGraph agent. This is the "api way" eval path.

```
Studio api container
  → LANGGRAPH_EVAL_URL/api/v1/langgraph/threads/runs/chat
  → Okta One BFF (https://api.one.dev.atko.ai)
  → LangGraph Agent (AWS ELB)
```

| Env var                             | Set to                            | What it controls                                                                                          |
| ----------------------------------- | --------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `LANGGRAPH_EVAL_URL`                | `https://api.one.dev.atko.ai/api` | Base URL for the Okta One BFF; used by `eval_routes.py` `_bff_url()` to build `/api/v1/langgraph/*` paths |
| `LANGGRAPH_EVAL_OKTA_CLIENT_ID`     | (from `.env.local`)               | Okta app client ID for obtaining agent auth tokens                                                        |
| `LANGGRAPH_EVAL_OKTA_CLIENT_SECRET` | (from `.env.local`)               | Okta app client secret                                                                                    |
| `LANGGRAPH_EVAL_OKTA_ISSUER`        | Defaults to `OKTA_ISSUER`         | Token endpoint issuer                                                                                     |

**Auth flow for eval calls to BFF:**

1. The browser holds the caller's own `okta1_session` cookie for Okta One. The Next proxy relays it to the Studio API on the eval routes that need it (`run-routing`, `rerun`, feedback).
2. `eval_routes.py` forwards that cookie to the BFF (`_bff_cookie_headers`). No access token is ever put in a request body, query string or URL: the BFF's bearer adapter rejects Studio-issued tokens anyway.
3. The BFF validates the session, injects per-user context, and proxies the run to LangGraph.
   **Skill pinning:** Eval runs optionally include `pinned_skill_ids` in the BFF request body, which forces the agent to route to specific skills regardless of embedding similarity. This field is ignored by the production chat flow if omitted.

### `api` → AWS Services

The `api` container accesses AWS directly using the host SSO profile:

| AWS Service     | Purpose                                 | Configured via                                             |
| --------------- | --------------------------------------- | ---------------------------------------------------------- |
| Secrets Manager | Fetch RDS password for `DB_SECRET_NAME` | `AWS_PROFILE=okta-bt-genai-infra-dev`, `~/.aws` mount      |
| RDS PostgreSQL  | Agents, tools, skills DB                | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_SECRET_NAME` env vars |
| Bedrock         | Prompt/skill generation (Claude)        | `AWS_REGION`, `AWS_PROFILE`, `BEDROCK_*_MODEL_ID`          |
| Kendra          | RAG collection management               | Agent-managed via Studio UI                                |

**Database mode toggle:**

| `USE_LOCAL_DB` | DB used          | Connection config                                                                        |
| -------------- | ---------------- | ---------------------------------------------------------------------------------------- |
| `0` (default)  | AWS RDS          | `DB_HOST` + `DB_SECRET_NAME` via Secrets Manager                                         |
| `1`            | Local PostgreSQL | `LOCAL_DB_HOST:LOCAL_DB_PORT/LOCAL_DB_NAME` (default: `host.docker.internal:5433/agent`) |

`host.docker.internal` resolves to the host machine from inside Docker, allowing the container to reach a PostgreSQL instance running locally.

### Summary: All Connection Paths

```
Browser
  ├─ /api/fastapi/* → web container (Next.js API route)
  │                      └─ FASTAPI_BASE_URL (http://api:8000) → api container (Studio FastAPI)
  │                             ├─ /api/agents, /api/skills, etc. → RDS PostgreSQL (AWS)
  │                             ├─ /api/bedrock/* → AWS Bedrock (Claude)
  │                             └─ /api/eval/* → LANGGRAPH_EVAL_URL (https://api.one.dev.atko.ai/api)
  │                                                 └─ /api/v1/langgraph/* → Okta One BFF
  │                                                                             └─ LangGraph Agent (AWS ELB)
  └─ LangGraph SDK (streaming chat) → NEXT_PUBLIC_DEPLOYMENTS[*].url → LangGraph Platform (AWS ELB)
```

---

## Deployment

Studio ships through the same DevProd platform pipeline as the rest of
okta-one — driven by `Studio/cicd/ci.yaml` (the Studio-specific service
manifest) and deployed via ArgoCD + Argo Rollouts, not GitHub Actions. See
the root `cicd/README.md` for how that pipeline works, and `Studio/cicd/
ci.yaml`'s inline comments for Studio-specific wiring (hostnames, DB
connection, OpenFGA, service-account/IAM setup per environment).

**Release tags and DB migrations.** Studio deploys to uat/prod on
`studio-vX.Y.Z-rcN` / `studio-vX.Y.Z` tags. Studio has no migrations of its
own: its tables are okta-one migrations in `db/migrations/versions/` (the
shared `agent` DB), and they reach uat/prod only on an okta-one `db-v*` (or
full `v*`) tag. A `studio-v*` release is **blocked** if its commit has `agent`-DB
migrations that the env hasn't applied, so ship okta-one `db-v*` first. See
[`cicd/DEPLOYMENT.md`](../cicd/DEPLOYMENT.md#studio-releases-and-the-shared-db).

An earlier GitHub Actions-based deploy path to a standalone `langsmith-new`
EKS cluster has been retired (see BTGAI-2798 / BTGAI-2791) — it was already
superseded by the platform pipeline above and Studio no longer references it
anywhere in this repo. (The `langsmith-new` cluster name still appears in
the unrelated root `api.yml`/`frontend.yml` workflows for okta-one's own
deploy path — that's a separate, not-yet-retired path outside Studio's
scope.)

---

## Known Issues & Post-Deployment Troubleshooting

### 1. AWS SSO Session Expired

**Symptom:** API returns 500 errors; logs show `ExpiredTokenException` or `UnrecognizedClientException` from Secrets Manager / Bedrock / Kendra.

**Fix:**

```bash
aws sso login --profile okta-bt-genai-infra-dev
# Then restart the API container
docker-compose -f docker-compose.dev.yml restart api
```

**In ECS:** The task role handles credentials automatically. If errors persist, verify the `taskRoleArn` has permissions for `secretsmanager:GetSecretValue`, `bedrock:InvokeModel`, and `kendra:Query`.

---

### 2. Database Connection Failures

**Symptom:** API fails to start or returns 500; logs show `OperationalError: could not connect to server` or `password authentication failed`.

**Causes & Fixes:**

| Cause                                       | Fix                                                                                                                           |
| ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Wrong `USE_LOCAL_DB` value                  | Set `USE_LOCAL_DB=1` for local PostgreSQL, `0` for AWS RDS                                                                    |
| AWS Secrets Manager can't fetch DB password | Ensure SSO session is active and `DB_SECRET_NAME` is correct                                                                  |
| RDS security group blocks access            | Whitelist ECS task security group or local IP in RDS inbound rules                                                            |
| Local PostgreSQL not running                | Start with `docker run -d -p 5433:5432 -e POSTGRES_USER=agent -e POSTGRES_PASSWORD=localdev -e POSTGRES_DB=agent postgres:15` |
| SSL required by RDS but not configured      | The API auto-enables SSL for AWS RDS connections; ensure `sslmode=require` is supported by the driver                         |

---

### 3. LangGraph Deployment Unreachable

**Symptom:** Chat page shows "Failed to connect" or streaming hangs; API proxy returns 502/504.

**Causes & Fixes:**

| Cause                                   | Fix                                                                              |
| --------------------------------------- | -------------------------------------------------------------------------------- |
| `NEXT_PUBLIC_DEPLOYMENTS` has wrong URL | Verify the ELB URL is reachable: `curl -s <deployment-url>/ok`                   |
| LangGraph Platform is down              | Check the EKS pods backing the ELB target group                                  |
| Tenant ID mismatch                      | Ensure `tenantId` in deployment config matches the LangGraph workspace           |
| `LANGSMITH_API_KEY` missing or expired  | Regenerate in LangSmith and update in Secrets Manager / `.env.local`             |
| Network/VPC isolation                   | ECS tasks must be in a VPC that can reach the LangGraph ELB (same VPC or peered) |

---

### 4. Authentication Failures (Okta / NextAuth)

**Symptom:** Sign-in redirects loop endlessly, or API returns 401 "Invalid token".

**Causes & Fixes:**

| Cause                          | Fix                                                                                                           |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------- |
| `OKTA_ISSUER` not set (API)    | API fails closed: every authenticated request is rejected. Set `OKTA_ISSUER` and `OKTA_AUDIENCE` (= client ID) |
| `NEXTAUTH_URL` wrong           | Must match the actual URL users see (e.g., `http://localhost:3000` locally, or the public ALB domain in prod) |
| `NEXTAUTH_SECRET` mismatch     | If changed after sessions were issued, all sessions invalidate. Users must re-login                           |
| Okta app callback URL mismatch | The Okta app must list `<NEXTAUTH_URL>/api/auth/callback/okta` as an allowed redirect                         |
| Clock skew                     | JWT validation fails if server clock is >5 min off. ECS uses NTP automatically; local Docker may drift        |

---

### 5. CORS Errors in Browser Console

**Symptom:** Browser console shows `Access-Control-Allow-Origin` errors on API calls.

**Fix:** Ensure `CORS_ORIGINS` in the API environment includes the frontend origin:

```
CORS_ORIGINS=http://localhost:3000
```

In production, set it to the public domain of the frontend (e.g., `https://studio.yourcompany.com`).

---

### 6. MCP Tool Discovery Fails

**Symptom:** Registering a new tool shows "Failed to discover tools" or returns empty tool list.

**Causes & Fixes:**

| Cause                                           | Fix                                                                              |
| ----------------------------------------------- | -------------------------------------------------------------------------------- |
| MCP server URL not reachable from API container | Test connectivity: `docker-compose exec api curl <mcp-url>`                      |
| MCP server requires auth but creds missing      | Store creds in AWS Secrets Manager (secret name referenced in Tool registration) |
| MCP server responds with non-JSON               | Ensure the server implements the MCP protocol `/list-tools` endpoint correctly   |

---

### 7. Bedrock / AI Features Return Errors

**Symptom:** Prompt generation or skill generation fails with `AccessDeniedException` or `ValidationException`.

**Causes & Fixes:**

| Cause                                | Fix                                                                                     |
| ------------------------------------ | --------------------------------------------------------------------------------------- |
| Bedrock model not enabled in region  | Enable the model in AWS Bedrock console (Model access page)                             |
| IAM role lacks `bedrock:InvokeModel` | Add the permission to the ECS task role or local user/role                              |
| Wrong model ID                       | Check `BEDROCK_PROMPT_MODEL_ID` and `BEDROCK_SKILLS_MODEL_ID` match available model IDs |
| Request too large                    | Claude has a 200k token context limit; reduce input size                                |

---

### 8. OpenFGA (Access Control) Not Filtering Agents

**Symptom:** All agents visible regardless of FGA rules, or no agents visible even for admin users.

**Causes & Fixes:**

| Cause                          | Fix                                                                 |
| ------------------------------ | ------------------------------------------------------------------- |
| `FGA_ENABLED=false` in API env | Set to `true` and restart                                           |
| FGA API URL unreachable        | Ensure `FGA_API_URL` is set and the FGA service is running          |
| No permissions configured      | Use `python fga_manager.py grant --user <email> --agent <agent_id>` |
| Cache stale (10-min TTL)       | Wait for cache expiry or restart the API container                  |

---

### 9. Docker Build Failures

**Symptom:** `docker-compose up --build` fails during image build.

**Common causes:**

| Error                                       | Fix                                                                                                                                                                              |
| ------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `yarn install` fails with lockfile conflict | Delete `yarn.lock` and `node_modules`, rebuild                                                                                                                                   |
| `pip install` fails on C extensions         | All deps in `requirements.txt` use manylinux wheels — rebuild with network access to PyPI. On exotic platforms, install gcc locally or use `docker build --platform linux/amd64` |
| Platform mismatch (ARM vs AMD64)            | On Apple Silicon, build with `--platform linux/amd64` for ECS compatibility                                                                                                      |
| Disk space                                  | Run `docker system prune -a` to free space                                                                                                                                       |

---

### 10. Hot-Reload Not Working

**Symptom:** Code changes in `apps/web/src/` or `apps/api/` don't reflect in the running container.

**Causes & Fixes:**

| Cause                          | Fix                                                                                                                                |
| ------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- |
| Volume not mounted correctly   | Check `docker-compose.dev.yml` volume paths match your local structure                                                             |
| File outside mounted directory | Only `apps/web/src`, `apps/web/public`, and `apps/api/` are mounted. Changes to `node_modules` or `package.json` require a rebuild |
| Next.js cache stale            | Delete `.next` folder: `docker-compose exec web rm -rf .next && docker-compose restart web`                                        |
| Python import cache            | Uvicorn `--reload` should pick up changes automatically; restart API container if not                                              |

---

### 11. ECS Task Fails to Start (CrashLoopBackOff)

**Symptom:** ECS task starts and immediately stops; `STOPPED` reason in task events.

**Causes & Fixes:**

| Cause                                     | Fix                                                                                                         |
| ----------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| Missing environment variable / secret     | Check CloudWatch logs for the error message. Verify all secrets in task definition exist in Secrets Manager |
| Port conflict                             | Ensure only port 3000 (web) or 8000 (api) is exposed and matches the ALB target group                       |
| Out of memory                             | Increase task `memory` in task definition (current: 2048 MB)                                                |
| Read-only filesystem without writable tmp | Add `mountPoints` for `/tmp` and `.next/cache` if using `readonlyRootFilesystem: true`                      |
| Image architecture mismatch               | Build with `--platform linux/amd64` — ECS Fargate requires x86_64                                           |

---

### 12. Eval Routes Fail (500 on `/api/eval/*`)

**Symptom:** Eval endpoints return 500 or timeout.

**Causes & Fixes:**

| Cause                                      | Fix                                                                           |
| ------------------------------------------ | ----------------------------------------------------------------------------- |
| `LANGGRAPH_EVAL_URL` not set               | Set it in API environment to the preview LangGraph deployment URL             |
| LangGraph preview deployment is down       | Check the ELB health and EKS pod status                                       |
| Agent auth token expired                   | The API mounts `.okta_token_cache.json` for agent auth; ensure it's refreshed |
| Skill IDs don't exist in target deployment | The eval routes pass `_pinned_skill_ids`; verify the skills are deployed      |

## FAQ

**Do I need the FastAPI backend?**
Yes. The backend manages agents, tools, skills, and collections in PostgreSQL, and provides AI features via Bedrock. It is required for all functionality except direct LangGraph chat.

**Can I use non-Okta authentication?**
Not without backend changes. The web app's NextAuth config is in `apps/web/src/lib/auth.ts`, but the FastAPI backend (`apps/api/auth.py`) only accepts Okta tokens: it verifies them against Okta's JWKS and requires the configured `OKTA_ISSUER` and `OKTA_AUDIENCE`. Another provider needs matching changes in `auth.py`.

**Can I use non-LangGraph agents?**
No. All agents must be LangGraph agents deployed to LangGraph Platform. OAP uses the LangGraph SDK for streaming and thread management.

**How do I set up Kendra for RAG?**
Create a Kendra index in the AWS console, then register it as a Collection in OAP via the RAG page. OAP queries Kendra through the FastAPI backend.

**How do I add a new MCP tool?**
Go to the Tools page, click "Register Tool", enter the MCP server URL and auth method. OAP discovers available tools via the MCP protocol and stores the registration in PostgreSQL.

**How do I control agent access?**
Set `FGA_ENABLED=true` in the API environment. Configure OpenFGA policies. Use the `fga_manager.py` CLI to grant or revoke user-agent permissions.

## Project Structure

```
open-agent-platform-ui/
├── apps/
│   ├── web/                # Next.js frontend (port 3000)
│   └── api/                # FastAPI backend (port 8000)
├── docker-compose.dev.yml  # Local development
├── Dockerfile.dev          # Dev container (both services)
├── ecs-task-definition.json
├── deploy-to-ecs.sh
├── turbo.json              # Monorepo build orchestration
└── package.json            # Yarn workspaces root
```
Semgrep Fixed Test
