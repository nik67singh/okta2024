import asyncio
import os
from fastmcp import Client as MCPClient 


DEFAULT_SERVER_URL = "http://internal-enhanced-kendra-mcp-alb-645566973.us-west-2.elb.amazonaws.com/kendra/mcp"
LOCAL_SERVER_URL = "http://localhost:8080/kendra/mcp"

async def main():
    use_mcp_local = True  # Set to True for local testing
    server_url = LOCAL_SERVER_URL if use_mcp_local  else DEFAULT_SERVER_URL

    print(f"Connecting to MCP server at: {server_url}")
    async with MCPClient(server_url) as client:
        # Basic server interaction
        print('Pinging server...')
        await client.ping()

        # # List available operations        
        tools = await client.list_tools()        
        print("Tools (fastmcp client):")
        for t in tools:
            print(f"- {t.name}")

        # Test KendraAdvancedRAGQuery
        query = "explain okta authentication"
        region = "us-west-2"
        index_id = "6ff4903b-7d5c-4489-8b89-06e3ee091fda"
        
        result = await client.call_tool("KendraAdvancedRAGQuery", {
            "query": query,
            "region": region,
            "indexId": index_id,
            "enable_multi_query": True,
            "enable_reranking": True,
            "max_results": 5
        })
        print(f"\nResult of KendraAdvancedRAGQuery for query '{query}':")
        print(f"Total results: {result[0].content[0].text if result else 'None'}")

if __name__ == "__main__":
    asyncio.run(main())