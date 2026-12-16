#!/usr/bin/env python3
"""
Local Test Script for WebSearch MCP Server

This script allows quick local testing of the websearch MCP server.
Run the server first, then use this script to test various endpoints.

Features tested:
- Google Programmable Search Engine (PSE)
- Domain restriction (okta.com, auth0.com, github.com/okta, etc.)
- BM25-ranked web scraping for meaningful excerpts
- Bedrock Cohere reranking

Usage:
    # Start the server first (in another terminal):
    cd app && export AUTH0_ENABLED=false && python server.py

    # Then run this test script:
    python tests/test_local.py

    # Or run specific tests:
    python tests/test_local.py --test search
    python tests/test_local.py --test health
    python tests/test_local.py --test scrape
    python tests/test_local.py --test all
"""

import asyncio
import argparse
import json
import sys
import time
from typing import Any, Dict, Optional

try:
    import httpx
except ImportError:
    print("❌ httpx not installed. Run: pip install httpx")
    sys.exit(1)


# Configuration
SERVER_URL = "http://localhost:8080"
MCP_ENDPOINT = f"{SERVER_URL}/websearch/mcp"
HEALTH_ENDPOINT = f"{SERVER_URL}/health"
DETAILED_HEALTH_ENDPOINT = f"{SERVER_URL}/websearch/health"
TOOLS_ENDPOINT = f"{SERVER_URL}/websearch/tools/inspect"

# Test timeout
TIMEOUT = 120.0


class Colors:
    """ANSI color codes for terminal output."""
    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    RESET = "\033[0m"
    BOLD = "\033[1m"


def print_header(title: str):
    """Print a formatted header."""
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}  {title}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.RESET}\n")


def print_success(message: str):
    """Print a success message."""
    print(f"{Colors.GREEN}✅ {message}{Colors.RESET}")


def print_error(message: str):
    """Print an error message."""
    print(f"{Colors.RED}❌ {message}{Colors.RESET}")


def print_info(message: str):
    """Print an info message."""
    print(f"{Colors.CYAN}ℹ️  {message}{Colors.RESET}")


def print_warning(message: str):
    """Print a warning message."""
    print(f"{Colors.YELLOW}⚠️  {message}{Colors.RESET}")


async def call_mcp_tool(tool_name: str, arguments: Dict[str, Any]) -> Optional[Dict]:
    """
    Call an MCP tool via the SSE endpoint.
    
    Args:
        tool_name: Name of the MCP tool to call
        arguments: Tool arguments
        
    Returns:
        Tool result or None if error
    """
    request_payload = {
        "jsonrpc": "2.0",
        "method": "tools/call",
        "params": {
            "name": tool_name,
            "arguments": arguments
        },
        "id": 1
    }
    
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.post(
            MCP_ENDPOINT,
            json=request_payload,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream"
            }
        )
        
        if response.status_code != 200:
            print_error(f"HTTP {response.status_code}: {response.text}")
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
                    elif 'error' in parsed:
                        print_error(f"MCP Error: {parsed['error']}")
                        return None
                except json.JSONDecodeError:
                    continue
        
        return result


async def test_health_check():
    """Test the basic health check endpoint."""
    print_header("Testing Basic Health Check")
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            start = time.time()
            response = await client.get(HEALTH_ENDPOINT)
            elapsed = time.time() - start
            
            if response.status_code == 200:
                data = response.json()
                print_success(f"Health check passed in {elapsed:.3f}s")
                print(f"   Status: {data.get('status', 'unknown')}")
                print(f"   Service: {data.get('service', 'unknown')}")
                print(f"   Bedrock Status: {data.get('bedrock_status', 'unknown')}")
                return True
            else:
                print_error(f"Health check failed: HTTP {response.status_code}")
                return False
    except httpx.ConnectError:
        print_error("Cannot connect to server. Is it running?")
        print_info(f"Expected server at: {SERVER_URL}")
        return False
    except Exception as e:
        print_error(f"Health check error: {e}")
        return False


async def test_detailed_health():
    """Test the detailed health check endpoint."""
    print_header("Testing Detailed Health Check")
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            start = time.time()
            response = await client.get(DETAILED_HEALTH_ENDPOINT)
            elapsed = time.time() - start
            
            if response.status_code == 200:
                data = response.json()
                print_success(f"Detailed health check passed in {elapsed:.3f}s")
                print(f"\n{Colors.CYAN}Response:{Colors.RESET}")
                print(json.dumps(data, indent=2))
                return True
            else:
                print_error(f"Detailed health check failed: HTTP {response.status_code}")
                return False
    except Exception as e:
        print_error(f"Detailed health check error: {e}")
        return False


