# Workday MCP Server

MCP server for Workday workflows over Workday's **SOAP web services**. HTTP-only — the upstream agent / orchestrator owns the Workday OAuth flow and passes the resulting access token to this MCP per request.

## Auth model

```
User → Okta Login → ID Token + Access Token
   ↓
Orchestrator: OAuth STS Token Exchange
   ID Token + Client Assertion → Workday access_token
   (one-time interactive consent on first use; refresh handled upstream)
   ↓
Orchestrator → Workday MCP
   Authorization: Bearer <Okta JWT>      # validated by InboundAuthMiddleware
   X-App-Token:   <Workday access_token>  # forwarded as-is to Workday SOAP
   ↓
MCP → Workday SOAP
```

This MCP holds **no** Workday OAuth credentials. There is no client_id, no client_secret, no refresh_token, no token URL on this side. If Workday returns 401, the MCP propagates it and the orchestrator re-mints.

## Status

| Area | Status | Notes |
|---|---|---|
| Inbound auth — Okta JWT validation + `X-App-Token` consumption | **Production-ready** | `app/auth/middleware.py`, `app/server.py:InboundAuthMiddleware`. |
| Outbound auth — `X-App-Token` → Workday `Authorization: Bearer` | **Production-ready** | `app/auth/manager.py:AuthManager`. Stateless per request. |
| Tool: `change_business_title` (SOAP `Human_Resources/Change_Business_Title`) | **Production-ready** | Body shape verified against the live tenant. |
| Tool: `change_home_address` (SOAP `Human_Resources/Change_Home_Contact_Information`) | **Production-ready** | Region required as `Country_Region_ID` for US/IN/CA/etc. |
| Tool: `change_preferred_name` (SOAP `Human_Resources/Change_Preferred_Name`) | **Production-ready** | Updates First/Last (and optional Middle) on the worker's Preferred name. |
| Tool: `get_leave_balance` (REST `absenceManagement/v5/{tenant}/balances`) | **Production-ready** | Read-only; returns the caller's current time-off plan balances (descriptor + hours). |
| Tool: `get_expense_status` (SOAP `Resource_Management/Get_Expense_Reports`) | **Production-ready** | Read-only; returns expense reports filed in a date range with 5-column summary. |
| Tool: `get_employment_verification_letter` (SOAP `Human_Resources/Get_Workers`) | **Production-ready** | Read-only; generates an Okta-template employment verification PDF, returned as base64. |
| Tool: `enter_time_off` (SOAP `Absence_Management/Enter_Time_Off`) | **Production-ready** | Body shape verified against Postman sample (`Enter_Time_Off_Request`). |
| Tool: `adjust_time_off` (SOAP `Absence_Management/Enter_Time_Off`) | **Production-ready** | Upsert on worker+date — overwrites pending entries only. |
| Outbound retry/backoff, structured-log token redaction, container hardening | **Not done** | Out of scope for this iteration. |

## Tools

| Tool | Workday operation |
|------|-------------------|
| `change_business_title` | `Human_Resources/Change_Business_Title` |
| `change_home_address` | `Human_Resources/Change_Home_Contact_Information` |
| `change_preferred_name` | `Human_Resources/Change_Preferred_Name` |
| `enter_time_off` | `Absence_Management/Enter_Time_Off` |
| `adjust_time_off` | `Absence_Management/Enter_Time_Off` (upsert) |
| `get_leave_balance` | REST `absenceManagement/v5/{tenant}/balances` |
| `get_expense_status` | `Resource_Management/Get_Expense_Reports` |
| `get_employment_verification_letter` | `Human_Resources/Get_Workers` + reportlab PDF |

The worker the tool acts on is always derived from the inbound Okta JWT's `sub` claim — the agent cannot operate on behalf of another user.

## Quick start

### 1. Install

```bash
cd okta_mcp_servers/workday-mcp
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure `.env`

```bash
cp env.list .env
# then fill in real values
```

Minimum required:

```bash
# Workday tenant
WORKDAY_TENANT=osv_okta1
WORKDAY_BASE_URL=https://wd5-impl-services1.workday.com
# Optional — pin a WSDL version (e.g. v46.1) or leave empty to track
# the tenant's currently-active version.
WORKDAY_WSDL_VERSION=v46.1

# Transport
MCP_TRANSPORT_HOST=0.0.0.0
MCP_TRANSPORT_PORT=8085

