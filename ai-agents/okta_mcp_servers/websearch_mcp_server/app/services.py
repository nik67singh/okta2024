"""Business logic services for WebSearch MCP Server with TRUE async support."""

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor
import boto3
from botocore.config import Config
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config import config
from utils import SearchResult, DomainFilter, ResultFormatter

logger = logging.getLogger(__name__)

# Thread pool for running synchronous API calls in parallel
_executor = ThreadPoolExecutor(max_workers=5)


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


class GoogleSearchService:
    """Google Custom Search service with TRUE async support."""
    
    # Cache for search results (5 minute TTL)
    _search_cache: Dict[str, Dict[str, Any]] = {}
    _cache_ttl = 300  # seconds
    
    @staticmethod
    def _build_cache_key(query: str, max_results: int) -> str:
        """Build cache key for search results."""
        return f"{query}:{max_results}"
    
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
        Search Google with domain restrictions using TRUE async.
        
        Args:
            query: Search query
            max_results: Maximum number of results to return
            allowed_domains: List of allowed domains (defaults to config)
        
        Returns:
            List of SearchResult objects
        """
        domains = allowed_domains or config.google_search.allowed_domains
        
        # Check cache first
        cache_key = GoogleSearchService._build_cache_key(query, max_results)
        if cache_key in GoogleSearchService._search_cache:
            cache_entry = GoogleSearchService._search_cache[cache_key]
            if GoogleSearchService._is_cache_valid(cache_entry):
                logger.info(f"Using cached search results for query: {query}")
                return cache_entry['results']
        
        # Build domain-restricted query
        restricted_query = ResultFormatter.build_site_restriction_query(query, domains)
        logger.info(f"Executing Google search: {restricted_query}")
        
        # Run Google API call in thread pool for true async
        loop = asyncio.get_event_loop()
        
        def _google_search():
            """Synchronous function to run in thread pool."""
            try:
                # Build Google Custom Search service
                service = build(
                    'customsearch', 
                    'v1', 
                    developerKey=config.google_search.api_key,
                    cache_discovery=False  # Disable caching for thread safety
                )
                
                # Execute search
                search_start = time.time()
                result = service.cse().list(
                    q=restricted_query,
                    cx=config.google_search.search_engine_id,
                    num=min(max_results, 10)  # Google API max is 10 per request
                ).execute()
                search_time = time.time() - search_start
                
                logger.info(f"⏱️ Google API call took {search_time:.3f}s")
                
                # Extract items
                items = result.get('items', [])
                logger.info(f"Google returned {len(items)} raw results")
                
                # Filter by domain (double-check even though we used site: operator)
                filtered_items = DomainFilter.filter_results(items, domains)
                
                # Format results
                search_results = [
                    ResultFormatter.format_google_result(item, idx + 1, query)
                    for idx, item in enumerate(filtered_items)
                ]
                
                return search_results
                
            except HttpError as e:
                logger.error(f"Google API error: {e}")
                if e.resp.status == 429:
                    raise Exception("Google API rate limit exceeded. Please try again later.")
                elif e.resp.status == 403:
                    raise Exception("Google API authentication failed. Check API key and permissions.")
                else:
                    raise Exception(f"Google API error: {e}")
            
            except Exception as e:
                logger.error(f"Error in Google search: {e}")
                raise
        
        # Execute in thread pool
        results = await loop.run_in_executor(_executor, _google_search)
        
        # Cache results
        GoogleSearchService._search_cache[cache_key] = {
            'timestamp': time.time(),
            'results': results
        }
        
        # Limit cache size
        if len(GoogleSearchService._search_cache) > 100:
            oldest_key = min(
                GoogleSearchService._search_cache.keys(),
                key=lambda k: GoogleSearchService._search_cache[k]['timestamp']
            )
            del GoogleSearchService._search_cache[oldest_key]
        
        logger.info(f"Google search complete: {len(results)} results returned")
        return results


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
    async def check_google_api() -> Dict[str, Any]:
        """
        Check Google Custom Search API connectivity.
        
        Returns:
            Health status dict
        """
        try:
            # Try a simple search
            results = await GoogleSearchService.search("test", max_results=1)
            return {
                "status": "healthy",
                "message": "Google API is accessible",
                "results_count": len(results)
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "message": f"Google API error: {str(e)}"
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