async def test_tools_inspect():
    """Test the tools inspection endpoint."""
    print_header("Testing Tools Inspection")
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(TOOLS_ENDPOINT)
            
            if response.status_code == 200:
                data = response.json()
                tools = data.get('tools', [])
                print_success(f"Found {len(tools)} tools")
                for tool in tools:
                    print(f"\n   📦 {Colors.BOLD}{tool['name']}{Colors.RESET}")
                    print(f"      {tool.get('description', 'No description')[:100]}...")
                return True
            else:
                print_error(f"Tools inspect failed: HTTP {response.status_code}")
                return False
    except Exception as e:
        print_error(f"Tools inspect error: {e}")
        return False


async def test_simple_search():
    """Test a simple Google search without reranking."""
    print_header("Testing Google Search (No Reranking)")
    
    try:
        start = time.time()
        result = await call_mcp_tool(
            "domain_restricted_web_search",
            {
                "queries": ["okta authentication guide"],
                "max_results": 3,
                "enable_reranking": False,
                "enable_web_scraping": False
            }
        )
        elapsed = time.time() - start
        
        if result:
            # Parse the content if it's a string
            content = result.get('content', [])
            if content and isinstance(content[0], dict):
                text = content[0].get('text', '{}')
                try:
                    data = json.loads(text)
                    print_success(f"Google search completed in {elapsed:.3f}s")
                    print(f"   Search engine: {data.get('search_engine', 'google')}")
                    print(f"   Total results: {data.get('total_results', 0)}")
                    print(f"   Reranked: {data.get('reranked', False)}")
                    
                    results = data.get('results', [])
                    print(f"\n   {Colors.CYAN}Top Results:{Colors.RESET}")
                    for i, r in enumerate(results[:3], 1):
                        print(f"   {i}. {r.get('title', 'No title')[:60]}")
                        print(f"      {r.get('link', 'No link')}")
                    return True
                except json.JSONDecodeError:
                    print_warning("Could not parse result JSON")
                    print(text[:500])
                    return True
        else:
            print_error("No result returned")
            return False
    except Exception as e:
        print_error(f"Search error: {e}")
        return False


async def test_search_with_reranking():
    """Test search with Bedrock reranking enabled."""
    print_header("Testing Search with Reranking")
    
    try:
        start = time.time()
        result = await call_mcp_tool(
            "domain_restricted_web_search",
            {
                "queries": ["how to implement SSO with okta"],
                "max_results": 5,
                "enable_reranking": True,
                "enable_web_scraping": False
            }
        )
        elapsed = time.time() - start
        
        if result:
            content = result.get('content', [])
            if content and isinstance(content[0], dict):
                text = content[0].get('text', '{}')
                try:
                    data = json.loads(text)
                    print_success(f"Search with reranking completed in {elapsed:.3f}s")
                    print(f"   Total results: {data.get('total_results', 0)}")
                    print(f"   Reranked: {data.get('reranked', False)}")
                    
                    # Show performance metrics
                    perf = data.get('performance', {})
                    if perf:
                        print(f"\n   {Colors.CYAN}Performance:{Colors.RESET}")
                        print(f"   Search time: {perf.get('search_time_seconds', 'N/A')}s")
                        print(f"   Rerank time: {perf.get('rerank_time_seconds', 'N/A')}s")
                    
                    return True
                except json.JSONDecodeError:
                    print_warning("Could not parse result JSON")
                    return True
        else:
            print_error("No result returned")
            return False
    except Exception as e:
        print_error(f"Search with reranking error: {e}")
        return False


async def test_search_with_scraping():
    """Test search with BM25-ranked web scraping enabled."""
    print_header("Testing Search with BM25 Web Scraping")
    
    try:
        start = time.time()
        result = await call_mcp_tool(
            "domain_restricted_web_search",
            {
                "queries": ["auth0 getting started"],
                "max_results": 3,
                "enable_reranking": False,
                "enable_web_scraping": True,
                "num_pages_to_scrape": 2
            }
        )
        elapsed = time.time() - start
        
        if result:
            content = result.get('content', [])
            if content and isinstance(content[0], dict):
                text = content[0].get('text', '{}')
                try:
                    data = json.loads(text)
                    print_success(f"Search with BM25 scraping completed in {elapsed:.3f}s")
                    print(f"   Search engine: {data.get('search_engine', 'unknown')}")
                    print(f"   Total results: {data.get('total_results', 0)}")
                    
                    # Show features used
                    features = data.get('features_used', {})
                    if features:
                        print(f"\n   {Colors.CYAN}Features Used:{Colors.RESET}")
                        print(f"   BM25 content ranking: {features.get('bm25_content_ranking', False)}")
                        print(f"   Pages scraped: {features.get('pages_scraped', 0)}")
                        print(f"   Domain filtering: {features.get('domain_filtering', False)}")
                    
                    results = data.get('results', [])
                    for r in results[:1]:
                        full_content = r.get('full_content', '')
                        if full_content:
                            print(f"\n   {Colors.CYAN}BM25-Ranked Scraped Content:{Colors.RESET}")
                            print(f"   {full_content[:400]}...")
                    
                    return True
                except json.JSONDecodeError:
                    print_warning("Could not parse result JSON")
                    return True
        else:
            print_error("No result returned")
            return False
    except Exception as e:
        print_error(f"Search with scraping error: {e}")
        return False


