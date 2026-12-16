# Open Agent Platform - Python API

FastAPI backend for the Open Agent Platform. Provides agent CRUD, tool registration, skill management, RAG collections, AI-powered generation (Bedrock), and fine-grained authorization (OpenFGA).

For the high-level architecture and project overview, see the [root README](../../README.md).

## Quick Start

```bash
cd apps/api

# Install dependencies
pip install -r requirements.txt

# Shared observability lib (structured logging + CloudWatch EMF metrics)
pip install --no-cache-dir ../../../libs/python/observability

# Copy and configure environment
cp .env.example .env
# Edit .env with your database, AWS, and Okta values

# Start development server
./start.sh
# http://localhost:8000

# Interactive API docs
# http://localhost:8000/docs   (Swagger UI)
# http://localhost:8000/redoc  (ReDoc)
```

### Using Docker

```bash
# From project root
docker-compose -f docker-compose.dev.yml up --build

# Or standalone
docker build -t oap-api:latest .
docker run -p 8000:8000 --env-file .env oap-api:latest
```

## Project Structure

```
apps/api/
├── main.py              # FastAPI app — all route handlers (~3600 lines)
├── database.py          # SQLAlchemy async models (15 tables)
├── config.py            # Environment config, AWS helpers
├── middleware/
│   └── fga_auth.py      # OpenFGA authorization middleware
├── fga_manager.py       # CLI tool for managing FGA permissions
├── requirements.txt     # Python dependencies
├── start.sh             # Dev server startup script
├── run_migration.py     # Database migration runner
├── Dockerfile           # Production container
└── .env.example         # Environment template
```

## Database Schema

PostgreSQL (AWS RDS) with async SQLAlchemy. All entities use UUID primary keys, soft deletes (`is_deleted`), and audit fields (`last_modified_user`, `last_modified_date`).

### Entity Relationship Diagram

```
Space
└── Agent
    ├── AgentLLMConfig (type: question | answer)
    │   └── model_name, prompt, model_config {temperature, max_tokens}
    ├── AgentToolConfig ──────► Tool
    │   └── injected_params        ├── mcp_server_name
    │                              ├── mcp_url
    │                              ├── tool_names[]
    │                              ├── auth_method
    │                              └── aws_secret_name
    └── DocumentCollections

Skill
├── SkillToolConfig ──────► Tool
│   └── injected_params
├── SkillUtterance
│   └── utterance_text, is_synthetic
├── SkillCategoryMapping ──► SkillCategory
│   └── is_primary
└── collection_id ──────► DocumentCollections

KendraIndex ──► DocumentCollections
KendraDataSources ──► KendraIndex
KendraSearchConfig ──► KendraIndex
```

### Tables

| Table | Key Fields | Purpose |
|-------|-----------|---------|
| `spaces` | space_name, space_description, is_active | Organizational grouping |
| `agents` | agent_name, space_id, collection_id, is_fga | Agent definitions |
| `agent_llm_configs` | agent_id, type, prompt, model_name, model_config | LLM settings per agent |
| `agent_tool_configs` | agent_id, tool_id, tool_name[], injected_params | Agent-tool bindings |
| `tools` | mcp_server_name, mcp_url, tool_names[], auth_method, aws_secret_name | MCP server registrations |
| `document_collections` | collection_name, status | RAG knowledge bases |
| `document_collection_details` | collection_id, datasource_type, datasource_url | Datasources within collections |
| `skills` | skill_name, status, priority, system_prompt_name, guardrail_config | Discrete agent capabilities |
| `skill_utterances` | skill_id, utterance_text, is_synthetic | Sample user inputs |
| `skill_tool_configs` | skill_id, tool_id, injected_params | Skill-tool bindings |
| `skill_categories` | category_name, category_description | Skill categorization |
| `skill_category_mappings` | skill_id, category_id, is_primary | Skill-category links |
| `agent_llm_available_models` | model_name, model_id | Available LLM model list |
| `kendra_indexes` | collection_id, kendra_index_id | Kendra index references |
| `kendra_data_sources` | kendra_index_id, datasource_id | Kendra datasource references |
| `kendra_search_configs` | kendra_index_id, llm_model, llm_prompt | Kendra search settings |
| `data_type_mappings` | datasource_type, datasource_field_name | Field mapping reference |

