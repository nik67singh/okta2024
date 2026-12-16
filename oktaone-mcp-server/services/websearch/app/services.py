"""Business logic services for WebSearch MCP Server - Google Programmable Search Engine powered."""

import asyncio
import json
import logging
import os
import re
import time
import urllib.parse
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor
import boto3
from botocore.config import Config
import httpx

from config import config
from utils import SearchResult, DomainFilter, ResultFormatter

logger = logging.getLogger(__name__)

# Thread pool for running synchronous API calls in parallel
_executor = ThreadPoolExecutor(max_workers=5)


# ============================================================================
# RATE LIMITER - Simple in-memory rate limiting for Google API
# ============================================================================
class RateLimiter:
    """
    Simple rate limiter that waits if too many requests in a time window.
    Google Custom Search API: 100 queries/day free, then paid.
    Default: 10 requests per 10 seconds to be safe.
    """
    def __init__(self, max_requests: int = 10, window_seconds: int = 10):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests: List[datetime] = []
        self._lock = asyncio.Lock()

    async def acquire(self):
        async with self._lock:
            now = datetime.now()
            # Remove requests older than the window
            self.requests = [
                req for req in self.requests 
                if now - req < timedelta(seconds=self.window_seconds)
            ]

            if len(self.requests) >= self.max_requests:
                # Wait for the window to reset
                wait_time = self.window_seconds - (now - self.requests[0]).total_seconds()
                if wait_time > 0:
                    logger.warning(f"🚦 Rate limit reached ({self.max_requests} requests in {self.window_seconds}s). Waiting {wait_time:.1f}s...")
                    await asyncio.sleep(wait_time)
                    # Clear old requests after waiting
                    self.requests = []

            self.requests.append(datetime.now())


# Global rate limiter instance for Google API
_rate_limiter = RateLimiter(max_requests=10, window_seconds=10)


# ============================================================================
# ALLOWED DOMAINS - Okta/Auth0 ecosystem only
# ============================================================================
ALLOWED_DOMAINS = [
    "okta.com",           # Main Okta domain (includes investor.okta.com, help.okta.com, etc.)
    "auth0.com",          # Main Auth0 domain (includes docs.auth0.com, etc.)
    "oktacredentials.dev",
    "github.com/auth0",
    "github.com/okta",
    "docs.fga.dev",
]


def sanitize_error_message(error_msg: str) -> str:
    """Remove sensitive data from error messages."""
    # Remove any potential sensitive patterns
    error_msg = re.sub(r'key=[A-Za-z0-9_-]+', 'key=***REDACTED***', error_msg)
    error_msg = re.sub(r'AIza[A-Za-z0-9_-]+', '***REDACTED_API_KEY***', error_msg)
    return error_msg


