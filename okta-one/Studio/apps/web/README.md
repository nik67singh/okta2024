# Open Agent Platform - Web Frontend

React 19 + Next.js 15 web interface for the Open Agent Platform. This is the user-facing application where users configure agents, manage tools, create skills, and chat with agents in real time.

For the high-level architecture and project overview, see the [root README](../../README.md).

## Quick Start

```bash
cd apps/web

# Install dependencies
yarn install

# Copy and configure environment
cp .env.example .env.local
# Edit .env.local with your Okta, AWS, and deployment values

# Start development server (hot reload)
yarn dev
# http://localhost:3000

# Production build
yarn build && yarn start

# Lint and format
yarn lint:fix
yarn format
```

## Studio API Client Workflow

Studio frontend code should use the shared API client facade instead of calling
backend URLs directly from components.

```tsx
import { apiClient, type SkillResponse } from "@/lib/apiClient";

const skills = apiClient.skills.useList();
const created = await apiClient.skills.create(params);
```

The public client lives at `src/lib/apiClient.ts`. It wraps generated OpenAPI
TypeScript under `src/lib/generated/studio/**`, but app code should not import
generated files directly. Generated files are internal implementation detail and
are ignored by git.

### Updating the OpenAPI spec and generated client

When backend routes, request bodies, response shapes, or OpenAPI tags change:

```bash
# 1. Start the FastAPI backend first so openapi.json is available.
yarn backend-local

# 2. In another shell, fetch the current OpenAPI snapshot.
cd apps/web
yarn api:spec

# 3. Generate the TypeScript client from the committed spec snapshot.
yarn api:generate
```

You can also run the scripts from `Studio/`:

```bash
yarn workspace @open-agent-platform/web api:spec
yarn workspace @open-agent-platform/web api:generate
```

Commit the updated `openapi/ai-studio.openapi.json` when the backend contract
changes. Do not commit `src/lib/generated/studio/**`; CI and local checks run
`api:generate` before lint, tests, and builds.

### API client rules

- Components import from `@/lib/apiClient` only.
- Do not hardcode Studio API paths, query params, cookies, bearer tokens, or
  security headers in UI code.
- Add or expose generated model types through `src/lib/apiClient.ts` when a
  screen needs them.
- Keep generated Orval functions behind the `src/lib/studioApi/**` facade.
- Browser requests go through `/api/studio/**`, where the Next.js proxy handles
  backend routing and authentication forwarding.

## Project Structure

```
apps/web/
├── src/
│   ├── app/
│   │   ├── (app)/                    # Protected routes (authenticated)
│   │   │   ├── page.tsx              # Dashboard
│   │   │   ├── agents/page.tsx       # Agent management
│   │   │   ├── chat/page.tsx         # Chat interface
│   │   │   ├── tools/page.tsx        # Tool registration & discovery
│   │   │   ├── rag/page.tsx          # RAG collection management
│   │   │   └── skills/              # Skill builder & AI generation
│   │   ├── (auth)/                   # Auth pages (sign-in)
│   │   ├── api/                      # Next.js API routes
│   │   │   ├── auth/[...nextauth]/   # NextAuth handler (Okta)
│   │   │   ├── fastapi/             # Proxy routes to FastAPI backend
│   │   │   ├── studio/[...path]/    # OpenAPI client proxy to Studio FastAPI routes
│   │   │   ├── langgraph/           # LangGraph streaming proxy
│   │   │   └── oap_mcp/            # MCP server proxy
│   │   └── layout.tsx               # Root layout
│   ├── features/                    # Feature modules
│   │   ├── agents/                  # Agent CRUD, cards, forms
│   │   ├── chat/                    # Chat interface, streaming, thread management
│   │   ├── tools/                   # Tool registration, discovery, playground
│   │   ├── skills/                  # Skill builder, AI generation wizard
│   │   └── rag/                     # Collection & document management
│   ├── components/
│   │   ├── sidebar/                 # App navigation sidebar
│   │   └── ui/                      # Shadcn/Radix component library
│   ├── hooks/                       # Shared React hooks
│   ├── providers/                   # React context providers
│   │   ├── Auth.tsx                 # Authentication context
│   │   ├── Agents.tsx               # Agents context
│   │   ├── LLMModels.tsx            # LLM models context
│   │   └── MCP.tsx                  # MCP tools context
│   ├── lib/
│   │   ├── auth.ts                  # NextAuth configuration (Okta)
│   │   ├── apiClient.ts             # Public Studio API client facade
│   │   ├── studioApi/               # OpenAPI client facade + fetch mutator
│   │   ├── generated/studio/        # Generated OpenAPI TypeScript (gitignored)
│   │   ├── client.ts                # LangGraph client factory
│   │   ├── api-config.ts            # API endpoint configuration
│   │   └── environment/
│   │       └── deployments.ts       # LangGraph deployment resolution
│   ├── types/                       # TypeScript interfaces
│   └── middleware.ts                # Route protection
├── next.config.mjs
├── tailwind.config.js
└── package.json
```

