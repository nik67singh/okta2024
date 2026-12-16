# ServiceNow MCP Server

MCP server for ServiceNow incident management and user lookup. Built with [FastMCP](https://gofastmcp.com) and deployed as a containerized HTTP service.

## Tools

| Tool | Description |
|------|-------------|
| `create_incident` | Create a ServiceNow incident. Use `lookup_user_by_email` first to get the `caller_id`. |
| `update_incident` | Update an existing incident (state, assignment, comments, work notes, resolution). |
| `get_incident` | Retrieve status and details for an incident by number (e.g. `INC0012345`). |
| `lookup_user_by_email` | Look up a ServiceNow user by email to get their `sys_id`. |
| `prepare_hr_case` | Prepare a ServiceNow HR case from a free-text message + user context. Resolves the form (exact-match → Haiku → confidence), fetches & caches its schema, extracts/auto-fills field values (one Haiku call), validates per field type, and returns `needs_clarification` / `needs_info` / `ready_to_submit` / `no_match`. Stateless — call once per turn; pass `form_id` + accumulated `collected_data` back across turns until complete. |
| `submit_hr_case` | Submit a prepared HR case to ServiceNow. Call only after `prepare_hr_case` returned `ready_to_submit` and the user confirmed. Re-validates collected data server-side, POSTs the record producer, and returns status `submitted` (with `case_number`, `case_id`, and `ticket_url` linking directly to the portal), `validation_error` (per-field errors), or `error` (ServiceNow failure). |

## Project Structure

```
servicenow-mcp/
├── Dockerfile
├── requirements.txt
├── env.list                 # Environment variable template
├── .env                     # Local config (gitignored)
├── app/
│   ├── server.py            # FastMCP server + auth middleware + uvicorn
│   ├── services.py          # ServiceNow HTTP client
│   ├── auth/
│   │   ├── config.py        # ServerConfig, InboundAuthConfig, IdgwConfig, auth type dataclasses
│   │   ├── context.py       # Request-scoped context (ref_id + okta_token via contextvars)
│   │   ├── manager.py       # Outbound auth (token management for ServiceNow API)
│   │   └── middleware.py     # Inbound auth (Okta JWT validation via JWKS)
│   ├── tools/
│   │   ├── incidents.py     # Incident CRUD tools
│   │   └── users.py         # User lookup tool
│   └── utils/
│       ├── config.py        # Environment variable loader
│       └── logging.py       # Logging setup
└── tests/                   # Unit tests
```

## Configuration

### Environment Variables

Copy `env.list` to `.env` and fill in values.

**Required:**

| Variable | Description |
|----------|-------------|
| `SN_INSTANCE` | ServiceNow instance subdomain (e.g. `oktadev`) |
| `SERVICE_ENV` | Deployment environment: `DEV` or `UAT`. Controls the ServiceNow portal host used in `ticket_url` after case submission (default: `DEV`) |
| `SN_REQUEST_TIMEOUT` | Timeout in seconds for outbound ServiceNow API calls (default: `30`) |

**Outbound Auth (ServiceNow API):**

| Variable | Description |
|----------|-------------|
| `SN_AUTH_TYPE` | `basic`, `oauth`, `client_credentials`, or `idgw` (default: `basic`) |
| `SN_USER` | Username (basic/oauth) |
| `SN_PASSWORD` | Password (basic/oauth) |
| `SN_CLIENT_ID` | OAuth client ID (oauth/client_credentials) |
| `SN_CLIENT_SECRET` | OAuth client secret (oauth/client_credentials) |
| `SN_OAUTH_URL` | OAuth token endpoint (defaults to `https://{SN_INSTANCE}.service-now.com/oauth_token.do`) |
| `IDGW_BASE_URL` | Identity Gateway base URL (idgw auth only, e.g. `https://idgw.yourorg.com`) |
| `IDGW_CONNECTOR_ID` | Connector ID sent to IDGW (idgw auth only, default: `servicenow`) |
| `IDGW_TIMEOUT` | Timeout in seconds for IDGW token resolution requests (idgw auth only, default: `10`) |

When `SN_AUTH_TYPE=idgw`, the server does not use static ServiceNow credentials. Instead, on each request the inbound auth middleware extracts the caller's `ref_id` and Okta access token, then exchanges them via the Identity Gateway (`POST /api/v1/auth/resolve-token`) for a per-user ServiceNow token. This uses Python `contextvars` to pass the request-scoped auth context from the middleware to the `AuthManager` without threading tokens through tool signatures.

**Inbound Auth (Okta JWT validation):**

| Variable | Description |
|----------|-------------|
| `INBOUND_AUTH_ENABLED` | `true` to enable JWT validation on incoming requests |
| `INBOUND_AUTH_DOMAIN` | Okta domain (e.g. `your-org.okta.com/oauth2/default`) |
| `INBOUND_AUTH_AUDIENCE` | Expected `aud` claim (default: `servicenow-mcp`) |
| `INBOUND_AUTH_ISSUER` | Expected `iss` claim (defaults to `https://{INBOUND_AUTH_DOMAIN}`) |
| `INBOUND_AUTH_JWKS_URI` | JWKS endpoint URL (defaults to `https://{INBOUND_AUTH_DOMAIN}/.well-known/jwks.json`). For Okta use `https://{domain}/oauth2/{server}/v1/keys`. |

**Bedrock (query classifier):**

| Variable | Description |
|----------|-------------|
| `AWS_REGION` | AWS region for the Bedrock runtime client (default: `us-west-2`) |
| `BEDROCK_MODEL_ID` | Bedrock inference profile ID for classification (default: `us.anthropic.claude-haiku-4-5-20251001-v1:0`) |

AWS credentials are read from the default AWS credential chain (IAM task role on ECS, `~/.aws/credentials` or `AWS_*` env vars locally). The ECS task role needs `bedrock:InvokeModel` permission on the configured model ARN.

**ServiceNow HR Catalog (`prepare_hr_case` source):**

| Variable | Description |
|----------|-------------|
| `SN_CATALOG_BASE_URL` | Catalog API base (default `https://{SN_INSTANCE}.service-now.com`) |
| `SN_CATALOG_PATH` | Catalog API path (default `/api/x_okta2_okta_cat_0/hr_catalog/items`) |
| `SN_CATALOG_USER` | Service-account username (secret; from Secrets Manager in prod). **Required.** |
| `SN_CATALOG_PASSWORD` | Service-account password (secret; from Secrets Manager in prod). **Required.** |
| `SN_CATALOG_TTL` | In-memory (L1) cache TTL in seconds (default `86400` = 24 hours) |

`prepare_hr_case` fetches the category list from the ServiceNow scoped HR catalog API (`/api/x_okta2_okta_cat_0/hr_catalog/items`) using HTTP Basic auth with a static service account — distinct from the per-user IDGW token used by the incident/user tools. The catalog is fetched at **startup (fail-closed: the server will not boot if it cannot obtain a catalog from Valkey or the API)** and refreshed on TTL expiry; a failed refresh keeps serving the last successful copy.

Once a form is resolved, its **schema** is fetched from `…/hr_catalog/items/{form_id}` (the `result.item.variables` list) and cached the same way as the catalog — in-memory L1 → Valkey L2 (per-form key `servicenow:hr_form_schema:{form_id}`) → API, with a 24-hour TTL and graceful degradation. `void`/display-only fields are dropped; field values are extracted from the message + user context and validated per ServiceNow variable type. Two current limitations: enum/array **allowed-options** are not returned by the API (values are accepted without a membership check), and `reference` fields are accepted as provided (sys_id resolution is not yet implemented).

In production the credentials come from AWS Secrets Manager (`mcp/servicenow-mcp/catalog-creds`), injected as env vars by ECS (`valueFrom`). Locally, set them in `.env`.

**Valkey L2 cache (optional):**

| Variable | Description |
|----------|-------------|
| `VALKEY_URL` | Valkey connection URL (e.g. `redis://host:6379/0`); takes precedence over host/port |
| `VALKEY_HOST` / `VALKEY_PORT` | Used if `VALKEY_URL` is unset (port default `6379`) |
| `VALKEY_PASSWORD` | Optional auth |
| `VALKEY_CATALOG_KEY` | Cache key for the catalog (default `servicenow:hr_catalog`) |
| `VALKEY_TTL` | TTL in seconds on the cache key (default `86400`) |

The catalog is read in-memory first (L1), then Valkey (L2, shared across instances), then the ServiceNow API; an API fetch writes back to Valkey. If `VALKEY_*` is unset or Valkey is unreachable, the server degrades gracefully to the API path — Valkey is never a hard dependency.

**Transport:**

| Variable | Description |
|----------|-------------|
| `MCP_TRANSPORT_HOST` | Set to `0.0.0.0` for HTTP transport; omit for stdio |
| `MCP_TRANSPORT_PORT` | HTTP port (default: `8000`) |

## Running

### Docker (HTTP transport)

```bash
docker build -t servicenow-mcp .
docker run --env-file .env -p 8000:8000 servicenow-mcp
```

MCP endpoint: `http://localhost:8000/mcp`
Health check: `http://localhost:8000/health`

### Stdio

```bash
python -m app.server
```

Runs in stdio mode when `MCP_TRANSPORT_HOST` is not set.

## Testing

```bash
python -m pytest tests/ -v
```

## Deployment

The server is designed to run as a container on AWS ECS. See the top-level [Deployment Guide](../../terraform/DEPLOYMENT_GUIDE.md) for Terraform setup.
