# MCP Servers

This directory contains Model Context Protocol (MCP) servers that expose tools and resources to the LangGraph agent.

## Current Servers

| Server | Description | Status |
|--------|-------------|--------|
| **knowledge_search** | Bedrock Knowledge Base search (Okta/Auth0 docs) | ✅ Production |
| **salesforce** | Salesforce case management and contact tools | ✅ Production |

## Architecture

Each MCP server follows a consistent modular structure:

```
<service_name>/
├── server.py          # FastMCP instance + tool registration (thin layer)
├── config.py          # Service-specific configuration
├── tools.py           # Business logic implementations
├── utils.py           # Helper functions (optional)
└── mock_data.py       # Mock data for local testing
```

### Common Utilities

Shared code lives in `src/okta/tdi/external/mcp/common/`:

- **config.py**: `BaseTransportConfig` (transport, mock mode, HTTP settings)
- **errors.py**: Structured error handling (`MCPToolError`, `ErrorCategory`)
- **transport.py**: `apply_mcp_transport()` - unified transport setup
- **auth.py**: Bearer token validation helpers
- **aws/**: AWS client wrappers and Bedrock utilities

## Adding a New MCP Server

Follow these steps to add a new MCP server with a consistent pattern:

### 1. Copy the Template

```bash
cd mcp/src/okta/tdi/external/mcp
cp -r template/ <your_service_name>/
```

### 2. Rename Template Files

```bash
cd <your_service_name>
mv server.py.template server.py
mv config.py.template config.py
mv tools.py.template tools.py
mv utils.py.template utils.py
mv mock_data.py.template mock_data.py
rm README.md  # Remove template instructions
```

### 3. Replace Placeholders

Search and replace in all files:

| Placeholder | Replacement | Example |
|-------------|-------------|---------|
| `{SERVICE_NAME}` | UPPER_CASE | `ZENDESK` |
| `{service_name}` | snake_case | `zendesk` |
| `{service-name}` | kebab-case | `zendesk` |
| `{ServiceName}` | PascalCase | `Zendesk` |

**Quick search/replace commands:**

```bash
# macOS/Linux
find . -type f -name "*.py" -exec sed -i '' 's/{ServiceName}/Zendesk/g' {} +
find . -type f -name "*.py" -exec sed -i '' 's/{service_name}/zendesk/g' {} +
find . -type f -name "*.py" -exec sed -i '' 's/{service-name}/zendesk/g' {} +
find . -type f -name "*.py" -exec sed -i '' 's/{SERVICE_NAME}/ZENDESK/g' {} +
```

### 4. Implement Your Logic

#### **config.py** - Service-specific configuration

```python
class ZendeskConfig(BaseTransportConfig):
    def __init__(self):
        super().__init__()
        self.api_token: str = ""
        self.subdomain: str = ""

    def load(self, args=None) -> "ZendeskConfig":
        self.load_transport(args)

        # Auto-enable mock mode
        if os.getenv("AWS_REGION", "").lower() == "local":
            self.mock_mode = True

        self.api_token = os.getenv("ZENDESK_API_TOKEN", "").strip()
        self.subdomain = os.getenv("ZENDESK_SUBDOMAIN", "").strip()

        if not self.mock_mode:
            if not self.api_token:
                raise ValueError("ZENDESK_API_TOKEN required")

        return self
```

#### **mock_data.py** - Mock responses

```python
MOCK_TICKETS = [
    {"id": "MOCK001", "subject": "Test ticket", "status": "open"},
    {"id": "MOCK002", "subject": "Another ticket", "status": "closed"},
]

def get_mock_data(tool_name: str, query: str = "") -> Any:
    if tool_name == "list_tickets":
        return MOCK_TICKETS
    return {}
```

#### **tools.py** - Business logic

```python
async def list_tickets_impl(status: str, cfg: ZendeskConfig) -> Dict[str, Any]:
    request_id = uuid.uuid4().hex[:12]

    # Validate
    if status not in ["open", "closed", "pending"]:
        return MCPToolError(...).to_dict()

    # Mock mode
    if cfg.mock_mode:
        tickets = [t for t in MOCK_TICKETS if t["status"] == status]
        return {"status": "success", "tickets": tickets, "mock": True}

    # Production API call
    # TODO: Implement real API
    return MCPToolError(error_code="NOT_IMPLEMENTED", ...).to_dict()
```

#### **server.py** - Tool registration

```python
mcp = FastMCP("zendesk-mcp")

@mcp.tool(name="list_tickets")
async def list_tickets(status: str) -> Dict[str, Any]:
    """List tickets by status."""
    return await list_tickets_impl(status, cfg)

def main():
    args = parse_transport_args("Zendesk MCP server")
    cfg.load(args)
    log.info(f"Starting zendesk-mcp  transport={cfg.transport}")
    apply_mcp_transport(mcp, cfg, args)
```

### 5. Add Tests

```bash
mkdir -p ../../../../../../tests/okta/tdi/external/mcp/<your_service_name>
```

Create `test_server.py` following the pattern from `knowledge_search/`:

```python
import pytest
from okta.tdi.external.mcp.<your_service_name>.tools import list_tickets_impl
from okta.tdi.external.mcp.<your_service_name>.config import ZendeskConfig

@pytest.fixture
def mock_config():
    cfg = ZendeskConfig()
    cfg.mock_mode = True
    cfg.load()
    return cfg

@pytest.mark.asyncio
async def test_list_tickets_mock(mock_config):
    result = await list_tickets_impl("open", mock_config)
    assert result["status"] == "success"
    assert result["mock"] is True
```

### 6. Update Docker Compose

Add your service to `local/compose.yaml`:

```yaml
mcp-zendesk:
  build:
    context: ../
    dockerfile: mcp/Dockerfile
    args:
      SERVICE_NAME: zendesk
  environment:
    AWS_REGION: local
    MOCK_MODE: "true"
    MCP_TRANSPORT: streamable-http
    MCP_HTTP_PORT: 8006  # Increment port
    ZENDESK_SUBDOMAIN: "mock-subdomain"
  ports:
    - "8006:8006"
  networks:
    - ai-agents
```

### 7. Document Your Server

Add an entry to `documentation/multi_mcp.md`:

```markdown
### Zendesk Server

**Endpoint:** `http://mcp-zendesk:8006/mcp`

**Tools:**
- `list_tickets(status)` - List tickets by status
- `get_ticket(ticket_id)` - Get ticket details
- `system_health()` - Check connectivity

**Environment Variables:**
- `ZENDESK_API_TOKEN` - Zendesk API token
- `ZENDESK_SUBDOMAIN` - Your Zendesk subdomain
```

### 8. Test Locally

```bash
# Set environment
export MOCK_MODE=true
export MCP_TRANSPORT=stdio

# Run your server
cd mcp/src/okta/tdi/external/mcp/<your_service_name>
python -m okta.tdi.external.mcp.<your_service_name>.server

# Or via Docker
make local-up
make local-logs
```

## Tool Implementation Pattern

Every tool follows this consistent pattern:

```python
async def my_tool_impl(param: str, cfg: Config) -> Dict[str, Any]:
    """
    1. Generate request_id for tracking
    2. Validate inputs → return MCPToolError if invalid
    3. Check mock mode → return mock data
    4. Call real API → return result or MCPToolError
    """
    request_id = uuid.uuid4().hex[:12]
    started = time.perf_counter()

    # Validation
    if not param:
        return MCPToolError(
            category=ErrorCategory.CLIENT_ERROR,
            error_code="INVALID_INPUT",
            message="param is required",
            query_id=request_id,
        ).to_dict()

    # Mock mode
    if cfg.mock_mode:
        result = get_mock_data("my_tool", param)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return {
            "status": "success",
            "result": result,
            "latency_ms": elapsed_ms,
            "request_id": request_id,
            "mock": True,
        }

    # Production
    try:
        # Call real API
        result = await call_external_api(param)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return {
            "status": "success",
            "result": result,
            "latency_ms": elapsed_ms,
            "request_id": request_id,
        }
    except Exception as exc:
        return MCPToolError(
            category=ErrorCategory.EXTERNAL_ERROR,
            error_code="API_ERROR",
            message=str(exc),
            query_id=request_id,
        ).to_dict()
```

## Environment Variables

### Standard Variables (All Servers)

Provided by `BaseTransportConfig`:

| Variable | Description | Default |
|----------|-------------|---------|
| `MOCK_MODE` | Enable mock mode (no real APIs) | `false` |
| `AWS_REGION` | AWS region (or "local" for mock) | - |
| `MCP_TRANSPORT` | Transport type | `stdio` |
| `MCP_HTTP_HOST` | HTTP host | `0.0.0.0` |
| `MCP_HTTP_PORT` | HTTP port | `8080` |
| `MCP_HTTP_PATH` | HTTP path | `/mcp` |
| `MCP_AUTH_TOKEN` | Bearer token for auth | - |
| `MCP_ALLOWED_HOSTS` | Additional allowed hosts (comma-separated) | - |

**Convention:** Setting `AWS_REGION=local` automatically enables `MOCK_MODE=true`.

### Service-Specific Variables

Each server adds its own environment variables (see service `config.py`).

## Running Locally

```bash
# Get AWS credentials (if needed)
make local-ada

# Start all services
make local-up

# View logs
make local-logs

# Stop all services
make local-down

# Start CLI client (to test MCP servers)
make local-cli
```

## Testing

```bash
# Run all MCP tests
cd mcp
pytest tests/

# Test specific server
pytest tests/okta/tdi/external/mcp/knowledge_search/

# Run with coverage
pytest --cov=okta.tdi.external.mcp tests/
```

## Key Principles

1. **Mock mode first** - Always implement mock mode before production
2. **Keep server.py minimal** - Only tool registration and main()
3. **Business logic in tools.py** - All implementation details separate
4. **Consistent error handling** - Use `MCPToolError` with proper categories
5. **Request tracking** - Generate `request_id` for every tool call
6. **Input validation** - Validate before processing, return structured errors
7. **Observability** - Include latency_ms, request_id, mock indicator in responses

## Common Patterns

### Error Handling

```python
from okta.tdi.external.mcp.common.errors import ErrorCategory, MCPToolError

# Client error (user's fault)
return MCPToolError(
    category=ErrorCategory.CLIENT_ERROR,
    error_code="INVALID_INPUT",
    message="param must be non-empty",
    query_id=request_id,
).to_dict()

# External error (API down)
return MCPToolError(
    category=ErrorCategory.EXTERNAL_ERROR,
    error_code="API_TIMEOUT",
    message="Zendesk API timeout",
    retryable=True,
    query_id=request_id,
).to_dict()

# Server error (our fault)
return MCPToolError(
    category=ErrorCategory.SERVER_ERROR,
    error_code="NOT_IMPLEMENTED",
    message="Production client not integrated",
    query_id=request_id,
).to_dict()
```

### Auth Validation

```python
from okta.tdi.external.mcp.common.auth import require_bearer_token

@mcp.tool(name="protected_tool")
async def protected_tool(param: str, context: dict) -> Dict[str, Any]:
    # Validate auth token
    if error := require_bearer_token(context, request_id):
        return error

    # Proceed with tool logic
    return await protected_tool_impl(param, cfg)
```

### AWS Integration

```python
from okta.tdi.external.mcp.common.aws.client import get_aws_client

# Get AWS client
client = get_aws_client("bedrock-agent-runtime", cfg.aws_region)

# Use asyncio.to_thread for blocking boto3 calls
result = await asyncio.to_thread(client.retrieve, knowledgeBaseId=kb_id, ...)
```

## Reference Implementations

- **knowledge_search/** - Complete example with AWS Bedrock integration
- **salesforce/** - Example with multiple tools and filtering
- **template/** - Boilerplate for new servers

## Troubleshooting

### Import errors in IDE

If you see "Import could not be resolved" warnings:
1. Ensure your Python path includes the `src/` directory
2. Install dependencies: `pip install -r requirements.txt`
3. Activate the correct virtual environment

### Mock mode not working

Verify environment variables:
```bash
export MOCK_MODE=true
# OR
export AWS_REGION=local
```

### Transport errors

For HTTP transport in Docker, add your service name to allowed hosts:
```bash
export MCP_ALLOWED_HOSTS="mcp-<service>:8080"
```

## Need Help?

- See `template/README.md` for detailed template instructions
- Check `common/` for shared utilities
- Review `knowledge_search/` or `salesforce/` for reference
- Read `documentation/multi_mcp.md` for architecture details

---

**Remember:** Every new MCP server should follow this pattern for consistency and ease of maintenance. The template is your friend! 🚀
