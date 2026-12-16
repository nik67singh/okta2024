"""MCP tool definitions for WebSearch server - Google Programmable Search Engine powered."""

import logging
import time
from typing import Any, Dict, List, Optional

from services import WebSearchService, RerankingService, ALLOWED_DOMAINS
from utils import ResultFormatter, SearchResult
from config import config
from web_scraper import WebScraperService

logger = logging.getLogger(__name__)


async def domain_restricted_web_search(
    queries: List[str],
    original_query: Optional[str] = None,
    max_results: int = 10,
    enable_reranking: bool = True,
    enable_web_scraping: bool = True,
    num_pages_to_scrape: int = 5
) -> Dict[str, Any]:
    """
    Perform web search restricted to Okta/Auth0 domains using Google Programmable Search Engine.
    
    This tool searches using Google Custom Search API with domain restrictions to Okta/Auth0 
    ecosystem, optionally reranks results using AWS Bedrock Cohere model, and scrapes
    full webpage content from top results using BM25 ranking for relevant excerpts.
    
    NOTE: Google snippets are often truncated/useless, so we use BM25-based web scraping
    to extract meaningful page excerpts that are actually useful for the LLM.
    
    Allowed domains:
    - oktacredentials.dev
    - github.com/auth0/*
    - *.auth0.com
    - *.okta.com
    - github.com/okta/*
    - docs.fga.dev
    
    Args:
        queries: List of search queries to execute
        original_query: Original user query (will be added to queries if provided)
        max_results: Maximum number of results to return (default: 10)
        enable_reranking: Enable Bedrock Cohere reranking (default: True)
        enable_web_scraping: Enable BM25 webpage scraping for relevant excerpts (default: True)
        num_pages_to_scrape: Number of top results to scrape (default: 5, max: 10)
    
    Returns:
        Dict containing search results with BM25-ranked excerpts, performance metrics, and features used
    """
    # Append original_query to queries if provided and not already in the list
    all_queries = queries.copy() if queries else []
    if original_query and original_query.strip() and original_query not in all_queries:
        all_queries.append(original_query)
        logger.info(f"� Appended original_query to search queries: '{original_query}'")
    
    if not all_queries:
        return {
            'error': 'At least one query is required',
            'queries': [],
            'total_results': 0,
            'returned_results': 0,
            'results': []
        }
    
    logger.info(f"�🚀 Starting domain-restricted web search with {len(all_queries)} queries, max_results={max_results}, reranking={enable_reranking}")
    
    total_start = time.time()
    timings = {}
    
    try:
        # Step 1: Execute all queries in parallel
        search_start = time.time()
        all_search_results: List[SearchResult] = []
        seen_urls = set()
        search_engine_used = "unknown"
        
        # Execute searches for all queries using DuckDuckGo (FREE)
        for query in all_queries:
            query_results, engine = await WebSearchService.search(
                query=query,
                max_results=max_results * 2 if enable_reranking else max_results,  # Fetch more for reranking
                allowed_domains=ALLOWED_DOMAINS  # Uses hardcoded Okta/Auth0 domains
            )
            search_engine_used = engine  # Track which engine was used
            
            # Deduplicate by URL
            for result in query_results:
                if result.link not in seen_urls:
                    seen_urls.add(result.link)
                    all_search_results.append(result)
        
        timings['web_search'] = round(time.time() - search_start, 3)
        logger.info(f"⏱️  Step 1 - {search_engine_used.title()} search for {len(all_queries)} queries: {timings['web_search']}s ({len(all_search_results)} unique results)")
        
        if not all_search_results:
            logger.warning(f"No results found from {search_engine_used} search")
            return {
                'original_query': original_query,
                'queries': all_queries,
                'total_results': 0,
                'returned_results': 0,
                'results': [],
                'search_engine': search_engine_used,
                'features_used': {
                    'reranking': False,
                    'domain_filtering': True
                },
                'performance': {
                    'total_time_seconds': round(time.time() - total_start, 3),
                    'timings': timings
                },
                'message': 'No results found from allowed domains (okta.com, auth0.com)'
            }
        
        total_raw_results = len(all_search_results)
        final_results = all_search_results
        
        # Step 2: Reranking (if enabled)
        if enable_reranking and len(all_search_results) > 1:
            rerank_start = time.time()
            # Use original_query for reranking if available, otherwise use first query
            rerank_query = original_query if original_query else all_queries[0]
            final_results = await RerankingService.rerank_results(
                results=all_search_results,
                query=rerank_query,
                top_n=max_results
            )
            timings['bedrock_reranking'] = round(time.time() - rerank_start, 3)
            logger.info(f"⏱️  Step 2 - Bedrock reranking: {timings['bedrock_reranking']}s ({len(final_results)} results)")
        else:
            # No reranking, just limit results
            final_results = all_search_results[:max_results]
            timings['bedrock_reranking'] = 0.0
            logger.info(f"⏱️  Step 2 - Reranking skipped")
        
        # Step 3: Web Scraping with BM25 ranking (if enabled)
        scraped_content = {}
        if enable_web_scraping and final_results:
            scrape_start = time.time()
            # Limit number of pages to scrape (max 10)
            num_to_scrape = min(num_pages_to_scrape, len(final_results), 10)
            urls_to_scrape = [result.link for result in final_results[:num_to_scrape]]
            
            # Pass query for BM25 ranking of scraped content
            scrape_query = original_query if original_query else all_queries[0]
            logger.info(f"🌐 Scraping {num_to_scrape} webpages with BM25 ranking (query: '{scrape_query[:50]}...')")
            scraped_content = await WebScraperService.scrape_multiple_webpages(urls_to_scrape, query=scrape_query)
            
            timings['web_scraping'] = round(time.time() - scrape_start, 3)
            logger.info(f"⏱️  Step 3 - Web scraping: {timings['web_scraping']}s ({len(scraped_content)} pages)")
        else:
            timings['web_scraping'] = 0.0
            logger.info(f"⏱️  Step 3 - Web scraping skipped")
        
        # Calculate total time
        total_time = round(time.time() - total_start, 3)
        timings['total'] = total_time
        
        logger.info(f"✅ Web search completed in {total_time}s. Final results: {len(final_results)} (via {search_engine_used})")
        logger.info(f"📊 Performance breakdown: {timings}")
        
        # Format response with scraped content
        response = ResultFormatter.format_results_for_response(
            results=final_results,
            query=original_query if original_query else all_queries[0],
            total_raw_results=total_raw_results,
            scraped_content=scraped_content,
            features_used={
                'reranking': enable_reranking and len(all_search_results) > 1,
                'domain_filtering': True,
                'allowed_domains': ALLOWED_DOMAINS,
                'multi_query': len(all_queries) > 1,
                'web_scraping': enable_web_scraping and bool(scraped_content),
                'bm25_content_ranking': enable_web_scraping and bool(scraped_content),
                'pages_scraped': len(scraped_content),
                'search_engine': search_engine_used
            },
            performance={
                'total_time_seconds': total_time,
                'timings': timings
            }
        )
        
        # Add queries info to response
        response['original_query'] = original_query
        response['queries'] = all_queries
        response['search_engine'] = search_engine_used
        
        return response
    
    except Exception as e:
        logger.error(f"Error in domain_restricted_web_search: {e}", exc_info=True)
        return {
            'original_query': original_query,
            'queries': all_queries if 'all_queries' in locals() else queries,
            'error': str(e),
            'total_results': 0,
            'returned_results': 0,
            'results': [],
            'search_engine': 'none',
            'features_used': {
                'reranking': False,
                'domain_filtering': True
            }
        }