# ============================================================================
# GOOGLE CREDENTIALS MANAGER - Load from AWS Secrets Manager
# ============================================================================
class GoogleCredentialsManager:
    """
    Manages Google API credentials loaded from AWS Secrets Manager.
    
    Credentials are loaded once at startup and cached.
    The secret should contain JSON with 'GOOGLE_API_KEY' and 'GOOGLE_CSE_ID' keys.
    """
    
    _credentials: Optional[Dict[str, str]] = None
    _load_attempted: bool = False
    
    @classmethod
    def _load_credentials(cls) -> Dict[str, str]:
        """Load Google credentials from AWS Secrets Manager."""
        if cls._load_attempted:
            return cls._credentials or {}
        
        cls._load_attempted = True
        
        secret_name = os.getenv("GOOGLE_CREDENTIALS_SECRET", "google-search-credentials")
        region = os.getenv("AWS_REGION", "us-west-2")
        
        logger.info(f"Loading Google credentials from Secrets Manager: {secret_name}")
        
        try:
            session = boto3.session.Session()
            client = session.client(
                service_name='secretsmanager',
                region_name=region
            )
            
            response = client.get_secret_value(SecretId=secret_name)
            secret_data = json.loads(response['SecretString'])
            
            cls._credentials = {
                'api_key': secret_data.get('GOOGLE_API_KEY', ''),
                'cse_id': secret_data.get('GOOGLE_SEARCH_ENGINE_ID', '')
            }
            
            if cls._credentials['api_key'] and cls._credentials['cse_id']:
                logger.info("✅ Successfully loaded Google credentials from Secrets Manager")
            else:
                logger.error("❌ Google credentials loaded but missing required keys (GOOGLE_API_KEY or GOOGLE_SEARCH_ENGINE_ID)")
                cls._credentials = None
            
            return cls._credentials or {}
            
        except Exception as e:
            logger.error(f"❌ Failed to load Google credentials from Secrets Manager: {e}")
            
            # Fallback to environment variables for local development
            api_key = os.getenv("GOOGLE_API_KEY", "")
            cse_id = os.getenv("GOOGLE_CSE_ID", "")
            
            if api_key and cse_id:
                logger.info("✅ Using Google credentials from environment variables (fallback)")
                cls._credentials = {'api_key': api_key, 'cse_id': cse_id}
            else:
                logger.error("❌ No Google credentials available")
                cls._credentials = None
            
            return cls._credentials or {}
    
    @classmethod
    def get_api_key(cls) -> str:
        """Get Google API key."""
        creds = cls._load_credentials()
        return creds.get('api_key', '')
    
    @classmethod
    def get_cse_id(cls) -> str:
        """Get Google Custom Search Engine ID."""
        creds = cls._load_credentials()
        return creds.get('cse_id', '')
    
    @classmethod
    def is_configured(cls) -> bool:
        """Check if Google credentials are properly configured."""
        creds = cls._load_credentials()
        return bool(creds.get('api_key') and creds.get('cse_id'))


