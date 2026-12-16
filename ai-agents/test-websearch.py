"""
Test script for Enhanced WebSearch MCP Server v2
"""
import httpx
import json
import asyncio

MCP_ENDPOINT = "http://localhost:8080/websearch/mcp"

async def call_mcp_tool(tool_name: str, arguments: dict):
    """Call an MCP tool via SSE endpoint"""
    
    request_payload = {
        "jsonrpc": "2.0",
        "method": "tools/call",
        "params": {
            "name": tool_name,
            "arguments": arguments
        },
        "id": 1
    }
    
    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            MCP_ENDPOINT,
            json=request_payload,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream"
            }
        )
        
        if response.status_code != 200:
            print(f"Error: HTTP {response.status_code}")
            print(response.text)
            return None
        
        # Parse SSE response
        result = None
        for line in response.text.split('\n'):
            if line.startswith('data: '):
                data = line[6:]  # Remove 'data: ' prefix
                try:
                    parsed = json.loads(data)
                    if 'result' in parsed:
                        result = parsed['result']
                except json.JSONDecodeError:
                    continue
        
        return result

async def main():
    print("Testing Enhanced WebSearch MCP Server v2\n")
    
    # Test 1: Basic Multi-Query Search
    print("=" * 70)
    print("Test 1: Basic Multi-Query Search (No Reranking)")
    print("=" * 70)
    result = await call_mcp_tool("domain_restricted_web_search", {
        "queries": [
            "OAuth 2.0 authentication",
            "OAuth authorization flow"
        ],
        "max_results_per_query": 5,
        "enable_reranking": False
    })
    if result:
        content = result.get('content', [{}])[0].get('text', '')
        if content:
            data = json.loads(content)
            print(f"Success: {data.get('success')}")
            print(f"Queries: {data.get('queries')}")
            print(f"Total Results: {data.get('total_results')}")
            print(f"Reranked: {data.get('reranked')}")
            print(f"Allowed Domains: {data.get('allowed_domains')}")
            print(f"\nFirst 3 results:")
            for r in data.get('results', [])[:3]:
                print(f"\n{r['position']}. {r['title']}")
                print(f"   URL: {r['link']}")
                print(f"   Snippet: {r.get('snippet', 'N/A')[:150]}...")
                print(f"   Query: {r['query']}")
    print()
    
    # Test 2: Search with Original Query and Reranking
    print("=" * 70)
    print("Test 2: Multi-Query with Original Query and Reranking")
    print("=" * 70)
    result = await call_mcp_tool("domain_restricted_web_search", {
        "original_query": "How does Okta handle OAuth authentication?",
        "queries": [
            "Okta OAuth 2.0 implementation",
            "Okta authorization server",
            "Okta OAuth flows"
        ],
        "max_results_per_query": 8,
        "rerank_top_n": 5,
        "enable_reranking": True
    })
    if result:
        content = result.get('content', [{}])[0].get('text', '')
        if content:
            data = json.loads(content)
            print(f"Success: {data.get('success')}")
            print(f"Original Query: {data.get('original_query')}")
            print(f"Expanded Queries: {data.get('queries')}")
            print(f"Total Results: {data.get('total_results')}")
            print(f"Reranked: {data.get('reranked')}")
            print(f"\nTop 5 Reranked Results:")
            for r in data.get('results', [])[:5]:
                print(f"\n{r['position']}. {r['title']}")
                print(f"   URL: {r['link']}")
                print(f"   Snippet: {r.get('snippet', 'N/A')[:150]}...")
                print(f"   Score: {r.get('score', 'N/A')}")
                print(f"   Source Query: {r['query']}")
    print()
    
    # Test 3: Auth0-specific Search
    print("=" * 70)
    print("Test 3: Auth0-Specific Search with Reranking")
    print("=" * 70)
    result = await call_mcp_tool("domain_restricted_web_search", {
        "original_query": "Auth0 social login setup",
        "queries": [
            "Auth0 social connections",
            "Auth0 Google login",
            "Auth0 Facebook authentication"
        ],
        "max_results_per_query": 5,
        "rerank_top_n": 10,
        "enable_reranking": True
    })
    if result:
        content = result.get('content', [{}])[0].get('text', '')
        if content:
            data = json.loads(content)
            print(f"Success: {data.get('success')}")
            print(f"Original Query: {data.get('original_query')}")
            print(f"Total Results: {data.get('total_results')}")
            print(f"\nAll Results:")
            for r in data.get('results', []):
                domain = "okta.com" if "okta.com" in r['link'] else "auth0.com"
                print(f"\n{r['position']}. [{domain}] {r['title']}")
                print(f"   URL: {r['link']}")
                print(f"   Snippet: {r.get('snippet', 'N/A')[:100]}...")
                print(f"   Score: {r.get('score', 'N/A')}")
    print()
    
    # Test 4: Single Query Search (Testing default parameters)
    print("=" * 70)
    print("Test 4: Single Query Search with Defaults")
    print("=" * 70)
    result = await call_mcp_tool("domain_restricted_web_search", {
        "queries": ["Okta SAML authentication"]
        # Using all default parameters: max_results_per_query=10, rerank_top_n=5, enable_reranking=True
    })
    if result:
        content = result.get('content', [{}])[0].get('text', '')
        if content:
            data = json.loads(content)
            print(f"Success: {data.get('success')}")
            print(f"Query: {data.get('queries')}")
            print(f"Total Results: {data.get('total_results')}")
            print(f"Reranked: {data.get('reranked')} (default: True)")
            print(f"\nResults:")
            for r in data.get('results', []):
                print(f"\n{r['position']}. {r['title']}")
                print(f"   URL: {r['link']}")
                print(f"   Snippet: {r.get('snippet', 'N/A')[:120]}...")
                print(f"   Score: {r.get('score', 'N/A')}")
    print()
    
    print("\n" + "=" * 70)
    print("FETCH WEB CONTENT TESTS")
    print("=" * 70 + "\n")
    
    # Test 5: Fetch Web Content from Okta
    print("=" * 70)
    print("Test 5: Fetch Web Content from Okta Domain")
    print("=" * 70)
    result = await call_mcp_tool("fetch_web_content", {
        "url": "https://developer.okta.com/docs/concepts/oauth-openid/"
    })
    if result:
        content = result.get('content', [{}])[0].get('text', '')
        if content:
            data = json.loads(content)
            print(f"Success: {data.get('success')}")
            print(f"URL: {data.get('url')}")
            print(f"Content Length: {data.get('content_length')} characters")
            print(f"\nContent Preview (first 500 chars):")
            print(data.get('content', '')[:500])
    print()
    
    # Test 6: Fetch Web Content from Auth0
    print("=" * 70)
    print("Test 6: Fetch Web Content from Auth0 Domain")
    print("=" * 70)
    result = await call_mcp_tool("fetch_web_content", {
        "url": "https://auth0.com/docs/authenticate/protocols/oauth"
    })
    if result:
        content = result.get('content', [{}])[0].get('text', '')
        if content:
            data = json.loads(content)
            print(f"Success: {data.get('success')}")
            print(f"URL: {data.get('url')}")
            print(f"Content Length: {data.get('content_length')} characters")
            print(f"\nContent Preview (first 300 chars):")
            print(data.get('content', '')[:300])
    print()
    
    # Test 7: Invalid Domain (should fail)
    print("=" * 70)
    print("Test 7: Fetch from Invalid Domain (should fail)")
    print("=" * 70)
    result = await call_mcp_tool("fetch_web_content", {
        "url": "https://example.com"
    })
    if result:
        content = result.get('content', [{}])[0].get('text', '')
        if content:
            data = json.loads(content)
            print(f"Success: {data.get('success')}")
            print(f"Error: {data.get('error', 'N/A')}")
    print()
    
    print("\n" + "=" * 70)
    print("✅ ALL TESTS COMPLETED!")
    print("=" * 70)
    print("\nTest Summary:")
    print("  • Search Tests: 4 (multi-query, reranking, single query, defaults)")
    print("  • Content Fetch Tests: 3 (Okta, Auth0, invalid domain)")
    print("  • Domain Restriction: okta.com and auth0.com only")
    print("  • Reranking: AWS Bedrock Cohere Rerank v3.5")
    print("=" * 70)

if __name__ == "__main__":
    asyncio.run(main())
