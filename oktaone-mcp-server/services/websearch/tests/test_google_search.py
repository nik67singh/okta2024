#!/usr/bin/env python3
"""
Simple test script to directly call Google Custom Search API.

This tests the Google PSE integration WITHOUT running the full MCP server.

Usage:
    # Option 1: Use environment variables for credentials
    export GOOGLE_API_KEY="your-api-key"
    export GOOGLE_CSE_ID="your-cse-id"
    python3 test_google_search.py

    # Option 2: Pass credentials as arguments
    python3 test_google_search.py --api-key "your-api-key" --cse-id "your-cse-id"

    # Option 3: Load from AWS Secrets Manager (requires AWS credentials)
    export AWS_REGION=us-west-2
    export GOOGLE_CREDENTIALS_SECRET=google-search-credentials
    python3 test_google_search.py --use-secrets-manager
"""

import argparse
import json
import os
import sys

try:
    import httpx
except ImportError:
    print("❌ httpx not installed. Run: pip3 install httpx")
    sys.exit(1)


# Google Custom Search API endpoint
GOOGLE_API_ENDPOINT = "https://www.googleapis.com/customsearch/v1"

# Allowed domains for filtering
ALLOWED_DOMAINS = [
    "okta.com",
    "auth0.com",
    "oktacredentials.dev",
    "github.com/auth0",
    "github.com/okta",
    "docs.fga.dev",
]


def load_credentials_from_secrets_manager():
    """Load Google credentials from AWS Secrets Manager."""
    try:
        import boto3
    except ImportError:
        print("❌ boto3 not installed. Run: pip3 install boto3")
        return None, None
    
    secret_name = os.getenv("GOOGLE_CREDENTIALS_SECRET", "google-search-credentials")
    region = os.getenv("AWS_REGION", "us-west-2")
    
    print(f"📦 Loading credentials from AWS Secrets Manager: {secret_name}")
    
    try:
        session = boto3.session.Session()
        client = session.client(service_name='secretsmanager', region_name=region)
        response = client.get_secret_value(SecretId=secret_name)
        secret_data = json.loads(response['SecretString'])
        
        api_key = secret_data.get('GOOGLE_API_KEY', '')
        cse_id = secret_data.get('GOOGLE_CSE_ID', '')
        
        if api_key and cse_id:
            print("✅ Successfully loaded credentials from Secrets Manager")
            return api_key, cse_id
        else:
            print("❌ Credentials loaded but missing GOOGLE_API_KEY or GOOGLE_CSE_ID")
            return None, None
    except Exception as e:
        print(f"❌ Failed to load from Secrets Manager: {e}")
        return None, None


def search_google(query: str, api_key: str, cse_id: str, num_results: int = 5):
    """
    Perform a Google Custom Search.
    
    Args:
        query: Search query
        api_key: Google API key
        cse_id: Custom Search Engine ID
        num_results: Number of results to return (max 10)
    
    Returns:
        List of search results
    """
    params = {
        "key": api_key,
        "cx": cse_id,
        "q": query,
        "num": min(num_results, 10),
    }
    
    print(f"\n🔍 Searching Google for: '{query}'")
    print(f"   API Endpoint: {GOOGLE_API_ENDPOINT}")
    
    with httpx.Client(timeout=30.0) as client:
        response = client.get(GOOGLE_API_ENDPOINT, params=params)
        
        if response.status_code != 200:
            print(f"❌ HTTP Error {response.status_code}")
            print(f"   Response: {response.text[:500]}")
            return []
        
        data = response.json()
        
        # Check for API errors
        if "error" in data:
            print(f"❌ Google API Error: {data['error'].get('message', 'Unknown error')}")
            return []
        
        items = data.get("items", [])
        print(f"✅ Got {len(items)} results from Google")
        
        return items


def filter_by_domain(results: list) -> list:
    """Filter results to only include allowed domains."""
    filtered = []
    for r in results:
        link = r.get("link", "")
        if any(domain in link for domain in ALLOWED_DOMAINS):
            filtered.append(r)
    
    print(f"📋 After domain filtering: {len(filtered)} results")
    return filtered


def display_results(results: list):
    """Display search results in a readable format."""
    if not results:
        print("\n⚠️  No results to display")
        return
    
    print("\n" + "=" * 60)
    print("SEARCH RESULTS")
    print("=" * 60)
    
    for i, r in enumerate(results, 1):
        title = r.get("title", "No title")
        link = r.get("link", "No link")
        snippet = r.get("snippet", "No snippet")
        
        print(f"\n{i}. {title}")
        print(f"   🔗 {link}")
        print(f"   📝 {snippet[:150]}...")


def main():
    parser = argparse.ArgumentParser(description="Test Google Custom Search API")
    parser.add_argument("--api-key", help="Google API key")
    parser.add_argument("--cse-id", help="Google Custom Search Engine ID")
    parser.add_argument("--use-secrets-manager", action="store_true", 
                        help="Load credentials from AWS Secrets Manager")
    parser.add_argument("--query", default="okta authentication setup",
                        help="Search query (default: 'okta authentication setup')")
    parser.add_argument("--num-results", type=int, default=5,
                        help="Number of results (default: 5, max: 10)")
    parser.add_argument("--no-filter", action="store_true",
                        help="Disable domain filtering")
    
    args = parser.parse_args()
    
    # Get credentials
    api_key = args.api_key or os.getenv("GOOGLE_API_KEY")
    cse_id = args.cse_id or os.getenv("GOOGLE_CSE_ID")
    
    # Try Secrets Manager if requested or if no credentials provided
    if args.use_secrets_manager or (not api_key or not cse_id):
        sm_api_key, sm_cse_id = load_credentials_from_secrets_manager()
        if sm_api_key and sm_cse_id:
            api_key = sm_api_key
            cse_id = sm_cse_id
    
    # Validate credentials
    if not api_key:
        print("❌ Missing GOOGLE_API_KEY")
        print("   Set via: --api-key, GOOGLE_API_KEY env var, or --use-secrets-manager")
        sys.exit(1)
    
    if not cse_id:
        print("❌ Missing GOOGLE_CSE_ID (Custom Search Engine ID)")
        print("   Set via: --cse-id, GOOGLE_CSE_ID env var, or --use-secrets-manager")
        sys.exit(1)
    
    print("=" * 60)
    print("GOOGLE CUSTOM SEARCH API TEST")
    print("=" * 60)
    print(f"API Key: {api_key[:10]}...{api_key[-4:]}")
    print(f"CSE ID: {cse_id}")
    print(f"Query: {args.query}")
    print(f"Num Results: {args.num_results}")
    print(f"Domain Filter: {'Disabled' if args.no_filter else 'Enabled'}")
    
    # Perform search
    results = search_google(args.query, api_key, cse_id, args.num_results)
    
    # Filter by domain (unless disabled)
    if not args.no_filter and results:
        results = filter_by_domain(results)
    
    # Display results
    display_results(results)
    
    print("\n" + "=" * 60)
    print("TEST COMPLETE")
    print("=" * 60)


if __name__ == "__main__":
    main()