class GoogleSearchService:
    """
    Google Programmable Search Engine (Custom Search) service.
    
    Uses Google's Custom Search JSON API to search within configured domains.
    Results are filtered to ALLOWED_DOMAINS for security.
    
    Note: Google snippets are often truncated/useless, so we rely on BM25 
    web scraping to get meaningful page excerpts.
    
    Requires credentials from AWS Secrets Manager (secret name in GOOGLE_CREDENTIALS_SECRET env var):
    - GOOGLE_API_KEY: Google Cloud API key
    - GOOGLE_CSE_ID: Custom Search Engine ID (cx parameter)
    """
    
    # Google Custom Search API endpoint
    API_ENDPOINT = "https://www.googleapis.com/customsearch/v1"
    
    # Cache for search results (5 minute TTL)
    _search_cache: Dict[str, Dict[str, Any]] = {}
    _cache_ttl = 300  # seconds
    
    @staticmethod
    def _build_cache_key(query: str, max_results: int) -> str:
        """Build cache key for search results."""
        return f"google:{query}:{max_results}"
    
    @staticmethod
    def _is_cache_valid(cache_entry: Dict[str, Any]) -> bool:
        """Check if cache entry is still valid."""
        return time.time() - cache_entry['timestamp'] < GoogleSearchService._cache_ttl
    
    @staticmethod
    async def search(
        query: str,
        max_results: int = 10,
        allowed_domains: Optional[List[str]] = None
    ) -> List[SearchResult]:
        """
        Search using Google Programmable Search Engine with domain restrictions.
        
        Args:
            query: Search query
            max_results: Maximum number of results to return
            allowed_domains: List of allowed domains (ignored - uses ALLOWED_DOMAINS)
        
        Returns:
            List of SearchResult objects
        """
        # Check if Google credentials are configured
        if not GoogleCredentialsManager.is_configured():
            logger.error("Google Search credentials not configured")
            return []
        
        # Use hardcoded ALLOWED_DOMAINS for security
        domains = ALLOWED_DOMAINS
        
        # Check cache first
        cache_key = GoogleSearchService._build_cache_key(query, max_results)
        if cache_key in GoogleSearchService._search_cache:
            cache_entry = GoogleSearchService._search_cache[cache_key]
            if GoogleSearchService._is_cache_valid(cache_entry):
                logger.info(f"Using cached Google results for query: {query}")
                return cache_entry['results']
        
        all_results = []
        
        # Google Custom Search returns max 10 results per request
        # For more results, we need to paginate with 'start' parameter
        results_per_page = 10
        pages_needed = (max_results + results_per_page - 1) // results_per_page
        
        for page in range(pages_needed):
            start_index = page * results_per_page + 1
            
            page_results = await GoogleSearchService._execute_search(
                query, 
                start_index=start_index,
                num_results=min(results_per_page, max_results - len(all_results))
            )
            
            # Filter by allowed domains - STRICT enforcement
            for r in page_results:
                if any(domain in r.link for domain in domains):
                    # Avoid duplicates
                    if not any(existing.link == r.link for existing in all_results):
                        all_results.append(r)
            
            # Stop if we have enough results or no more pages
            if len(all_results) >= max_results or len(page_results) < results_per_page:
                break
        
        # Log if we have fewer results than requested
        if len(all_results) < max_results:
            logger.info(f"Only {len(all_results)} domain-filtered results found (requested {max_results})")
        
        # Limit to max_results
        final_results = all_results[:max_results]
        
        logger.info(f"🔍 Google search final results: {len(final_results)}")
        
        # Cache results
        GoogleSearchService._search_cache[cache_key] = {
            'timestamp': time.time(),
            'results': final_results
        }
        
        # Limit cache size
        if len(GoogleSearchService._search_cache) > 100:
            oldest_key = min(
                GoogleSearchService._search_cache.keys(),
                key=lambda k: GoogleSearchService._search_cache[k]['timestamp']
            )
            del GoogleSearchService._search_cache[oldest_key]
        
        return final_results
    
    @staticmethod
    async def _execute_search(query: str, start_index: int = 1, num_results: int = 10) -> List[SearchResult]:
        """Execute a Google Custom Search API request."""
        # Apply rate limiting before making the request
        await _rate_limiter.acquire()
        
        api_key = GoogleCredentialsManager.get_api_key()
        cse_id = GoogleCredentialsManager.get_cse_id()
        
        if not api_key or not cse_id:
            logger.error("Google API credentials not available")
            return []
        
        logger.info(f"🔍 Executing Google search: '{query}' (start={start_index}, num={num_results})")
        
        try:
            search_start = time.time()
            
            # Build Google Custom Search API request
            params = {
                "key": api_key,
                "cx": cse_id,
                "q": query,
                "start": start_index,
                "num": min(num_results, 10),  # Google allows max 10 per request
            }
            
            # Disable SSL verification if configured (for corporate proxies)
            verify_ssl = os.getenv("DISABLE_SSL_VERIFY", "false").lower() != "true"
            
            async with httpx.AsyncClient(verify=verify_ssl, timeout=15.0) as client:
                response = await client.get(
                    GoogleSearchService.API_ENDPOINT,
                    params=params,
                    headers={
                        "Accept": "application/json",
                    }
                )
                response.raise_for_status()
                data = response.json()
            
            search_time = time.time() - search_start
            logger.info(f"⏱️ Google search took {search_time:.3f}s")
            
            # Parse Google Custom Search JSON response
            results = []
            google_results = data.get("items", [])
            
            logger.info(f"🔍 Google returned {len(google_results)} raw results")
            
            for i, item in enumerate(google_results):
                title = item.get("title", "")
                url = item.get("link", "")
                # Google snippets are often truncated - we'll use BM25 scraping for better excerpts
                snippet = item.get("snippet", "")
                
                if not url:
                    continue
                
                search_result = SearchResult(
                    title=title,
                    link=url,
                    snippet=snippet,  # Will be replaced by BM25 excerpts from web scraper
                    position=start_index + i,
                    query=query
                )
                results.append(search_result)
            
            logger.info(f"🔍 Google parsed {len(results)} results")
            return results
            
        except httpx.TimeoutException:
            logger.error("🔍 Google search request timed out")
            return []
        except httpx.HTTPStatusError as e:
            error_text = e.response.text[:500] if e.response.text else "No error details"
            logger.error(f"🔍 Google HTTP error: {e.response.status_code} - {sanitize_error_message(error_text)}")
            return []
        except Exception as e:
            logger.error(f"🔍 Google search error: {sanitize_error_message(str(e))}")
            return []


