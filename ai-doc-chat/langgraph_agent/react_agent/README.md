# React Agent - Modular Architecture

ReAct agent with clean, modular architecture using database-driven configuration.

## Quick Start

### Prerequisites
- Python 3.11+
- AWS credentials configured
- Access to Kendra MCP ALB

### Installation

```bash
# Install dependencies
pip install -r requirements.txt

# Set environment variables
export AWS_REGION=us-west-2
export KENDRA_MCP_BASE_URL=http://internal-enhanced-kendra-mcp-alb-645566973.us-west-2.elb.amazonaws.com

# Optional: LangSmith tracing
export LANGSMITH_API_KEY=ls_...
export LANGSMITH_PROJECT=react-agent
```

### Local Testing

```bash
# Start LangGraph dev server
langgraph dev

# Access at http://localhost:8123
```

### Deployment

```bash
# Build Docker image
langgraph build -t your-ecr-url/react-agent --platform linux/amd64

# Push to ECR
docker push your-ecr-url/react-agent

# Deploy to ECS/Fargate
```

## Architecture

```
User Query
    ↓
StateGraph (compiled_graph)
    ↓
react_agent_node
    ├── Get MCP tools (KendraAdvancedRAGQuery, WebSearch)
    ├── Initialize Bedrock LLM (Claude 3 Sonnet)
    └── Create ReAct agent with dynamic prompt
    ↓
Agent executes (calls tools, generates answer)
    ↓
Return response
```

## Key Features

- **MultiServerMCPClient** - Automatic tool discovery from Kendra and WebSearch MCP servers
- **Dynamic Prompt** - Injects `indexId` and `datasource_ids` into system prompt
- **AgentStateCustom** - Complete state schema with all required fields
- **Bedrock LLM** - AWS Claude 3 Sonnet via Bedrock
- **LangSmith Integration** - Configures tracing when API key is present
- **StateGraph Wrapper** - Graph compilation pattern for LangGraph deployment

## Project Structure

```
react_agent_1/
├── graph_deployment.py          # Main entry point (105 lines)
├── agent.py                      # Alternative entry point
├── REFACTORING_SUMMARY.md       # Detailed refactoring notes
├── src/
│   ├── core/
│   │   ├── config.py            # Configuration management
│   │   ├── database.py          # DatabaseManager (queries agent_config_view)
│   │   └── secrets.py           # Secrets management
│   │
│   ├── services/                # Business logic services
│   │   ├── mcp_service.py       # MCP tools configuration
│   │   ├── llm_service.py       # Multi-provider LLM management
│   │   └── prompt_builder.py   # Dynamic prompt generation
│   │
│   └── graph/
│       ├── AgentStateCustom.py  # State schema
│       ├── agent_deployment.py  # Original logic (kept for reference)
│       └── nodes/               # Graph nodes
│           ├── initialize.py    # Initialize node
│           └── react_agent.py   # ReAct agent node
└── langgraph.json               # LangGraph config
```

## How It Works

### Database-Driven Configuration

Agent queries RDS for configuration per agent_id:

```python
async def react_agent_node(state):
    agent_id = state.get("agent_id")

    # Query database for MCP server URLs
    tools = await get_mcp_tools(agent_id)
    # SELECT server_name, url, transport FROM mcp_servers WHERE agent_id = %s

    # Query database for Kendra config
    prompt_builder = create_dynamic_prompt_builder(agent_id)
    # SELECT kendra_index_id, region FROM kendra_index WHERE agent_id = %s
    # SELECT datasource_id FROM kendra_datasources WHERE agent_id = %s

    # Create agent with database config
    agent = create_react_agent(
        model=bedrock_llm,
        tools=tools,
        state_schema=AgentStateCustom,
        prompt=prompt_builder
    )

    return await agent.ainvoke(state)
```

**Database Tables Required:**
- `mcp_servers` - MCP server URLs per agent
- `kendra_index` - Kendra index ID and region
- `kendra_datasources` - Datasource IDs for filtering

### Deployment Pattern

Uses **StateGraph wrapper** approach:

```python
# Module level - compiled on import
graph = StateGraph(AgentStateCustom)
graph.add_node("react_agent_node", call_react_agent_node)
graph.add_edge(START, "react_agent_node")
graph.add_edge("react_agent_node", END)
compiled_graph = graph.compile()  # LangGraph deploys this
```

**Why this works:**
- Graph compiled at module import time
- Agent created fresh on each invocation with real database config
- No state pollution between requests

### Dynamic Prompt Builder

Loads defaults from database, can be overridden per request:

```python
def create_dynamic_prompt_builder(agent_id: str):
    # Query database for defaults
    default_index_id, default_datasource_ids, default_region = get_kendra_config_from_db(db, agent_id)

    def dynamic_prompt_builder(state, config=None):
        # Use database defaults, allow state override
        datasource_ids = state.get("datasource_ids", default_datasource_ids)
        index_id = state.get("indexId", default_index_id)

        system_msg = f"""
        Always call KendraAdvancedRAGQuery FIRST.
        Parameters:
        - queries: Extract from user question (list of strings)
        - datasource_ids: {datasource_ids}
        - index_id: "{index_id}"

        Only use WebSearch if Kendra results are insufficient.
        """

        return [{"role": "system", "content": system_msg}] + state["messages"]

    return dynamic_prompt_builder
```

### State Schema

Complete state with all required fields:

```python
class AgentStateCustom(TypedDict):
    messages: Annotated[List[AnyMessage], add_messages]

    # Kendra configuration (required for MCP calls)
    region: str
    indexId: Optional[str]
    datasource_ids: List[str]

    # Metadata
    source_docs: List[Dict[str, Any]]
    confidence_score: Optional[float]

    # Additional fields
    agent_id: Optional[str]
    thread_id: Optional[str]
    # ... (see AgentStateCustom.py for full schema)
```

## Environment Variables

### Required
```bash
AWS_REGION=us-west-2

# Database
DB_HOST=your-rds-host.rds.amazonaws.com
DB_PORT=5432
DB_SECRET_NAME=arn:aws:secretsmanager:region:account:secret:name
```

### Optional
```bash
# MCP Server (fallback if not in database)
KENDRA_MCP_BASE_URL=http://internal-enhanced-kendra-mcp-alb-645566973.us-west-2.elb.amazonaws.com

# LangSmith Tracing
LANGSMITH_API_KEY=ls_...
LANGSMITH_PROJECT=react-agent-prod
LANGSMITH_TRACING_V2=true
```

## Usage Example

### Invocation Payload

```python
{
    "messages": [
        {"role": "user", "content": "What is cross app access in Okta?"}
    ],
    "indexId": "e552510f-7d43-48d3-99c5-33e907097bb0",
    "datasource_ids": [
        "7a10be54-3147-45d5-8418-a9e04152edf0",
        "79bae989-b2aa-4190-8a94-123a185524f4"
    ],
    "region": "us-west-2",
    "agent_id": "okta_agent_001"
}
```

### Response

```python
{
    "messages": [
        {"role": "user", "content": "What is cross app access in Okta?"},
        {"role": "assistant", "tool_calls": [...]},
        {"role": "tool", "name": "KendraAdvancedRAGQuery", "content": "{...}"},
        {"role": "assistant", "content": "Cross app access in Okta..."}
    ],
    "source_docs": [...],
    "confidence_score": 0.85,
    # ... other state fields
}
```

## MCP Integration

### Automatic Tool Discovery

```python
client = MultiServerMCPClient({
    "kendra": {
        "url": "http://.../kendra/mcp",
        "transport": "streamable_http"
    },
    "websearch": {
        "url": "http://.../websearch/mcp",
        "transport": "streamable_http"
    }
})

tools = await client.get_tools()
# Returns: [KendraAdvancedRAGQuery, WebSearch, ...]
```

### MCP Response Structure

```json
{
  "queries": ["okta sso", "single sign-on"],
  "results": [
    {
      "id": "...",
      "title": "SSO Overview",
      "uri": "https://...",
      "text": "SSO allows...",
      "confidence": "HIGH"
    }
  ],
  "confidence_score": 0.85,
  "datasource_filter": ["uuid1", "uuid2"]
}
```

## Dependencies

```txt
# Core (required)
langgraph>=0.2.0
langchain>=0.3.0
langchain-core>=0.3.0
langchain-aws>=0.2.0
langchain-mcp-adapters>=0.1.0

# Utilities
python-dotenv>=1.0.0
boto3>=1.34.0
```

## Troubleshooting

### MCP Connection Issues
```bash
# Test MCP endpoint
curl http://internal-enhanced-kendra-mcp-alb-645566973.us-west-2.elb.amazonaws.com/kendra/mcp
```

### Deployment Verification
```bash
# Check graph compiles
python -c "from graph_deployment import compiled_graph; print(compiled_graph)"
```

### LangSmith Tracing
Enable for debugging:
```bash
export LANGSMITH_API_KEY=ls_...
export LANGSMITH_TRACING_V2=true
```

## Support

For issues:
1. Check environment variables are set
2. Verify MCP endpoints are accessible
3. Enable LangSmith tracing for debugging
4. Review CloudWatch logs (in deployment)