## Environment Variables

### Database

```bash
DB_HOST=your-rds-host.rds.amazonaws.com
DB_PORT=5432
DB_NAME=postgres
DB_SECRET_NAME=your-db-secret-name    # AWS Secrets Manager (preferred)
DB_USERNAME=postgres                   # Fallback if Secrets Manager unavailable
DB_PASSWORD=                           # Fallback if Secrets Manager unavailable
```

### AWS

```bash
AWS_REGION=us-west-2
AWS_PROFILE=your-profile               # For local development (uses ~/.aws/credentials)
```

### API

```bash
API_HOST=0.0.0.0
API_PORT=8000
DEBUG=true                              # Enables SQLAlchemy echo, verbose logging
CORS_ORIGINS=http://localhost:3000      # Comma-separated allowed origins
```

### Authentication (Okta JWT)

```bash
OKTA_ISSUER=https://your-org.okta.com/oauth2/default
OKTA_CLIENT_ID=your-client-id          # Used as audience for ID token validation
OKTA_AUDIENCE=                          # Override if validating access tokens with different aud
```

The API always validates JWT signatures against Okta's JWKS and fails requests closed when
the issuer or audience is unavailable. Deployed `dev`, `uat`, and `prod` instances also fail
startup when these settings are missing or invalid. Local database and test environments are
exempt so they can use their local authentication setup.

### Authorization (OpenFGA)

```bash
FGA_ENABLED=false                       # Set to true to enable FGA
FGA_API_URL=https://api.fga.dev
FGA_STORE_ID=your-store-id
FGA_CLIENT_ID=your-client-id
FGA_CLIENT_SECRET=your-secret
```

### AI Features (AWS Bedrock)

```bash
BEDROCK_PROMPT_MODEL_ID=us.anthropic.claude-haiku-5-5    # Fast model for prompts
BEDROCK_SKILLS_MODEL_ID=us.anthropic.claude-haiku-5-5    # Model for skill/topic/utterance gen
```

### Observability (LangSmith)

```bash
LANGCHAIN_API_KEY=your-key
LANGSMITH_WORKSPACE=your-workspace
LANGSMITH_ENDPOINT=https://api.smith.langchain.com   # Or self-hosted URL with /api/v1
```

## API Endpoints

### Health

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Basic health check |


### Agents

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/agents` | List agents (FGA-filtered if enabled) |
| POST | `/api/agents/create-config` | Create agent with LLM config, tools, collection |
| GET | `/api/agents/{agent_id}` | Get agent details |
| GET | `/api/agents/{agent_id}/edit-data` | Get agent + available models, tools, collections |
| PUT | `/api/agents/{agent_id}` | Update agent (diff-based) |
| DELETE | `/api/agents/{agent_id}` | Soft-delete agent and related configs |

### Tools

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/tools` | List all registered MCP servers |
| POST | `/api/tools/discover` | Discover tools from MCP server URL |
| POST | `/api/tools` | Register new MCP server |
| PUT | `/api/tools/{tool_id}` | Update tool config |
| DELETE | `/api/tools/{tool_id}` | Soft-delete tool |

### Collections (RAG)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/collections` | List all collections |
| POST | `/api/collections` | Create collection |
| GET | `/api/collections/{id}` | Get collection details |
| PATCH | `/api/collections/{id}` | Update collection |
| DELETE | `/api/collections/{id}` | Soft-delete collection |

