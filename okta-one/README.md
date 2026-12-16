# okta-one

> Also known as **Dex**.

An AI assistant monorepo combining a Next.js frontend, FastAPI backend-for-frontend (BFF), and a LangGraph-powered AI agent. The system provides a conversational interface for users to interact with an intelligent, skills-based orchestrator.

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Integrations](#integrations)
- [Specialized Agents](#specialized-agents)
- [Repository Structure](#repository-structure)
- [Local Deployment](#local-deployment)
- [Testing](#testing)
- [Deployment](#deployment)
- [Code Style](#code-style)
- [Contributing](#contributing)
- [Support](#support)

## Overview

okta-one is a full-stack AI assistant platform that enables natural language interactions through a modern chat interface. The system uses a skills-based architecture where the AI agent can route requests to specialized capabilities, execute tools, and maintain conversational context.

Key features:
- Real-time streaming chat interface
- Skills-based AI orchestration with LangGraph
- Human-in-the-loop (HITL) approval gates for tool execution
- Intent classification with confidence-based routing
- Connector integrations via MCP (Model Context Protocol)

## Architecture

The system follows a three-tier architecture:

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Frontend  │────▶│     API     │────▶│    Agent    │
│  (Next.js)  │     │  (FastAPI)  │     │ (LangGraph) │
└─────────────┘     └─────────────┘     └─────────────┘
     :3000               :8000
```

**Agent Graph Flow:**
- Outer graph: `setup → summarize → followup_check → intent_check / reasoner → postprocess`
- Inner subgraph (per skill): `load_skill → retrieval → model_node ⟲ hitl_gate → execute_mcp_tool → collect_result`

Routing uses a fast path (≥0.82 confidence, single skill) for direct execution, otherwise the Reasoner handles parallel skill branches.

## Integrations

okta-one connects to various enterprise systems via MCP (Model Context Protocol) servers and OAuth-based connectors. These integrations enable the AI agent to query data and perform actions on behalf of users.

### Connector Integrations

The API layer manages OAuth token exchange and account linking for third-party applications:

| System | Status | Capabilities |
|--------|--------|--------------|
| **ServiceNow** | Available | Ticket creation, incident management, knowledge base search, escalation workflows |
| **Jira** | Available | Issue creation, project queries, status updates |
| **Google Workspace** | Available | Calendar access, document search |
| **Workday** | Planned | HR data retrieval, time-off requests, expense management |
| **Salesforce** | Planned | CRM queries, account lookups |
| **Okta** | Available | Identity management, user provisioning |

### MCP Server Connections

The agent connects to MCP servers for tool execution:

- **Amazon Kendra** — Knowledge base retrieval for RAG-based skills
- **ServiceNow MCP** — Ticket operations with HITL approval gates
- **Internal APIs** — Custom MCP servers for organization-specific tools

## Specialized Agents

okta-one orchestrates queries by routing to domain-specific agents (skills). Each agent specializes in a particular area and has access to relevant knowledge bases and tools.

| Agent | Domain | Description |
|-------|--------|-------------|
| **Pops** | HR / People Operations | Handles HR-related queries including benefits, policies, time-off requests, onboarding, and employee documentation. Connects to HR knowledge bases and can escalate to ServiceNow for complex requests. |
| **Expensepert** | Travel & Expenses | Manages expense-related questions including expense report submission, reimbursement policies, travel booking guidelines, and corporate card usage. |
| **Kota** | IT Support | Addresses IT and technical support questions such as VPN setup, password resets, software access, hardware requests, and troubleshooting guides. Routes to the IT knowledge base and can create ServiceNow tickets. |

### Multi-Agent Routing

When a user query spans multiple domains (e.g., "I need to submit an expense and also set up VPN"), the Reasoner orchestrates parallel execution across relevant agents and synthesizes a unified response.

## Repository Structure

| Directory | Stack | Purpose |
|-----------|-------|---------|
| `frontend/` | Next.js 15, TypeScript, Odyssey | Chat UI |
| `api/` | FastAPI 0.115+, Python 3.12, uv | BFF — auth, connectors, agent proxy |
| `backend/agent/` | LangGraph, Python 3.12, uv | Skills-based AI orchestrator |
| `libs/` | — | Shared libraries |

### Key Files

| File | Role |
|------|------|
| `backend/agent/graph.py` | Agent entrypoint — exports `compiled_graph` |
| `backend/agent/agent_core/graph/graph_builder.py` | Graph topology + routing functions |
| `backend/agent/agent_core/graph/state.py` | `AgentState` schema + reducer strategy docs |
| `backend/agent/agent_core/core/container.py` | Service wiring / dependency graph |
| `api/src/app/main.py` | FastAPI app entrypoint |
| `api/src/app/api/v1/routers/chat.py` | Chat streaming endpoint |
| `frontend/src/app/(dashboard)/_components/Chat.tsx` | Chat UI component |

## Local Deployment

The supported local environment mirrors the deployed service topology. The
frontend runs natively for Next.js hot reload; the API, LangGraph agent, Redis,
Postgres, and MCP servers run in one Docker Compose network managed by
[`scripts/dev-local.sh`](./scripts/dev-local.sh). Do not start
[`scripts/docker-compose.local.yml`](./scripts/docker-compose.local.yml)
directly because the launcher prepares credentials, secrets, models, schema,
and local MCP URLs first.

### Services and Ports

| Service | Local URL | Runtime |
|---------|-----------|---------|
| Frontend | <http://localhost:3000> | Native Next.js with HMR |
| API | <http://localhost:8000/docs> | Docker, source mounted with reload |
| Agent | <http://localhost:2024> | Docker, source mounted with reload |
| Kendra MCP v1 | <http://localhost:8080/kendra/mcp> | Docker/ECR |
| Kendra MCP v2 | <http://localhost:8082/kendra/v2/mcp> | Docker/ECR |
| Web Search MCP | <http://localhost:8081/websearch/mcp> | Docker/ECR |
| ServiceNow MCP | <http://localhost:8084/servicenow/mcp> | Docker/ECR |
| Workday MCP | <http://localhost:8085/workday/mcp> | Docker/ECR |
| Redis | `localhost:6379` | Docker |
| Postgres/pgvector | `localhost:5433` | Docker; database `agent` |
| Dex MCP endpoint | <http://localhost:8000/mcp> | Served by the api container (`MCP_ENABLED=true`) |

MCP inbound authentication is disabled locally. The agent still obtains and
forwards category and connector tokens, preserving the production call path.

### Prerequisites

- macOS with the corporate VPN/SWG connected
- Docker Desktop
- Node.js 22.23.4+, npm 10+, Python 3.12+, and `uv` (`brew install uv`)
- AWS CLI v2 and `psql` (`brew install awscli libpq && brew link --force libpq`)
- Access to both AWS accounts below through AWS SSO

| Purpose | AWS account | Typical profile |
|---------|-------------|-----------------|
| API/agent images, Bedrock, application secrets, Aurora | `814562774165` | `DeveloperReadOnly-814562774165` |
| MCP images, Kendra search, FastEmbed model | `050752611625` | `PowerUser-050752611625` |

Profile names may differ; `make local-ada` lists your profiles, suggests the
one whose `sso_account_id` matches (press Enter to accept, or type a number),
and checks that each choice points at the right account. `~/.local/bin` (for
`docker-credential-ocm`) and your Node.js `bin` directory must be on `PATH`.

### One-Time Installation

From the repository root:

```bash
make install
```

This installs `uv`, the AWS CLI, and `psql` with Homebrew if they are missing,
runs `npm install` for the workspaces, and creates the root `.venv` (Python
3.12) with the agent requirements. It is safe to re-run: healthy dependencies
are left alone, and a broken `.venv` (for example, after a Homebrew Python
upgrade) is rebuilt. Docker Desktop and Node.js 22.23.4+ must already be installed.

The root `.venv` is used by the launcher for model preparation, schema
management, and seeding; the application itself runs with the Python versions
baked into its Docker images.

If `npm install` fails with an Okta Artifactory authentication error:

```bash
export NPM_TOKEN="$(ocm auth artifactory)"
npm config set //artifactory.es.atko.services/artifactory/api/npm/npm-okta-master/:_authToken "$NPM_TOKEN"
npm config set //artifactory.es.atko.services/artifactory/api/npm/npm-okta-master/:always-auth true
npm whoami --registry=https://artifactory.es.atko.services/artifactory/api/npm/npm-okta-master/
```

Then run `make install` again.

### Start the Full Stack

No `.env` files are needed. With the VPN connected, from the repository root:

```bash
make install     # one time: host dependencies (see above)
make local-ada   # AWS SSO login for both accounts (re-run when the session expires)
make local-up    # starts everything in the background and returns the prompt
```

Open <http://localhost:3000>. Use `localhost`, not `127.0.0.1`: Okta only
accepts `http://localhost:3000/api/auth/callback` as the login redirect.

| Command | What it does |
|---------|--------------|
| `make install` | Installs or repairs host dependencies: brew tools, npm workspaces, root `.venv` |
| `make local-ada` | Logs in to both AWS accounts, verifies each account ID, and saves the two profile names (no credentials) to the gitignored `scripts/aws.env` |
| `make local-up` | Starts the full stack detached; the frontend logs to `.localdev/frontend.log` |
| `make local-up SEED=1` | Same, but first replaces the local skill tables with a fresh copy from dev Aurora (only `SEED=1` triggers this) |
| `make local-logs` | Follows frontend and backend logs; Ctrl+C stops following, not the stack |
| `make local-down` | Stops Next.js, log followers, and all containers |

`make local-up` runs [`scripts/dev-local.sh`](./scripts/dev-local.sh), which:

1. validates tools, Docker, npm dependencies, and the root `.venv` (pointing to
   `make install` if anything is missing);
2. prepares the corporate CA bundle and the spaCy model, and downloads the
   FastEmbed model from `s3://tdi-ai-engineering-artifacts/fastembed.zip` if it
   is not already cached (Hugging Face downloads fail behind the proxy);
3. validates both AWS accounts and exports separate application/MCP STS credentials;
4. fetches every secret from AWS Secrets Manager (below) and signs in to both ECR registries;
5. builds API/agent images and starts all Docker services;
6. creates or updates the local schema, seeds skills from dev Aurora when the
   local skill table is empty, and rewrites MCP URLs to local Compose service names;
7. waits for health checks and starts Next.js in the background.

`npm run dev:local` runs the same launcher in the foreground instead.

### Configuration and Secrets

All secrets come from AWS Secrets Manager at startup, using the application
profile unless noted:

| Values | Secret |
|--------|--------|
| `OKTA_CLIENT_ID`, `OKTA_CLIENT_SECRET`, `OKTA_PRIVATE_JWK`, `OKTA_PRINCIPAL_ID`, `OKTA_AGENT_PRIVATE_JWK`, `SESSION_SECRET`, `TOKEN_SECRET`, ServiceNow/Workday settings, connector resource indicators | `ai-platform-internal/dev/okta-one/api` |
| `LANGSMITH_API_KEY` | `ai-platform-internal/dev/okta-one/agent` |
| `GUARDRAIL_IDENTIFIER`, `GUARDRAIL_VERSION` | `okta-one/dev/agent/bedrock-guardrails-config` |
| Dev Aurora URL for seeding and schema sync | `okta-one/dev/db-app-team-credentials` |
| ServiceNow catalog credentials (MCP profile) | `servicenow-mcp/catalog-creds` |

Local login uses the same dev Okta app and session keys as the deployed dev
environment. Non-secret settings are committed in
[`scripts/local/api.defaults.env`](./scripts/local/api.defaults.env) and
[`scripts/local/agent.defaults.env`](./scripts/local/agent.defaults.env).

`api/.env` and `backend/agent/.env` are optional, gitignored overrides; any
value set there wins over the defaults and Secrets Manager. Use them for
per-developer settings such as `LANGSMITH_PROJECT=localdev-<name>`, or to test
a guardrail version before it is deployed. Never commit populated `.env` files
or private JWKs. To seed from a database other than dev Aurora, export
`DEV_DB_URL` before `make local-up SEED=1` (see
[`scripts/seed.env.sample`](./scripts/seed.env.sample)).

### Stop, Restart, and Reset

```bash
# Clean stop: native Next.js, log followers, and all containers
make local-down

# Restart while preserving Postgres data
make local-down && make local-up

# Refresh skills from dev Aurora (replaces the local skill tables)
make local-up SEED=1

# Reset Postgres completely; the next start seeds automatically
make local-down
docker volume rm okta-one-local-pgdata
make local-up
```

The environment-variable warnings printed by `make local-down` are harmless:
Compose parses the full file during `down` before the launcher exports temporary
AWS credentials and connector values. No containers are started with those
empty stop-time values.

### Dex as an MCP Server

The api serves Dex to MCP hosts at `/mcp`, for example Codex or MCP Inspector.
`MCP_ENABLED=true` turns it on; the local stack sets it. The MCP endpoint reads
the same Redis user records and calls the same agent as the web app, so answers
go through the same routing, guardrails and PII masking.

Hosts authenticate with OAuth. The api is the resource server, and the
dedicated Okta authorization server "[DEV] Okta One MCP" issues the tokens. The
settings are in [`scripts/local/mcp.defaults.env`](./scripts/local/mcp.defaults.env).
The endpoint accepts a token only when its client ID (`cid`) is in
`MCP_OAUTH_CLIENT_IDS`. The web session cookie does not authenticate `/mcp`.

The endpoint can also accept Cross App Access (XAA) tokens. With XAA, a gateway
such as LiteLLM gets the Dex token for the user, so the user does not sign in
to Dex. Set `MCP_XAA_ENABLED=true` and the `MCP_XAA_ISSUER`, `MCP_XAA_AUDIENCE`
and `MCP_XAA_CLIENT_IDS` values from the Okta configuration. Locally, XAA is on.
The gateway cannot reach `localhost`, so the AI agent "[DEV] Dex XAA Test Gateway"
stands in for it. Only tokens issued to that agent are accepted.

To connect a host with direct OAuth (local only):

1. Start the stack with `make local-up`.
2. Sign in once at <http://localhost:3000>. This creates your Dex user record.
   Without it, the MCP endpoint returns "sign in to Dex once" and no data.
3. Connect a host to `http://localhost:8000/mcp` with the Okta client ID
   `0oa14u7b6x0mcXsEI1d8`. The Okta app `Dex MCP (dev)` must list the host's
   redirect URI.

An XAA caller needs no Dex user record when `MCP_XAA_DELEGATION_ENABLED=true`.
The next section shows how.

#### XAA token flow

This flow shows one tool call, from a host to the tools that Dex calls. The
host (for example Claude or Codex) talks to LiteLLM. LiteLLM is an AI agent in
Okta, backed by an app that the user signs in to. All Okta objects must be in
one Okta org.

| Okta object | Role | Dev value |
|-------------|------|-----------|
| Gateway agent | LiteLLM's agent. It gets the Dex token for the user. | `[DEV] Dex XAA Test Gateway` (`wlp12g1h08nuiNVRu1d8`) |
| Okta org authorization server | Issues every ID-JAG. Runs the connector STS. | `https://ooo-ai.oktapreview.com` |
| OktaOne-AuthServer | Swaps an ID-JAG for a Dex, agent or category token. | `aus12tezmukuENKJC1d8` |
| OktaOne-Dex agent | Dex's identity. The api holds its private key. | `wlp12xditxkf8GWIi1d8` |
| Delegation link, gateway → Dex | Lets Dex exchange the token that the gateway sent. | — |

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant H as Host (Claude, Codex)
    participant GW as LiteLLM<br/>(gateway agent)
    participant Org as Okta org AS
    participant AS as OktaOne-AuthServer
    participant API as Dex api /mcp<br/>(OktaOne-Dex agent)
    participant AG as LangGraph agent
    participant T as Tools

    U->>H: Ask a question
    H->>GW: tools/call ask_dex

    rect rgb(237, 245, 255)
    Note over GW,AS: XAA into Dex (the gateway)
    GW->>Org: Token exchange: user ID token → ID-JAG, scope dex:ask
    Org-->>GW: ID-JAG
    GW->>AS: JWT Bearer: ID-JAG
    AS-->>GW: Dex token
    end

    GW->>API: tools/call, Bearer Dex token
    Note over API: Check iss, aud, signature, cid, dex:ask

    rect rgb(245, 241, 252)
    Note over API,AS: Dex acts for the user (subject = Dex token)
    API->>Org: Token exchange → ID-JAG, scope oktaone.agent.access
    API->>AS: JWT Bearer: ID-JAG
    AS-->>API: Agent token
    API->>Org: Connector STS → ServiceNow and Workday tokens
    Org-->>API: Connector tokens, stored under a ref_id
    end

    API->>AG: Start the run: Bearer agent token, ref_id

    rect rgb(240, 250, 240)
    Note over AG,T: The agent calls tools
    AG->>API: /auth/resolve-agent-token (category)
    API-->>AG: Category token, minted from the Dex token
    AG->>API: /auth/resolve-token (ref_id, connector)
    API-->>AG: ServiceNow or Workday token
    AG->>T: ServiceNow, Workday MCP: Bearer agent token + X-App-Token
    AG->>T: UDP RAG: Bearer agent token
    AG->>T: Kendra: Auth0 machine token
    T-->>AG: Results
    end

    AG-->>API: Answer
    API-->>GW: Answer
    GW-->>H: Answer
```

The tokens in the flow:

| Token | Issuer | `aud` | `cid` | Scope | Checked by |
|-------|--------|-------|-------|-------|------------|
| ID-JAG | Okta org AS | OktaOne-AuthServer | The requester | The requested scope | OktaOne-AuthServer only |
| Dex token | OktaOne-AuthServer | `https://api.one.<env>.atko.ai/mcp` | Gateway agent | `dex:ask` | Dex api `/mcp` |
| Agent token | OktaOne-AuthServer | `https://one.<env>.atko.ai` | OktaOne-Dex | `oktaone.agent.access` | LangGraph agent, api broker endpoints, ServiceNow, Workday and UDP RAG MCP |
| Category token | OktaOne-AuthServer | The category URL | OktaOne-Dex | `oktaone.<category>.access` | The category gate in the agent |
| Connector token | ServiceNow or Workday, through Okta STS | — | — | — | ServiceNow or Workday API (sent as `X-App-Token`) |

Rules of the flow:

- The subject (`sub`, `uid`) of every token is the user.
- Every token that Dex mints has `act` = OktaOne-Dex, then the gateway agent.
- Dex never sees the ID-JAG. It trusts only the final token from OktaOne-AuthServer.
- The subject of Dex's exchanges is the Dex token. Okta refuses the agent token
  as a subject, because no delegation link covers it.
- The api keeps the MCP caller state in its own Redis key, `okta1:mcp:<uid>`.
  The key expires with the Dex token. The web user record does not change.
- Each agent token has its own binding, `okta1:mcp:agent:<token hash>`. The
  broker accepts an agent token only through its binding. A run keeps working
  when a later call mints a new agent token.
- The api accepts the agent token only on `/auth/resolve-token` and
  `/auth/resolve-agent-token`.
- Kendra uses an Auth0 machine token. It never receives a user token.
- To stop all XAA access at once, set the gateway agent's resource connection
  to Dex to **Inactive** in Okta.
- Incomplete MCP settings do not stop the api or the agent. The service logs
  an error and turns off only that part: `/mcp`, XAA delegation or the agent
  token check.

Settings for each receiver:

| Service | Settings |
|---------|----------|
| api | `MCP_XAA_ENABLED`, `MCP_XAA_ISSUER`, `MCP_XAA_AUDIENCE`, `MCP_XAA_CLIENT_IDS`, `MCP_XAA_DELEGATION_ENABLED`, `MCP_AGENT_TOKEN_AUDIENCE` |
| LangGraph agent | `MCP_AGENT_TOKEN_ISSUER`, `MCP_AGENT_TOKEN_AUDIENCE`, `MCP_AGENT_TOKEN_CLIENT_IDS`, `MCP_AGENT_TOKEN_SCOPE` |
| ServiceNow and Workday MCP (`ai-agents`) | `INBOUND_AUTH_FALLBACK_ISSUER`, `INBOUND_AUTH_FALLBACK_AUDIENCE`, `INBOUND_AUTH_FALLBACK_CLIENT_IDS`, `INBOUND_AUTH_FALLBACK_REQUIRED_SCOPE` |
| UDP RAG | `OKTA_ISSUER_FALLBACK`, `OKTA_AUDIENCE_FALLBACK` |

The endpoint has three tools:

- `ask_dex` sends a question and waits up to `MCP_INLINE_BUDGET_SECONDS` (45)
  for the answer.
- `ask_dex_status` returns the result of a run that took longer. The run
  continues in the agent after the request ends, so the answer is not lost.
- `dex_respond` answers or cancels a request that waits for input. It cannot
  submit an action: the user submits in the Dex web app.

### Component-Only Development

Use these commands only when the full integration topology is unnecessary:

```bash
# Frontend only (:3000)
cd frontend && npm run dev

# API only (:8000)
cd api && make start

# Agent CLI/evaluations (requires its dependencies and environment)
cd backend/agent
make chat
make chat-stream
make eval-local
make eval-flows
make eval-smoke
```

Component-only processes do not prepare AWS credentials, seed Postgres, start
MCP servers, or wire local service URLs. Stop them before running
`make local-up` to avoid port or Next.js lock conflicts.

### Troubleshooting

| Symptom | Resolution |
|---------|------------|
| `docker-credential-ocm: executable file not found` | Add `~/.local/bin` to `PATH`. |
| `npm: No such file or directory` at the end of `make local-up` | Add your Node.js `bin` directory (for example, nvm's) to `PATH`. |
| `uv not found`, `psql not found`, npm dependencies missing, or the root `.venv` is missing or broken | Run `make install`. |
| `Wrong AWS account`, or ECR, Secrets Manager, Bedrock, or Kendra returns `403` | Run `make local-ada` again and pick the profile for each account ID. |
| Login fails or you are sent back to the login page | Open <http://localhost:3000>, not `127.0.0.1`. |
| Agent returns only generic fallback answers | The skill tables are empty or stale; run `make local-up SEED=1` with the VPN connected. |
| FastEmbed model download fails | Check that the MCP profile can read `s3://tdi-ai-engineering-artifacts/fastembed.zip`; it is fetched only when `~/.cache/fastembed` has no usable model. |
| Next.js cannot acquire `frontend/.next/dev/lock`, or starts on `:3001` | Run `make local-down`, then `make local-up`. The stop helper terminates only this workspace's lock holder and log followers. |
| A service is unhealthy | Run `docker compose -f scripts/docker-compose.local.yml ps`, then `make local-logs` or `docker compose -f scripts/docker-compose.local.yml logs -f <service>`. |

## Testing

```bash
# API — integration tests hit real ASGI app, no mocks for DB/auth middleware
cd api && make test

# Agent — unit tests
cd backend/agent && uv run pytest tests/

# Frontend
cd frontend && npm test
```

## Deployment

okta-one deploys through the DevProd platform pipeline (Argo Workflows → ArgoCD → EKS) and is driven entirely by git: merging to `main` ships **dev**, a `vX.Y.Z-rcN` tag promotes **all** services to **uat**, and a `vX.Y.Z` tag promotes **all** services to **prod**. Frontend-only uat/prod uses `ui-v*` tags so api + agent stay on the last full `v*`.

See [`cicd/DEPLOYMENT.md`](./cicd/DEPLOYMENT.md) for the step-by-step dev/uat/prod guide (including how to check tags before cutting a new one, promoting a UAT RC to prod, a selective UAT release, hotfixes, and UI-only tags). For the full CI/CD contract and platform internals, see [`cicd/README.md`](./cicd/README.md).

### Analyse the Release Status of a Service

Use [`scripts/analyse-release-status.sh`](./scripts/analyse-release-status.sh) to see what is not yet released. Run this check before you cut a new tag.

```bash
git fetch --tags                  # the script reads local tags only
./scripts/analyse-release-status.sh [prefix] [count] [UAT|PROD]
```

All arguments are optional. The script identifies each argument by its value, so the order does not matter.

If you run the script with no arguments in a terminal, it shows a menu. Select the release (full release, `db`, `ui`, `agent` or `api`) and the environment (`UAT` or `PROD`) by number. Press Enter to accept the default. Without a terminal, for example in a pipe or a CI job, the script uses the defaults and does not wait for input.

| Argument | Meaning | Default |
|----------|---------|---------|
| `prefix` | The service: `db`, `ui`, `agent` or `api`. The script matches the tags `<prefix>-v*`. | None. The script uses the full release tags `v*` and compares the whole repo. |
| `count` | The maximum number of past tags to show. | `5` |
| `UAT` or `PROD` | `UAT` shows the tags with an `-rcN` suffix. `PROD` shows the tags without an `-rcN` suffix. | `UAT` |

The script does these things:

1. It lists the last `count` tags for the environment, newest first.
2. It compares the checked-out `HEAD` with the latest tag from step 1. It shows the commits and the changed files in the folder of the service.
3. When you give a prefix, it also compares the `sharedDirs` from `cicd/ci.yaml` (today `libs/`) with the same tag. The build of every service image uses this code.
4. When you give a prefix, it compares `cicd/ci.yaml` with the latest full `v*` tag for the same environment. A service tag does not deploy this file. Only a full `v*` tag deploys it.

| Prefix | Folder compared |
|--------|-----------------|
| None | The whole repo |
| `db` | `db/` |
| `ui` | `frontend/` |
| `agent` | `backend/agent/` |
| `api` | `api/` |

```bash
./scripts/analyse-release-status.sh              # last 5 UAT full-release tags and the changes in the whole repo since the latest one
./scripts/analyse-release-status.sh PROD         # the same check against the PROD full-release tags
./scripts/analyse-release-status.sh ui 5 UAT     # last 5 UAT tags for the UI and the changes in frontend/ since the latest one
./scripts/analyse-release-status.sh db 3 PROD    # last 3 PROD tags for the DB and the changes in db/ since the latest one
```

The comparison shows the commits that are unique to `HEAD` and the files that differ from the tag. The file list also shows files that the tag has and `HEAD` does not have, for example after a hotfix tag. The script lists uncommitted changes separately. The script prints all output directly and does not open a pager, so you can use it in a pipe or a CI job.

#### Release review list with Claude Code

[`scripts/release-review.md`](./scripts/release-review.md) is a Claude Code skill that uses this script. It makes a list of the changes since the latest tag, grouped by developer, that you can send to the developers for review. Each item has the commit hash and one or two lines about the change. Claude writes each description from the diff, not only from the commit subject.

To install the skill, copy it to your Claude Code skills folder:

```bash
mkdir -p ~/.claude/skills/release-review
cp scripts/release-review.md ~/.claude/skills/release-review/SKILL.md
```

Then run it in Claude Code from the repo root. The arguments are the same `prefix` and `UAT` or `PROD` values that the script uses:

```text
/release-review agent PROD    # changes in backend/agent/, libs/ and cicd/ci.yaml since the latest PROD tags
/release-review UAT           # changes in the whole repo since the latest UAT full-release tag
```

The skill does these things:

1. It fetches the tags and makes sure that `HEAD` is `origin/main`. If `HEAD` is on a different commit, it asks you before it continues.
2. It runs the script to get the base tag for each section. Each section keeps its own base tag. If the service has no tags for the environment, the skill uses the latest full `v*` tag.
3. It reads the diff of each commit in the paths of the section. It writes one bullet for each commit, grouped by developer. It tells you when a change has an effect on prod, for example a changed model or a flag that is now on.

For Studio, use [`.claude/skills/studio-release-review`](./.claude/skills/studio-release-review/SKILL.md). It is a project skill, so Claude Code picks it up when you open the repo; no install step. It compares `Studio/` (with its own `Studio/cicd/ci.yaml`) between a `studio-v*` tag and `origin/main`, and calls out Studio commits that also change `db/migrations/`, `backend/agent/` or `api/`.

```text
/studio-release-review PROD             # since the latest studio-vX.Y.Z tag
/studio-release-review UAT              # since the latest studio-vX.Y.Z-rcNN tag
/studio-release-review studio-v1.0.22   # since a given tag
```

## Code Style

### Python
- **Linting/Formatting:** ruff
- **Type checking:** mypy with strict mode
- Run `make format` before committing

### TypeScript
- **Linting:** ESLint
- **Formatting:** Prettier via `lint-staged`
- Runs automatically on commit via husky

### Commits
- Follow [Conventional Commits](https://www.conventionalcommits.org/) format
- Prefixes: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`
- Enforced by commitlint + husky

## Contributing

### Getting Started

1. Create a feature branch from `develop`:
   ```bash
   git checkout develop
   git pull origin develop
   git checkout -b feat/your-feature-name
   ```

2. Make your changes following the code style guidelines above.

3. Run tests and linting before committing:
   ```bash
   # Python
   cd api && make lint && make typecheck && make test
   cd backend/agent && uv run pytest tests/

   # Frontend
   cd frontend && npm test
   ```

4. Commit with a conventional commit message:
   ```bash
   git commit -m "feat: add new capability to agent"
   ```

5. Push and create a pull request against `develop`.

### Pull Request Guidelines

- PRs should target the `develop` branch
- Include a clear description of changes and motivation
- Ensure all CI checks pass
- Request review from relevant team members
- **Never force push** — use `git revert` to undo changes instead of rewriting history

### Branch Naming

- `feat/` — new features
- `fix/` — bug fixes
- `docs/` — documentation updates
- `refactor/` — code refactoring
- `test/` — test additions or fixes

### Agent Development Notes

When working on the agent:
- State fields use three reducer strategies: accumulate, last-write-wins (`_keep_latest`), or immutable-by-convention
- **Never store live LLM or MCP client objects in state** — they can't be pickled by the LangGraph checkpointer
- Test changes with `make eval-smoke` before submitting

## Support

- Check the [Engineering FAQ wiki](http://bit.ly/EngFAQ) for common questions
- Reach out on [#eng-release](https://okta.slack.com/archives/C7L27G2Q5) or [#eng-productivity](https://okta.slack.com/archives/C7LQ4U8T0) for assistance
