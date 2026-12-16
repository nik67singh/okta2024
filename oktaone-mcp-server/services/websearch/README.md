# Enhanced WebSearch MCP Server v3

## Overview

Enhanced version of the WebSearch MCP server with:
- ✅ Domain restriction (okta.com and auth0.com only)
- ✅ Multiple query support
- ✅ Optional original query tracking
- ✅ AWS Bedrock Cohere reranking
- ✅ **Google Programmable Search Engine (PSE)** integration
- ✅ **BM25-based web scraping** for meaningful page excerpts
- ✅ Automatic deduplication
- ✅ ECS Fargate deployment

## Key Features

### 1. Domain Restriction
All searches are automatically restricted to:
- `okta.com`
- `auth0.com`
- `oktacredentials.dev`
- `github.com/auth0`
- `github.com/okta`
- `docs.fga.dev`

### 2. Google Programmable Search Engine
Uses Google Custom Search API for reliable, high-quality search results:
- No bot detection issues
- Consistent, fast results
- Credentials stored securely in AWS Secrets Manager

### 3. BM25 Web Scraping
Since Google snippets are often truncated and useless, we scrape the actual pages
and use BM25 ranking to extract the most relevant excerpts:
- Parallel web scraping with ThreadPoolExecutor
- BM25 ranking of page chunks for relevance
- Returns meaningful excerpts instead of useless Google snippets

### 4. Multiple Queries
Accept a list of queries instead of a single query for better coverage:
```python
queries = [
    "OAuth 2.0 authentication",
    "How does OAuth work",
    "OAuth authorization flow"
]
```

### 5. Optional Original Query
Track the original user query separately from the expanded queries:
```python
original_query = "Explain OAuth"
queries = ["OAuth 2.0 authentication", "OAuth authorization flow"]
```

### 6. Reranking with AWS Bedrock
Uses Cohere Rerank v3.5 model via AWS Bedrock to rerank combined results.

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

# Google Search Credentials (loaded from AWS Secrets Manager)
# The secret should contain GOOGLE_API_KEY and GOOGLE_CSE_ID
GOOGLE_CREDENTIALS_SECRET=google-search-credentials

# Server Configuration
HOST=0.0.0.0
PORT=8080
WORKERS=1
LOG_LEVEL=info

# SSL Verification
DISABLE_SSL_VERIFY=false  # Set to true for corporate proxies

# Content Limits
MAX_CONTENT_LENGTH=8000

# FastMCP
FASTMCP_LOG_LEVEL=INFO
```

## AWS Secrets Manager Setup

Create a secret in AWS Secrets Manager with the following JSON structure:

```json
{
  "GOOGLE_API_KEY": "your-google-api-key",
  "GOOGLE_CSE_ID": "your-custom-search-engine-id"
}
```

### Getting Google API Credentials

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select existing one
3. Enable the "Custom Search API"
4. Create API credentials (API Key)
5. Go to [Programmable Search Engine](https://programmablesearchengine.google.com/)
6. Create a new search engine
7. Get the Search Engine ID (cx parameter)

## Deployment

### Prerequisites

Before deploying to ECS/Fargate, ensure you have:

1. **AWS Resources Created:**
   - ECS Cluster
   - ALB (Application Load Balancer) - internal or public
   - ALB Listener (HTTP/HTTPS)
   - Subnets (preferably private with NAT gateway)
   - Security Groups
   - IAM Roles (ecsTaskExecutionRole, ecsTaskRole)

2. **Secrets in AWS Secrets Manager:**
   - `mcp-servers-auth0-config` - Auth0 configuration (domain, audience, issuer)

### Required Environment Variables

Export these before running the deploy script:

```bash
# Network Configuration
export SUBNET_IDS="subnet-xxx,subnet-yyy"
export SECURITY_GROUP_IDS="sg-xxx"

# IAM Roles
export EXECUTION_ROLE_ARN="arn:aws:iam::ACCOUNT_ID:role/ecsTaskExecutionRole"
export TASK_ROLE_ARN="arn:aws:iam::ACCOUNT_ID:role/ecsTaskRole"

# ALB Configuration
export ALB_ARN="arn:aws:elasticloadbalancing:REGION:ACCOUNT_ID:loadbalancer/app/ALB_NAME/xxx"
export ALB_LISTENER_ARN="arn:aws:elasticloadbalancing:REGION:ACCOUNT_ID:listener/app/ALB_NAME/xxx/yyy"