### Skills

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/skills` | List all skills with tools and utterances |
| POST | `/api/skills` | Create skill (auto-generates utterances if < 12 provided) |
| GET | `/api/skills/{skill_id}` | Get skill details |
| PUT | `/api/skills/{skill_id}` | Update skill |
| DELETE | `/api/skills/{skill_id}` | Soft-delete skill |
| POST | `/api/skills/generate` | AI-generate skills from requirements (Bedrock) |
| POST | `/api/skills/compare` | Compare generated vs existing skills (semantic overlap) |
| POST | `/api/skills/generate-prompt` | AI-generate system prompt for skill |
| POST | `/api/skills/generate-utterances` | AI-generate sample utterances |
| POST | `/api/skills/extract-pdf` | Extract text from base64-encoded PDF |

### Skill Sub-Resources

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/skills/categories` | List skill categories |
| POST | `/api/skills/categories` | Create skill category |
| GET | `/api/skills/{id}/tools` | List tools attached to skill |
| POST | `/api/skills/{id}/tools` | Attach tool (with HITL flag, injected params) |
| DELETE | `/api/skills/{id}/tools/{tool_id}` | Detach tool from skill |
| GET | `/api/skills/{id}/utterances` | List sample utterances |
| POST | `/api/skills/{id}/utterances` | Add utterance |
| PATCH | `/api/skills/{id}/utterances/{utt_id}` | Edit utterance |
| DELETE | `/api/skills/{id}/utterances/{utt_id}` | Delete utterance |
| POST | `/api/skills/{id}/utterances/bulk-delete` | Atomically delete up to 500 utterances by ID |
| GET | `/api/skills/{id}/prompt` | Pull prompt from LangSmith |

#### Agent name availability

`HEAD /api/skills/name-exists?skill_name=Support` checks trimmed,
case-insensitive names: `200` means reserved and `404` means available.
`exclude_skill_id` excludes the current agent when renaming. Deleted names stay
reserved because database uniqueness includes deleted rows. Responses are not
cached. Availability is advisory; create and rename recheck under a transaction
lock so concurrent requests through these flows cannot claim the same name.

#### Utterance creation metadata

The `utterances` array in `GET /api/skills/{skill_id}` and `GET /api/skills`
includes the creator, creation timestamp, and last updater stored on each utterance row:

```json
{
  "utterance_id": "11111111-1111-1111-1111-111111111111",
  "utterance_text": "Reset my password",
  "created_by": "author@okta.com",
  "created_at": "2026-09-17T09:30:00Z",
  "last_updated_by": "editor@okta.com"
}
```

`created_by` is the stored creator identifier, typically an email or system
identifier. `created_at` is an ISO 8601 timestamp. Both fields are optional and
nullable in the response schema for compatibility with existing consumers.
Single-utterance PATCH and DELETE responses include the same metadata; a PATCH
preserves the original creator and creation timestamp, not the last editor's values.
`last_updated_by` is optional and nullable, and is returned unchanged as the stored
email or system identifier. A changed PATCH returns the current updater; a no-op
PATCH preserves the previous updater. Missing updater metadata does not fall back
to the creator or the agent-level updater.
The full-agent PUT currently replaces utterance rows, so these fields describe
the replacement rows after that operation, not historical authorship.

#### Delete an utterance

The ID-based delete endpoint requires ownership of the Expert Agent and deletes
one persisted utterance immediately. The deletion, agent audit update, and agent
embedding refresh commit together; a failure rolls back the deletion.

Send the utterance ID in the path, without a request body:

```http
DELETE /api/skills/{skill_id}/utterances/{utterance_id}
```

Missing utterances return `404`. Deletion by utterance text is not supported.
If a concurrent update holds a required lock, deletion returns `409` and rolls
back without applying changes. Retry after the update completes.

The endpoint returns `200` with this response shape:

```json
{
  "success": true,
  "utterance_id": "11111111-1111-1111-1111-111111111111",
  "utterance_text": "Reset my password",
  "created_by": "author@okta.com",
  "created_at": "2026-09-17T09:30:00Z"
}
```

#### Bulk delete utterances

Use one request for multiple persisted utterances instead of issuing per-row
deletes. The endpoint requires agent ownership and accepts 1 to 500 UUIDs:

```http
POST /api/skills/{skill_id}/utterances/bulk-delete
Content-Type: application/json

{"utterance_ids": ["11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"]}
```