## Key Features

| Feature             | Page               | Description                                                                          |
| ------------------- | ------------------ | ------------------------------------------------------------------------------------ |
| Agent Management    | `/agents`          | Create, edit, delete agents with LLM config (model, temperature, prompt, tools, RAG) |
| Chat                | `/chat`            | Real-time streaming chat with agents via LangGraph SDK                               |
| Tool Registry       | `/tools`           | Register MCP servers, discover tools, manage auth                                    |
| RAG Collections     | `/rag`             | Create document collections backed by Kendra                                         |
| Skills Builder      | `/skills`          | Build reusable agent capabilities with utterances and guardrails                     |
| AI Skill Generation | `/skills/generate` | Generate skills from natural language via Bedrock                                    |

## Tech Stack

| Library         | Version | Usage                               |
| --------------- | ------- | ----------------------------------- |
| Next.js         | ^15.3   | Framework, SSR, API routes          |
| React           | ^19     | UI library                          |
| TypeScript      | ~5.7    | Type safety                         |
| Tailwind CSS    | ^4      | Utility-first styling               |
| Shadcn/Radix    | Latest  | Accessible UI components            |
| Zustand         | ^5      | Client-side state management        |
| React Query     | ^5.62   | Server state, caching, invalidation |
| LangGraph SDK   | ^0.0.85 | Agent streaming, thread management  |
| NextAuth        | Beta    | OAuth2 / Okta authentication        |
| nuqs            | ^2.4    | URL query state management          |
| React Hook Form | ^7.51   | Form handling                       |
| Framer Motion   | ^12.7   | Animations                          |

## Environment Variables

```bash
# --- Okta / NextAuth ---
NEXTAUTH_URL=http://localhost:3000          # App base URL
NEXTAUTH_SECRET=<random-32-char-string>     # Session encryption key
OKTA_CLIENT_ID=<from Okta app>
OKTA_CLIENT_SECRET=<from Okta app>
OKTA_ISSUER=https://your-org.okta.com/oauth2/default

# --- API ---
NEXT_PUBLIC_BASE_API_URL=http://localhost:3000/api   # Frontend API base
FASTAPI_BASE_URL=http://localhost:8000               # FastAPI direct (server-side)
# In Docker Compose, use: FASTAPI_BASE_URL=http://api:8000

# --- LangGraph / LangSmith ---
NEXT_PUBLIC_DEPLOYMENTS='[]'                # JSON array of deployment configs
LANGSMITH_API_KEY=lsv2_...                  # Optional: LangSmith API key
NEXT_PUBLIC_LANGSMITH_API_KEY=              # Optional: client-side LangSmith key

# --- RAG ---
NEXT_PUBLIC_RAG_API_URL=http://localhost:8000

# --- MCP ---
NEXT_PUBLIC_MCP_SERVER_URL=                 # MCP server base URL (optional)
NEXT_PUBLIC_MCP_AUTH_REQUIRED=true           # Proxy MCP requests through auth layer

# --- AWS ---
AWS_REGION=us-west-2
AWS_ACCESS_KEY_ID=<your key>
AWS_SECRET_ACCESS_KEY=<your secret>
```

### Deployment Configuration

The `NEXT_PUBLIC_DEPLOYMENTS` variable defines available LangGraph deployments:

```json
[
  {
    "id": "okta-one",
    "deploymentUrl": "https://your-langgraph-deployment.example.com",
    "tenantId": "your-tenant-id",
    "name": "Production Agent",
    "isDefault": true,
    "defaultGraphId": "react_agent",
    "requiresApiKeys": false
  }
]
```

If not set, the app falls back to individual env vars: `NEXT_PUBLIC_OKTA_ONE_DEPLOYMENT_URL`, `NEXT_PUBLIC_LEGACY_DEPLOYMENT_URL`.

## API Proxy Routes