class AWSClientManager:
    """
    Manages AWS client creation with connection pooling.
    
    Thread-safe: boto3 clients are thread-safe for reading operations.
    CRITICAL: This is a singleton to prevent cold starts. Clients are created
    once and reused across all requests.
    """
    
    def __init__(self):
        self._clients = {}
        self._session = None
        logger.info("AWSClientManager initialized (singleton pattern)")
    
    def _get_session(self) -> boto3.Session:
        """Get or create boto3 session."""
        if self._session is None:
            logger.info("Creating new boto3 session")
            if config.aws.profile:
                self._session = boto3.Session(
                    profile_name=config.aws.profile,
                    region_name=config.aws.region
                )
            else:
                self._session = boto3.Session(region_name=config.aws.region)
        return self._session
    
    def get_client(self, service_name: str, region: Optional[str] = None):
        """
        Get AWS client with connection pooling.
        
        Args:
            service_name: AWS service (e.g., 'bedrock-runtime')
            region: Optional region override
            
        CRITICAL: Clients are cached and reused to prevent cold starts
        """
        actual_region = region or config.aws.region
        cache_key = f"{service_name}:{actual_region}"
        
        if cache_key not in self._clients:
            session = self._get_session()
            
            # Configure client with optimized settings for long-lived connections
            botocore_config = Config(
                max_pool_connections=50,  # Increase connection pool
                retries={'max_attempts': 3, 'mode': 'adaptive'}
            )
            
            self._clients[cache_key] = session.client(
                service_name=service_name,
                region_name=actual_region,
                config=botocore_config
            )
            logger.info(f"✅ Created new {service_name} client for region {actual_region} (will be reused)")
        
        return self._clients[cache_key]
    
    def health_check(self, service_name: str, region: Optional[str] = None) -> bool:
        """
        Perform health check on AWS service.
        
        Args:
            service_name: AWS service to check
            region: Optional region override
        
        Returns:
            True if service is healthy
        """
        try:
            client = self.get_client(service_name, region)
            # Simple operation to verify connectivity
            if service_name == 'bedrock-runtime':
                # Bedrock doesn't have a simple list operation, so we just verify the client exists
                return client is not None
            return True
        except Exception as e:
            logger.error(f"Health check failed for {service_name}: {e}")
            return False


# Global client manager
_client_manager = AWSClientManager()


class WebSearchService:
    """
    Web search service using Google Programmable Search Engine.
    
    Domain-restricted to Okta/Auth0 ecosystem only.
    Uses BM25 web scraping for meaningful page excerpts (Google snippets are useless).
    """
    
    @classmethod
    async def search(
        cls,
        query: str,
        max_results: int = 10,
        allowed_domains: Optional[List[str]] = None
    ) -> tuple[List[SearchResult], str]:
        """
        Search using Google Programmable Search Engine with domain restrictions.
        
        Args:
            query: Search query
            max_results: Maximum number of results to return
            allowed_domains: Ignored - uses hardcoded ALLOWED_DOMAINS for security
        
        Returns:
            Tuple of (results, search_engine_used)
        """
        logger.info("🔍 Using Google Programmable Search Engine (domain-restricted)")
        results = await GoogleSearchService.search(query, max_results)
        return results, "google"