IDs are deduplicated. Only authored utterances belonging to this active agent
are deleted; topics, other agents' IDs, and already-absent IDs are ignored without
disclosing whether they exist. Invalid, empty, or oversized batches return `422`.
Deletion, the audit update, and one embedding refresh share a transaction. Any
failure rolls back the entire batch. A no-op retry skips the embedding refresh.
A concurrent update holding a required lock returns `409`; retry that batch
after the update completes. Previously successful batches remain committed.

```json
{
  "success": true,
  "deleted_utterance_ids": ["11111111-1111-1111-1111-111111111111"]
}
```

Success acknowledges the entire request, including IDs already absent from this
agent. `deleted_utterance_ids` lists only rows deleted by this request; retrying
after a successful deletion returns an empty list. Clients can remove all selected
draft rows after success and must preserve the selection on failure.

### Other

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/generate-prompt` | AI-generate agent system prompt (Bedrock) |
| GET | `/api/llm-models` | List available LLM models |
| GET | `/api/datatypemappings` | Datasource field mappings |
| GET | `/api/kendra-injected-params/{collection_id}` | Kendra index + datasource IDs |
| GET | `/api/check-fga` | Check if FGA is enabled |
| POST | `/admin/fga/invalidate-cache` | Clear FGA permission cache |
| GET | `/admin/fga/cache-status` | FGA cache statistics |

## Request/Response Examples

### Create Agent

```bash
curl -X POST http://localhost:8000/api/agents/create-config \
  -H "Authorization: Bearer <JWT>" \
  -H "Content-Type: application/json" \
  -d '{
    "agentName": "Customer Support Bot",
    "agentDescription": "Handles customer inquiries using docs and web search",
    "spaceId": "550e8400-e29b-41d4-a716-446655440000",
    "collectionIds": ["650e8400-e29b-41d4-a716-446655440001"],
    "toolIds": ["750e8400-e29b-41d4-a716-446655440002"],
    "modelName": "us.anthropic.claude-haiku-5-5",
    "temperature": 0.7,
    "maxTokens": 2000,
    "prompt": "You are a helpful customer support agent.",
    "lastModifiedUser": "user@example.com"
  }'
```

### Discover MCP Tools

```bash
curl -X POST http://localhost:8000/api/tools/discover \
  -H "Authorization: Bearer <JWT>" \
  -H "Content-Type: application/json" \
  -d '{
    "mcpUrl": "https://my-mcp-server.example.com/mcp",
    "authMethod": "okta_bearer"
  }'
```

Response:
```json
{
  "tools": [
    { "name": "search_docs", "description": "Search internal documentation" },
    { "name": "create_ticket", "description": "Create a support ticket" }
  ],
  "serverName": "my-mcp-server"
}
```

### Generate Skills from Requirements

```bash
curl -X POST http://localhost:8000/api/skills/generate \
  -H "Authorization: Bearer <JWT>" \
  -H "Content-Type: application/json" \
  -d '{
    "requirements_text": "I need skills to search company documentation, create Jira tickets, and check deployment status"
  }'
```

Response (from Bedrock):
```json
{
  "skills": [
    {
      "skill_name": "Documentation Search",
      "skill_description": "Searches internal company docs using Kendra",
      "suggested_tools": ["KendraQueryTool"]
    },
    {
      "skill_name": "Jira Ticket Creation",
      "skill_description": "Creates and manages Jira tickets",
      "suggested_tools": ["create_jira_ticket"]
    }
  ],
  "tools": [...],
  "implementation_notes": [...]
}
```

## Authentication & Authorization

### JWT Verification

1. Every request with an `Authorization: Bearer <token>` header is processed.
2. The API fetches Okta's JWKS public keys (cached by `PyJWKClient`) and validates the
   signature, issuer, audience, and expiry.
3. Missing issuer or audience configuration fails requests closed. Deployed environments
   also reject the incomplete configuration at startup.
4. The verified email is used for audit trails and authorization checks.

### Fine-Grained Authorization (FGA)

When `FGA_ENABLED=true`:

1. On `GET /api/agents`, the middleware calls OpenFGA's `list-objects` endpoint.
2. Query: "Which agents can user `{email}` access?"
3. Response: set of agent IDs the user has `can_access` relation to.
4. Agents with `is_fga=true` are filtered to only those the user can access.
5. Agents with `is_fga=false` are always visible to all authenticated users.
6. Permissions are cached for 10 minutes per user.

**FGA Management CLI:**

```bash
# Grant access
python fga_manager.py add user@example.com <agent_id>