# Optional
export AWS_REGION="us-west-2"
export CLUSTER_NAME="okta-mcp-cluster"
export EXCLUDE_SERVERS="kendra-mcp"  # Skip specific servers
```

### Getting Values from Existing Infrastructure

```bash
# Get network config from existing ECS service
aws ecs describe-services --cluster YOUR_CLUSTER --services YOUR_SERVICE --region REGION \
  --query 'services[0].networkConfiguration.awsvpcConfiguration' --output json

# Get IAM roles from task definition
TASK_DEF=$(aws ecs describe-services --cluster YOUR_CLUSTER --services YOUR_SERVICE --region REGION \
  --query 'services[0].taskDefinition' --output text)
aws ecs describe-task-definition --task-definition $TASK_DEF --region REGION \
  --query 'taskDefinition.{ExecutionRole:executionRoleArn,TaskRole:taskRoleArn}'

# Get ALB ARN
aws elbv2 describe-load-balancers --names YOUR_ALB_NAME --region REGION \
  --query 'LoadBalancers[0].LoadBalancerArn' --output text

# Get Listener ARN
aws elbv2 describe-listeners --load-balancer-arn ALB_ARN --region REGION \
  --query 'Listeners[0].ListenerArn' --output text
```

### Local Testing

```bash
cd okta_mcp_servers/websearch_mcp_server

# Set up Python environment
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Export environment variables
export AWS_REGION=us-west-2
export GOOGLE_CREDENTIALS_SECRET=google-search-credentials
# Or for local dev, set credentials directly:
# export GOOGLE_API_KEY=your-api-key
# export GOOGLE_CSE_ID=your-cse-id
export SERVER_PORT=8081

# Run server
cd app
python server.py
```

### Docker Build

```bash
# Build the websearch server image
cd ai-agents
./scripts/build_push.sh
```

### Deploy to ECS

The websearch server runs as a single container (no sidecar needed):

| Container | Port | Description |
|-----------|------|-------------|
| websearch_mcp_server | 8081 | Main MCP server with Google PSE |

```bash
# Deploy all servers (excluding kendra-mcp)
export EXCLUDE_SERVERS="kendra-mcp"
./scripts/deploy_all.sh
```

### Port Configuration

The websearch server runs on port **8081**:

- `deploy.env`: `PORT=8081`
- `env.list`: `SERVER_PORT=8081`
- ALB routes `/websearch*` to port 8081

### Health Check

The health endpoint is at `/websearch/health` and checks:
- **Google Search**: Verifies API credentials are configured
- **Bedrock**: Verifies AWS Bedrock for reranking is accessible

```bash
# Check target health
aws elbv2 describe-target-health \
  --target-group-arn $(aws elbv2 describe-target-groups --names mcp-websearch-mcp-server-tg --region us-west-2 \
    --query 'TargetGroups[0].TargetGroupArn' --output text) \
  --region us-west-2
```

### Troubleshooting

**Target unhealthy - Timeout:**
- Security group doesn't allow ALB traffic on container port
- Fix: Add ingress rule for port 8081 from ALB security group

**Target unhealthy - 500 error:**
- Application error - check container logs
- Fix: `aws logs tail /ecs/websearch_mcp_server --since 10m --region us-west-2`

**Google Search not responding:**
- Check if credentials are in Secrets Manager
- Fix: Verify `GOOGLE_CREDENTIALS_SECRET` points to correct secret name

## Advantages Over Previous Version

| Feature | Old Version (SearxNG) | New Version (Google PSE) |
|---------|----------------------|-------------------------|
| Search Method | SearXNG aggregator | Google Custom Search API |
| Reliability | Medium (Google blocks) | High (official API) |
| Snippets | SearXNG aggregated | BM25-ranked page excerpts |
| Infrastructure | Sidecar container | Single container |
| Cost | Self-hosted | Pay per query ($5/1000) |
| Rate Limiting | SearXNG-handled | Google API limits |
| Setup | Complex (sidecar) | Simple (secrets only) |

## Google PSE Benefits

1. **Reliable**: Official Google API, no bot detection
2. **High Quality**: Google search ranking quality
3. **BM25 Excerpts**: Meaningful page excerpts, not useless snippets
4. **Simple Deployment**: No sidecar container needed
5. **Secure**: Credentials stored in AWS Secrets Manager

## Migration Path

1. Create Google PSE and get API credentials
2. Store credentials in AWS Secrets Manager
3. Update GOOGLE_CREDENTIALS_SECRET environment variable
4. Deploy new version (no sidecar needed)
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
