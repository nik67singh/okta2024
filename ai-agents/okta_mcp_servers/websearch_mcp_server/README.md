# Enhanced WebSearch MCP Server v2

## Overview

Enhanced version of the WebSearch MCP server with:
- ✅ Domain restriction (okta.com and auth0.com only)
- ✅ Multiple query support
- ✅ Optional original query tracking
- ✅ AWS Bedrock Cohere reranking
- ✅ DDGS library integration (better than HTML scraping)
- ✅ Automatic deduplication

## Key Features

### 1. Domain Restriction
All searches are automatically restricted to:
- `okta.com`
- `auth0.com`

### 2. Multiple Queries
Accept a list of queries instead of a single query for better coverage:
```python
queries = [
    "OAuth 2.0 authentication",
    "How does OAuth work",
    "OAuth authorization flow"
]
```

### 3. Optional Original Query
Track the original user query separately from the expanded queries:
```python
original_query = "Explain OAuth"
queries = ["OAuth 2.0 authentication", "OAuth authorization flow"]
```

### 4. Reranking with AWS Bedrock
Uses Cohere Rerank v3.5 model via AWS Bedrock to rerank combined results.

### 5. DDGS Library
Uses the official `duckduckgo-search` Python library instead of HTML scraping:
- More reliable
- Better rate limiting
- Cleaner API
- No HTML parsing needed

## API Reference

### Tool: `domain_restricted_web_search`

Search Okta.com and Auth0.com with multiple queries and optional reranking.

**Parameters:**
- `queries` (List[str], required): List of search queries
- `original_query` (str, optional): Original user query for context
- `max_results_per_query` (int, optional): Max results per query (default: 10)
- `rerank_top_n` (int, optional): Top N results after reranking (default: max_results_per_query)
- `enable_reranking` (bool, optional): Enable AWS Bedrock reranking (default: True)

**Returns:**
```json
{
  "success": true,
  "original_query": "Explain OAuth",
  "queries": ["OAuth 2.0 authentication", "OAuth authorization flow"],
  "total_results": 15,
  "reranked": true,
  "allowed_domains": ["okta.com", "auth0.com"],
  "results": [
    {
      "position": 1,
      "title": "OAuth 2.0 Overview",
      "link": "https://developer.okta.com/docs/concepts/oauth-openid/",
      "snippet": "OAuth 2.0 is an authorization framework...",
      "query": "OAuth 2.0 authentication",
      "score": 0.95
    }
  ]
}
```

### Tool: `fetch_web_content`

Fetch and parse content from okta.com or auth0.com URLs.

**Parameters:**
- `url` (str, required): URL to fetch (must be from allowed domains)

**Returns:**
```json
{
  "success": true,
  "url": "https://developer.okta.com/docs/concepts/oauth-openid/",
  "content": "Cleaned text content...",
  "content_length": 5000
}
```

## Test Examples

### Example 1: Basic Multi-Query Search

```bash
curl -X POST http://localhost:8080/websearch/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{
    "jsonrpc": "2.0",
    "method": "tools/call",
    "params": {
      "name": "domain_restricted_web_search",
      "arguments": {
        "queries": [
          "OAuth 2.0 authentication",
          "OAuth authorization flow",
          "OAuth token management"
        ],
        "max_results_per_query": 5
      }
    },
    "id": 1
  }'
```

### Example 2: Search with Original Query and Reranking

```bash
curl -X POST http://localhost:8080/websearch/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{
    "jsonrpc": "2.0",
    "method": "tools/call",
    "params": {
      "name": "domain_restricted_web_search",
      "arguments": {
        "original_query": "How does Okta handle OAuth authentication?",
        "queries": [
          "Okta OAuth 2.0 implementation",
          "Okta authorization server",
          "Okta OAuth flows"
        ],
        "max_results_per_query": 10,
        "rerank_top_n": 5,
        "enable_reranking": true
      }
    },
    "id": 1
  }'
```

### Example 3: Search Without Reranking

```bash
curl -X POST http://localhost:8080/websearch/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{
    "jsonrpc": "2.0",
    "method": "tools/call",
    "params": {
      "name": "domain_restricted_web_search",
      "arguments": {
        "queries": ["Auth0 SSO setup", "Auth0 social login"],
        "max_results_per_query": 5,
        "enable_reranking": false
      }
    },
    "id": 1
  }'
```

### Example 4: Fetch Web Content

```bash
curl -X POST http://localhost:8080/websearch/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{
    "jsonrpc": "2.0",
    "method": "tools/call",
    "params": {
      "name": "fetch_web_content",
      "arguments": {
        "url": "https://developer.okta.com/docs/concepts/oauth-openid/"
      }
    },
    "id": 1
  }'
```

## Environment Variables

```bash
# AWS Configuration
AWS_REGION=us-west-2

# Server Configuration
HOST=0.0.0.0
PORT=8080
WORKERS=1
LOG_LEVEL=info

# SSL Verification
VERIFY_SSL=true  # Set to false for corporate proxies

# Content Limits
MAX_CONTENT_LENGTH=8000

# FastMCP
FASTMCP_LOG_LEVEL=INFO
```

## Deployment

### Local Testing

```bash
cd okta_mcp_servers/websearch_mcp_server
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Export environment variables
export AWS_REGION=us-west-2
export VERIFY_SSL=true

# Run server
cd app
python server_v2.py
```

### Docker Build

Update the Dockerfile to use server_v2.py:

```dockerfile
# In Dockerfile, change the ENTRYPOINT to:
ENTRYPOINT ["python", "app/server_v2.py"]
```

### Deploy to ECS

```bash
# Update the server file
mv app/server_v2.py app/server.py

# Build and deploy
cd ai-agents
IMAGE_TAG=latest make build
make update-code
```

## Advantages Over Previous Version

| Feature | Old Version | New Version |
|---------|-------------|-------------|
| Search Method | HTML scraping | DDGS library |
| Reliability | Low (bot detection) | High (official API) |
| Domain Restriction | Manual filtering | Built-in site: operator |
| Multiple Queries | No | Yes |
| Original Query Tracking | No | Yes |
| Reranking | No | Yes (AWS Bedrock) |
| Deduplication | No | Yes |
| Rate Limiting | Manual | Library-handled |
| Error Handling | Basic | Retry logic |

## DDGS Library Benefits

1. **No HTML Parsing**: Direct API access
2. **Better Rate Limiting**: Built-in request management
3. **More Reliable**: Less prone to breaking changes
4. **Cleaner Code**: Simpler implementation
5. **Better Results**: More accurate search results

## Migration Path

1. Test v2 locally
2. Compare results with v1
3. Deploy v2 as new service (websearch-v2)
4. Run both in parallel
5. Switch traffic to v2
6. Decommission v1

## Monitoring

Check CloudWatch logs for:
- Search query patterns
- Reranking performance
- Error rates
- Domain restriction effectiveness

## Future Enhancements

- [ ] Add more allowed domains (configurable)
- [ ] Cache search results
- [ ] Add semantic search
- [ ] Support for different reranking models
- [ ] Custom scoring algorithms
- [ ] Result freshness filtering