# Revoke access
python fga_manager.py remove user@example.com <agent_id>

# List user's accessible agents
python fga_manager.py list-user user@example.com

# List who can access an agent
python fga_manager.py list-agent <agent_id>

# Bulk import permissions
python fga_manager.py bulk-add permissions.json
```

## AWS Integrations

### Secrets Manager

Used for two purposes:

1. **Database credentials** -- `DB_SECRET_NAME` retrieves username/password from Secrets Manager. Falls back to `DB_USERNAME`/`DB_PASSWORD` env vars.
2. **Tool auth credentials** -- When registering an MCP tool with `m2m_auth0` or `api_key` auth, credentials are stored in Secrets Manager under `oap/tool/{serverName}/{random}`.

### Bedrock (Claude LLM)

Two models are used:

| Model | Config Variable | Usage |
|-------|----------------|-------|
| Claude Haiku 4.5 | `BEDROCK_PROMPT_MODEL_ID` | Fast: prompt generation, skill comparison |
| Claude Haiku 4.5 | `BEDROCK_SKILLS_MODEL_ID` | Skill generation, topic extraction, utterance generation |

All Bedrock calls use `asyncio.to_thread()` to avoid blocking the async event loop.

### Kendra (RAG)

Kendra indexes are linked to Collections via the `kendra_indexes` table. The endpoint `GET /api/kendra-injected-params/{collection_id}` returns the index ID and datasource IDs needed for tool injection into agent prompts.

## Key Patterns

### Soft Deletes

All entities use `is_deleted = True` instead of `DELETE FROM`. This preserves audit trails and allows recovery. All queries filter by `is_deleted == False`.

### Audit Trail

Every mutation records:
- `last_modified_user` -- email extracted from JWT
- `last_modified_date` -- UTC timestamp

### Diff-Based Updates

Agent updates (`PUT /api/agents/{agent_id}`) compare old vs new state:
- Only modified fields are written.
- Old LLM configs are soft-deleted, new ones created.
- Tools are soft-deleted/reactivated/added based on the diff.

### LangSmith Prompt Versioning

Agent and skill prompts are pushed to LangSmith Hub with auto-generated names (`ai-studio-{slug}-{date}`, `skill-{slug}-{date}`). Only pushes if content has changed.

## Building & Deploying

```bash
# Local
pip install -r requirements.txt
./start.sh

# Docker
docker build -t oap-api:latest .
docker run -p 8000:8000 --env-file .env oap-api:latest

# Database migration
python run_migration.py

# ECS deployment
./deploy-to-ecs.sh
```

## Troubleshooting

| Issue | Cause | Solution |
|-------|-------|---------|
| 401 Unauthorized | JWT expired or invalid | Re-authenticate; verify `OKTA_ISSUER` is set |
| 403 Forbidden | FGA denies access | Check OpenFGA tuples; use `fga_manager.py list-user` |
| DB connection error | Credentials wrong or RDS unreachable | Verify `DB_HOST`, `DB_SECRET_NAME`; check security groups |
| Bedrock invocation fails | Invalid model ID or missing AWS creds | Verify `BEDROCK_PROMPT_MODEL_ID`, `AWS_REGION`, `AWS_PROFILE` |
| CORS errors | Frontend origin not allowed | Add URL to `CORS_ORIGINS` env var |
| Kendra returns empty | Index ID mismatch or not synced | Verify collection datasource references match Kendra index |
| LangSmith push fails | Invalid API key or endpoint | Check `LANGCHAIN_API_KEY`, `LANGSMITH_ENDPOINT` |
| Tool discovery 502 | MCP server unreachable or auth failed | Verify MCP URL is accessible; check auth method and credentials |
