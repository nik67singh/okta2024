"""
Simple test client for MCP server using httpx for SSE
"""
import httpx
import json
import asyncio

MCP_ENDPOINT = "http://localhost:8080/kendra/mcp"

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
    
    async with httpx.AsyncClient(timeout=60.0) as client:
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
    print("Testing MCP Server Tools\n")
    
    # Test 1: Simple Kendra Query
    print("=" * 60)
    print("Test 1: KendraQueryTool (Same query as Advanced RAG)")
    print("=" * 60)
    result = await call_mcp_tool("KendraQueryTool", {
        "query": "explain okta authentication",
        "region": "us-west-2",
        "indexId": "6ff4903b-7d5c-4489-8b89-06e3ee091fda"
    })
    if result:
        # Check if we got results
        content = result.get('content', [{}])[0].get('text', '')
        if content:
            data = json.loads(content)
            print(f"Total results: {data.get('total_results_count', 0)}")
            print(f"Results: {len(data.get('results', []))}")
            if data.get('results'):
                print(json.dumps(data, indent=2))
            else:
                print("No results found!")
                print(json.dumps(data, indent=2))
    print()
    
    # Test 2: Advanced RAG Query
    print("=" * 60)
    print("Test 2: KendraAdvancedRAGQuery (Multiple queries)")
    print("=" * 60)
    result = await call_mcp_tool("KendraAdvancedRAGQuery", {
        "queries": [
            "explain okta authentication",
            "what is okta SSO",
            "okta multi-factor authentication"
        ],
        "indexId": "6ff4903b-7d5c-4489-8b89-06e3ee091fda",
        "enable_reranking": True,
        "enable_excel_processing": True,
        "max_results": 5
    })
    if result:
        print(f"Full result: {json.dumps(result, indent=2)}")
        content = result.get('content', [{}])[0].get('text', '')
        if content:
            try:
                data = json.loads(content)
                print(f"Queries executed: {data.get('queries', [])}")
                print(f"Total raw results: {data.get('total_raw_results', 0)}")
                print(f"Final results: {len(data.get('results', []))}")
                print(f"Features used: {data.get('features_used', {})}")
            except json.JSONDecodeError as e:
                print(f"JSON decode error: {e}")
                print(f"Content received: {content}")
        else:
            print("No content in response")
    else:
        print("No result returned")
    print()
    
    # Test 3: Advanced RAG Query with Datasource Filtering
    print("=" * 60)
    print("Test 3: KendraAdvancedRAGQuery (With Datasource Filter)")
    print("=" * 60)
    result = await call_mcp_tool("KendraAdvancedRAGQuery", {
        "queries": [
            "What's the best solution for managing access to applications?"
        ],
        "indexId": "e552510f-7d43-48d3-99c5-33e907097bb0",
        "datasource_ids": [
            "7a10be54-3147-45d5-8418-a9e04152edf0",
            "79bae989-b2aa-4190-8a94-123a185524f4",
            "270536af-0d1b-4068-a346-193d64fc926a",
            "e5b74966-992f-4f9a-8c61-4fa689b23e61",
            "6a5f6020-3203-41e2-a6de-aa96b95b250f"
        ],
        "enable_reranking": True,
        "enable_excel_processing": True,
        "max_results": 5
    })
    if result:
        content = result.get('content', [{}])[0].get('text', '')
        if content:
            try:
                data = json.loads(content)
                print(f"Query: {data.get('queries', [])}")
                print(f"Datasource filter: {data.get('datasource_filter', [])}")
                print(f"Total raw results: {data.get('total_raw_results', 0)}")
                print(f"Final results: {len(data.get('results', []))}")
                print(f"Features used: {data.get('features_used', {})}")
                if data.get('results'):
                    print("\nFirst result:")
                    print(json.dumps(data['results'][0], indent=2))
            except json.JSONDecodeError as e:
                print(f"JSON decode error: {e}")
                print(f"Content received: {content}")
        else:
            print("No content in response")
    else:
        print("No result returned")
    print()

if __name__ == "__main__":
    asyncio.run(main())