# Inbound auth — required
INBOUND_AUTH_ENABLED=true
INBOUND_AUTH_DOMAIN=ooo-ai.oktapreview.com/oauth2/default
INBOUND_AUTH_AUDIENCE=https://ooo-ai.oktapreview.com
INBOUND_AUTH_ISSUER=https://ooo-ai.oktapreview.com
INBOUND_AUTH_JWKS_URI=https://ooo-ai.oktapreview.com/oauth2/v1/keys
```

### 3. Run

```bash
python -m app.server
# binds 0.0.0.0:8085
# /workday/mcp = JSON-RPC, /workday/health = ALB healthcheck
```

In production this runs in ECS behind the shared ALB at `okta_mcp_servers/`. The agent service calls `/workday/mcp` with both headers set:

```
POST /workday/mcp
Authorization: Bearer <Okta JWT for the end user>
X-App-Token:   <Workday access_token minted by the orchestrator>
```

`InboundAuthMiddleware` validates the JWT against Okta JWKS, verifies the `X-App-Token` is present, and parks both on a request-scoped ContextVar. The tools then read the email from the JWT (`sub`) for caller identity, and `AuthManager` reads the `X-App-Token` for outbound Workday calls.

## Project Structure

```
workday-mcp/
├── Dockerfile                  # Chainguard distroless, port 8085
├── requirements.txt
├── env.list                    # template (copy → .env)
├── deploy.env                  # ECS / ALB deploy params
├── app/
│   ├── server.py               # FastMCP + Starlette + uvicorn entry
│   ├── services.py             # WorkdayClient (HTTP/SOAP wrapper)
│   ├── auth/
│   │   ├── config.py           # ServerConfig, InboundAuthConfig
│   │   ├── context.py          # request_auth ContextVar + resolve_caller()
│   │   ├── manager.py          # AuthManager — reads X-App-Token off ContextVar
│   │   └── middleware.py       # OktaJwtValidator
│   ├── soap/
│   │   ├── namespaces.py
│   │   ├── envelope.py         # SOAP envelope build / unwrap / fault detection
│   │   ├── elements.py         # Reusable Workday element builders
│   │   └── operations.py       # SoapOperation base + concrete operations
│   ├── tools/
│   │   ├── change_business_title.py
│   │   ├── change_home_address.py
│   │   ├── change_preferred_name.py
│   │   └── get_leave_balance.py
│   └── utils/
│       ├── config.py           # env → ServerConfig loader
│       └── logging.py          # structlog setup
└── tests/
    ├── conftest.py
    ├── test_auth_manager.py
    ├── test_caller_resolution.py
    ├── test_config.py
    ├── test_change_business_title.py
    ├── test_change_home_address.py
    ├── test_change_preferred_name.py
    └── test_soap_operations.py     # XML body shapes pinned per operation
```

## SOAP layer

Outbound calls go to:

```
{WORKDAY_BASE_URL}/ccx/service/{WORKDAY_TENANT}/{service}[/{WORKDAY_WSDL_VERSION}]
```

When `WORKDAY_WSDL_VERSION` is empty, the trailing version segment is dropped and the request body's `wd:version` attribute is omitted — Workday then routes to the tenant's currently-active WSDL version. Pin to a specific version (e.g. `v46.1`) to lock against tenant upgrades.

`{service}` is set per-operation by the SoapOperation subclass — change tools target `Human_Resources`, while `get_leave_balance` targets `Absence_Management`. Same tenant, same base URL, different WSDL service path; nothing tenant- or env-level needs to change to add a new service.

Each Workday operation is a small class deriving from `SoapOperation` with two responsibilities:

1. `build_body(wsdl_version)` — return the operation-specific request element (`lxml.etree._Element`).
2. `parse_response(body)` — extract a small dict from the response body.

`WorkdayClient.execute(op)` is generic — adding a new Workday operation = one new subclass, no client changes. Body shapes are pinned in `tests/test_soap_operations.py` against the verified Postman samples.

## Tests

```bash
pip install pytest
pytest tests/
```

Highlights:
- `test_soap_operations.py` — every operation's XML body is byte-checked against a known-good Postman sample. Catches WSDL drift.
- `test_auth_manager.py` — verifies `X-App-Token` flows through to the outbound `Authorization` header.
- `test_caller_resolution.py` — JWT-based caller resolution and missing-context error path.

## Troubleshooting

| Symptom | Diagnosis | Fix |
|---|---|---|
| `ModuleNotFoundError: No module named 'app'` | running Python from wrong cwd | run from `workday-mcp/` root with the `.venv` activated |
| `400 X-App-Token header is required` | request reached middleware without the Workday access token | orchestrator must include `X-App-Token` on every call |
| `401 Invalid or expired token` | Okta JWT failed validation | check `INBOUND_AUTH_*` settings; confirm JWKS URL is reachable; check token `aud` / `iss` / `exp` |
| `SOAP-ENV:Client.authenticationError / invalid username or password` | Workday rejected the token in `X-App-Token` | (1) check the upstream STS exchange, (2) confirm the managed-connection scope covers the SOAP service you called, (3) Workday tenants requiring WS-Security UsernameToken instead of OAuth need a different design |
| `No Workday auth context` from `AuthManager` | tool was invoked without going through `InboundAuthMiddleware` | only happens in misconfigured local runs — make sure the request hits `/workday/mcp` with both headers set |