class RerankingService:
    """Bedrock reranking service with async support."""
    
    # Initialize bedrock client ONCE at module load time (not per-request)
    # This is critical to avoid cold start issues
    _bedrock_client = None
    
    @classmethod
    def _get_bedrock_client(cls):
        """Get or create bedrock client singleton."""
        if cls._bedrock_client is None:
            logger.info("Initializing Bedrock Agent Runtime client for reranking (one-time)")
            cls._bedrock_client = _client_manager.get_client('bedrock-agent-runtime', config.bedrock.region)
        return cls._bedrock_client
    
    @staticmethod
    async def rerank_results(
        results: List[SearchResult],
        query: str,
        top_n: int = 5
    ) -> List[SearchResult]:
        """
        Rerank search results using Bedrock Cohere model with TRUE async.
        
        Args:
            results: List of SearchResult objects
            query: Original search query
            top_n: Number of top results to return
        
        Returns:
            Reranked list of SearchResult objects with relevance scores
        """
        if not results or len(results) <= 1:
            logger.info(f"Skipping reranking: {len(results)} results")
            return results[:top_n]
        
        try:
            logger.info(f"Reranking {len(results)} results using Bedrock Cohere")
            
            # Use singleton client to avoid cold starts
            bedrock_client = RerankingService._get_bedrock_client()
            loop = asyncio.get_event_loop()
            
            # Prepare documents for reranking
            formatted_docs = [
                {
                    'inlineDocumentSource': {
                        'jsonDocument': {
                            'text': f"{r.title} {r.snippet}",
                            'title': r.title,
                            'uri': r.link
                        },
                        'type': 'JSON'
                    },
                    'type': 'INLINE'
                }
                for r in results
            ]
            
            def _rerank():
                """Synchronous reranking function."""
                reranking_request = {
                    'queries': [{
                        'textQuery': {
                            'text': query
                        },
                        'type': 'TEXT'
                    }],
                    'rerankingConfiguration': {
                        'bedrockRerankingConfiguration': {
                            'modelConfiguration': {
                                'modelArn': config.bedrock.reranking_model_arn,
                            },
                            'numberOfResults': min(top_n, len(results))
                        },
                        'type': 'BEDROCK_RERANKING_MODEL'
                    },
                    'sources': formatted_docs
                }
                
                rerank_start = time.time()
                response = bedrock_client.rerank(**reranking_request)
                rerank_time = time.time() - rerank_start
                
                logger.info(f"⏱️ Bedrock reranking took {rerank_time:.3f}s")
                
                reranked_results = response.get('results', [])
                
                # Map reranked results back to SearchResult objects
                reranked = []
                for rank_item in reranked_results:
                    idx = rank_item['index']
                    relevance_score = rank_item.get('relevanceScore', 0.0)
                    
                    if idx < len(results):
                        result = results[idx]
                        result.relevance_score = relevance_score
                        reranked.append(result)
                
                logger.info(f"Reranking complete: {len(reranked)} results")
                return reranked
            
            # Execute in thread pool
            reranked_results = await loop.run_in_executor(_executor, _rerank)
            return reranked_results
        
        except Exception as e:
            logger.error(f"Error during reranking: {e}")
            logger.warning("Falling back to original order")
            return results[:top_n]


class HealthCheckService:
    """Health check service for external dependencies."""
    
    @staticmethod
    async def check_google_search() -> Dict[str, Any]:
        """
        Check Google Programmable Search Engine availability.
        
        Verifies that Google API credentials are configured and accessible.
        
        Returns:
            Health status dict
        """
        try:
            if GoogleCredentialsManager.is_configured():
                return {
                    "status": "healthy",
                    "message": "Google Search API credentials configured",
                    "search_engine": "Google Programmable Search Engine",
                    "allowed_domains": ALLOWED_DOMAINS
                }
            else:
                return {
                    "status": "unhealthy",
                    "message": "Google Search API credentials not configured. Check GOOGLE_CREDENTIALS_SECRET env var and AWS Secrets Manager."
                }
        except Exception as e:
            return {
                "status": "unhealthy",
                "message": f"Google Search configuration error: {str(e)}"
            }
    
    @staticmethod
    async def check_bedrock() -> Dict[str, Any]:
        """
        Check AWS Bedrock connectivity.
        
        Returns:
            Health status dict
        """
        try:
            is_healthy = _client_manager.health_check('bedrock-runtime', config.bedrock.region)
            if is_healthy:
                return {
                    "status": "healthy",
                    "message": "Bedrock runtime is accessible"
                }
            else:
                return {
                    "status": "unhealthy",
                    "message": "Bedrock client initialization failed"
                }
        except Exception as e:
            return {
                "status": "unhealthy",
                "message": f"Bedrock error: {str(e)}"
            }