async def test_multiple_queries():
    """Test search with multiple queries."""
    print_header("Testing Multiple Queries")
    
    try:
        start = time.time()
        result = await call_mcp_tool(
            "domain_restricted_web_search",
            {
                "queries": [
                    "okta oauth implementation",
                    "auth0 oauth tutorial"
                ],
                "original_query": "How to implement OAuth?",
                "max_results": 5,
                "enable_reranking": True,
                "enable_web_scraping": False
            }
        )
        elapsed = time.time() - start
        
        if result:
            content = result.get('content', [])
            if content and isinstance(content[0], dict):
                text = content[0].get('text', '{}')
                try:
                    data = json.loads(text)
                    print_success(f"Multi-query search completed in {elapsed:.3f}s")
                    print(f"   Original query: {data.get('original_query', 'N/A')}")
                    print(f"   Queries used: {data.get('queries', [])}")
                    print(f"   Total results: {data.get('total_results', 0)}")
                    return True
                except json.JSONDecodeError:
                    print_warning("Could not parse result JSON")
                    return True
        else:
            print_error("No result returned")
            return False
    except Exception as e:
        print_error(f"Multiple queries error: {e}")
        return False


async def run_all_tests():
    """Run all tests."""
    print_header("WebSearch MCP Server - Local Test Suite")
    print_info(f"Server URL: {SERVER_URL}")
    print_info(f"Timeout: {TIMEOUT}s")
    
    results = {}
    
    # Test health first
    results['health'] = await test_health_check()
    if not results['health']:
        print_error("\nServer not reachable. Aborting remaining tests.")
        return results
    
    # Run remaining tests
    results['detailed_health'] = await test_detailed_health()
    results['tools_inspect'] = await test_tools_inspect()
    results['simple_search'] = await test_simple_search()
    results['search_reranking'] = await test_search_with_reranking()
    results['search_scraping'] = await test_search_with_scraping()
    results['multiple_queries'] = await test_multiple_queries()
    
    # Summary
    print_header("Test Summary")
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for test_name, passed_test in results.items():
        status = f"{Colors.GREEN}PASSED{Colors.RESET}" if passed_test else f"{Colors.RED}FAILED{Colors.RESET}"
        print(f"   {test_name}: {status}")
    
    print(f"\n   {Colors.BOLD}Total: {passed}/{total} tests passed{Colors.RESET}")
    
    return results


async def main():
    """Main entry point."""
    global SERVER_URL, MCP_ENDPOINT, HEALTH_ENDPOINT, DETAILED_HEALTH_ENDPOINT, TOOLS_ENDPOINT
    
    parser = argparse.ArgumentParser(description="Local test script for WebSearch MCP Server")
    parser.add_argument(
        "--test",
        choices=["all", "health", "search", "rerank", "scrape", "multi"],
        default="all",
        help="Which test to run (default: all)"
    )
    parser.add_argument(
        "--server",
        default=SERVER_URL,
        help=f"Server URL (default: {SERVER_URL})"
    )
    
    args = parser.parse_args()
    
    # Update server URL if provided
    SERVER_URL = args.server
    MCP_ENDPOINT = f"{SERVER_URL}/websearch/mcp"
    HEALTH_ENDPOINT = f"{SERVER_URL}/health"
    DETAILED_HEALTH_ENDPOINT = f"{SERVER_URL}/websearch/health"
    TOOLS_ENDPOINT = f"{SERVER_URL}/websearch/tools/inspect"
    
    # Run tests based on selection
    if args.test == "all":
        await run_all_tests()
    elif args.test == "health":
        await test_health_check()
        await test_detailed_health()
    elif args.test == "search":
        if await test_health_check():
            await test_simple_search()
    elif args.test == "rerank":
        if await test_health_check():
            await test_search_with_reranking()
    elif args.test == "scrape":
        if await test_health_check():
            await test_search_with_scraping()
    elif args.test == "multi":
        if await test_health_check():
            await test_multiple_queries()


if __name__ == "__main__":
    asyncio.run(main())