Frontend API calls go through Next.js proxy routes that add authentication
headers before forwarding to FastAPI. New Studio OpenAPI-backed code should use
`apiClient` and `/api/studio/**`; existing manual wrappers may still use
`/api/fastapi/**` while they are being migrated.

### Studio API Client Proxy

| Method | Route                   | Purpose                                           |
| ------ | ----------------------- | ------------------------------------------------- |
| \*     | `/api/studio/[...path]` | Shared proxy used by the generated Studio client. |

The browser never configures backend hostnames, auth headers, cookies, or
security tokens for this client. The generated fetch layer rewrites OpenAPI
paths to `/api/studio/**`, and the Next.js proxy forwards the request to the
FastAPI route with the required server-side authentication context.

### Agent Routes

| Method | Route                                | Proxies To                       |
| ------ | ------------------------------------ | -------------------------------- |
| GET    | `/api/fastapi/agents`                | `GET /api/agents`                |
| POST   | `/api/fastapi/agents`                | `POST /api/agents/create-config` |
| GET    | `/api/fastapi/agents/[id]`           | `GET /api/agents/{id}`           |
| PUT    | `/api/fastapi/agents/[id]`           | `PUT /api/agents/{id}`           |
| DELETE | `/api/fastapi/agents/[id]`           | `DELETE /api/agents/{id}`        |
| GET    | `/api/fastapi/agents/[id]/edit-data` | `GET /api/agents/{id}/edit-data` |

### Tool Routes

| Method | Route                         | Proxies To                 |
| ------ | ----------------------------- | -------------------------- |
| GET    | `/api/fastapi/tools`          | `GET /api/tools`           |
| POST   | `/api/fastapi/tools`          | `POST /api/tools`          |
| PUT    | `/api/fastapi/tools/[id]`     | `PUT /api/tools/{id}`      |
| DELETE | `/api/fastapi/tools/[id]`     | `DELETE /api/tools/{id}`   |
| POST   | `/api/fastapi/tools/discover` | `POST /api/tools/discover` |

### Skill Routes

| Method | Route                                     | Proxies To                             |
| ------ | ----------------------------------------- | -------------------------------------- |
| GET    | `/api/fastapi/skills`                     | `GET /api/skills`                      |
| POST   | `/api/fastapi/skills`                     | `POST /api/skills`                     |
| GET    | `/api/fastapi/skills/[id]`                | `GET /api/skills/{id}`                 |
| PUT    | `/api/fastapi/skills/[id]`                | `PUT /api/skills/{id}`                 |
| POST   | `/api/fastapi/skills/generate`            | `POST /api/skills/generate`            |
| POST   | `/api/fastapi/skills/generate-prompt`     | `POST /api/skills/generate-prompt`     |
| POST   | `/api/fastapi/skills/generate-utterances` | `POST /api/skills/generate-utterances` |
| POST   | `/api/fastapi/skills/compare`             | `POST /api/skills/compare`             |
| GET    | `/api/fastapi/skills/[id]/tools`          | `GET /api/skills/{id}/tools`           |
| POST   | `/api/fastapi/skills/[id]/tools`          | `POST /api/skills/{id}/tools`          |
| GET    | `/api/fastapi/skills/[id]/prompt`         | `GET /api/skills/{id}/prompt`          |
| GET    | `/api/fastapi/skills/categories`          | `GET /api/skills/categories`           |

### Collection Routes

| Method | Route                                     | Proxies To                             |
| ------ | ----------------------------------------- | -------------------------------------- |
| GET    | `/api/fastapi/collections`                | `GET /api/collections`                 |
| POST   | `/api/fastapi/collections`                | `POST /api/collections`                |
| GET    | `/api/fastapi/collections/[id]`           | `GET /api/collections/{id}`            |
| PATCH  | `/api/fastapi/collections/[id]`           | `PATCH /api/collections/{id}`          |
| DELETE | `/api/fastapi/collections/[id]`           | `DELETE /api/collections/{id}`         |
| GET    | `/api/fastapi/collections/[id]/documents` | `GET /api/collections/{id}/documents`  |
| POST   | `/api/fastapi/collections/[id]/documents` | `POST /api/collections/{id}/documents` |

### Other Routes

| Method | Route                               | Purpose                    |
| ------ | ----------------------------------- | -------------------------- |
| GET    | `/api/fastapi/llm-models`           | List available LLM models  |
| GET    | `/api/fastapi/api/spaces`           | List organizational spaces |
| GET    | `/api/fastapi/api/datatypemappings` | Datasource field mappings  |
| POST   | `/api/fastapi/generate-prompt`      | AI-generate system prompt  |
| \*     | `/api/oap_mcp`                      | MCP server proxy           |

## Authentication Flow

1. User visits a protected page. Middleware (`src/middleware.ts`) checks for a NextAuth session.
2. If no session, user is redirected to `/signin`.
3. User clicks "Sign In" and is redirected to Okta's OAuth2 authorization endpoint.
4. After authentication, Okta redirects back with an authorization code.
5. NextAuth exchanges the code for tokens (access, ID, refresh) via the Okta token endpoint.
6. Tokens are stored in a secure session cookie (JWT strategy).
7. `AuthProvider` (`src/providers/Auth.tsx`) exposes session data via `useAuthContext()`.
8. API proxy routes extract `session.accessToken` and forward it as a Bearer token to FastAPI.

**Key files:**

- `src/lib/auth.ts` -- NextAuth configuration with Okta provider
- `src/providers/Auth.tsx` -- React context for auth state
- `src/components/AuthGuard.tsx` -- Protected route wrapper
- `src/middleware.ts` -- Next.js middleware for route protection

## Streaming Architecture

Chat streaming is handled by the `FGAStreamProvider` in `src/features/chat/providers/FGAStream.tsx`:

```
FGAStreamProvider
├── Resolves deployment URL from env config
├── Creates LangGraph client (authenticated)
└── FGAStreamSession
    ├── useStream() hook (LangGraph SDK)
    ├── Thread creation with metadata (user, agent, title)
    ├── Message submission with configurable (tools, RAG, LLM settings)
    └── Callbacks: onCustomEvent, onThreadId, onError, onFinish
```

**State management for chat:**

- **Zustand store** (`src/features/chat/hooks/use-config-store.tsx`) -- persists agent configurations to localStorage
- **URL state** (nuqs) -- `threadId`, `agentId`, `sourceId`, `deploymentId`, `mode`
- **React Query** -- server-side data (agents, tools, collections)

## Building & Deploying

```bash
# Local production build
yarn build
yarn start

# Docker
docker build -f Dockerfile.dev -t oap-web:latest .
docker run -p 3000:3000 --env-file .env.local oap-web:latest
```

The Next.js config uses `output: "standalone"` for optimized container images.

## Testing

```bash
# Unit/component tests
yarn test

# Playwright E2E smoke/performance tests
yarn playwright install chromium
PLAYWRIGHT_START_SERVER=1 yarn test:e2e
```

Unit tests live under `tests/components` and run with Vitest/jsdom. Playwright tests live under `tests/e2e`; mock chat fixtures live under `tests/fixtures/chat/e2e`, and mock UDP RAG connector fixtures live under `tests/fixtures/udp-rag/e2e`.

The mock-backed UDP RAG suites live under `tests/e2e/udp-rag` and run in the default CI Playwright job. They exercise the real Add Data Source wizard and Create Collection form while mocking session and backend API dependencies. They do not cover live Okta login or server-side UDP RAG authorization.

The chat virtualization performance test uses `chat-mock.json` as a realistic seed payload, expands it to 1000 mixed-length messages in the harness, and asserts the DOM only mounts the virtualized visible rows. The live expert-agent test is skipped unless `PLAYWRIGHT_LIVE_STUDIO=1` is set.

## Troubleshooting

| Issue                      | Cause                            | Solution                                                                 |
| -------------------------- | -------------------------------- | ------------------------------------------------------------------------ |
| 401 from API calls         | JWT expired or missing           | Re-login; check `NEXTAUTH_SECRET` is set                                 |
| CORS errors                | Frontend/backend origin mismatch | Add frontend URL to `CORS_ORIGINS` in FastAPI                            |
| LangGraph connection fails | Deployment URL unreachable       | Verify `NEXT_PUBLIC_DEPLOYMENTS` config                                  |
| NextAuth redirect loop     | `NEXTAUTH_URL` mismatch          | Set `NEXTAUTH_URL` to match your app URL                                 |
| Chat not streaming         | Missing deployment config        | Check `NEXT_PUBLIC_DEPLOYMENTS` or `NEXT_PUBLIC_OKTA_ONE_DEPLOYMENT_URL` |
| Tools page empty           | FastAPI not running              | Start the backend at port 8000                                           |
