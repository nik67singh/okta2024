"""Business logic services for Kendra MCP Server with TRUE async support."""

import asyncio
import hashlib
import logging
import time
from typing import Any, Dict, List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from collections import OrderedDict
import boto3
from botocore.config import Config

from config import config
from utils import DocumentUtils, ExcelProcessor, QueryFilterBuilder, ExcelSearchService

logger = logging.getLogger(__name__)

# Thread pool for running synchronous boto3 calls in parallel
# This is the key to TRUE async behavior with boto3
# Increased to 20 workers to handle more concurrent Kendra queries
_executor = ThreadPoolExecutor(max_workers=20)

# Dedicated small executor for Bedrock reranking — isolates rerank thread stalls
# from Kendra query threads. max_workers=2 matches MAX_CONCURRENT_RAG_REQUESTS=3
# (one active rerank + one queued; third request falls through to fallback).
_rerank_executor = ThreadPoolExecutor(max_workers=2)


class QueryCache:
    """
    Simple TTL-based cache for Kendra query results.
    
    Caches recent queries to avoid redundant Kendra API calls.
    Thread-safe via asyncio lock.
    """
    
    def __init__(self, max_size: int = 100, ttl_seconds: int = 300):
        """
        Initialize cache.
        
        Args:
            max_size: Maximum number of cached queries
            ttl_seconds: Time-to-live for cache entries (default 5 minutes)
        """
        self._cache: OrderedDict[str, Tuple[float, List[Dict]]] = OrderedDict()
        self._max_size = max_size
        self._ttl = ttl_seconds
        self._lock = asyncio.Lock()
        self._hits = 0
        self._misses = 0
    
    def _make_key(self, query: str, index_id: str, datasource_ids: Optional[List[str]]) -> str:
        """Create cache key from query parameters."""
        ds_str = ",".join(sorted(datasource_ids)) if datasource_ids else ""
        key_string = f"{query}|{index_id}|{ds_str}"
        return hashlib.md5(key_string.encode()).hexdigest()
    
    async def get(self, query: str, index_id: str, datasource_ids: Optional[List[str]]) -> Optional[List[Dict]]:
        """Get cached result if valid."""
        key = self._make_key(query, index_id, datasource_ids)
        async with self._lock:
            if key in self._cache:
                timestamp, result = self._cache[key]
                if time.time() - timestamp < self._ttl:
                    self._hits += 1
                    # Move to end (LRU)
                    self._cache.move_to_end(key)
                    logger.debug(f"🎯 Cache HIT for query: '{query[:50]}...' (hits={self._hits})")
                    return result
                else:
                    # Expired
                    del self._cache[key]
            self._misses += 1
            return None
    
    async def set(self, query: str, index_id: str, datasource_ids: Optional[List[str]], result: List[Dict]):
        """Store result in cache."""
        key = self._make_key(query, index_id, datasource_ids)
        async with self._lock:
            # Remove oldest if at capacity
            while len(self._cache) >= self._max_size:
                self._cache.popitem(last=False)
            self._cache[key] = (time.time(), result)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        total = self._hits + self._misses
        hit_rate = (self._hits / total * 100) if total > 0 else 0
        return {
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": f"{hit_rate:.1f}%",
            "size": len(self._cache),
            "max_size": self._max_size,
            "enabled": True
        }


# Global query cache - initialized after config is loaded
_query_cache = None


def _get_query_cache() -> QueryCache:
    """Get or create query cache with config settings."""
    global _query_cache
    if _query_cache is None:
        _query_cache = QueryCache(
            max_size=config.cache.max_size,
            ttl_seconds=config.cache.ttl_seconds
        )
        logger.info(f"🔧 Query cache initialized: max_size={config.cache.max_size}, ttl={config.cache.ttl_seconds}s, enabled={config.cache.enabled}")
    return _query_cache


class AWSClientManager:
    """
    Manages AWS client creation with connection pooling.
    
    Performance optimization: Reuses clients instead of creating new ones.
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
            service_name: AWS service (e.g., 'kendra', 's3', 'bedrock-agent-runtime')
            region: Optional region override
            
        CRITICAL: Clients are cached and reused to prevent cold starts
        """
        actual_region = region or config.aws.region
        key = f"{service_name}:{actual_region}"
        
        if key not in self._clients:
            session = self._get_session()
            # Configure client with optimized settings for long-lived connections
            client_config = {
                'region_name': actual_region,
            }
            
            # Add connection pooling config for better performance
            botocore_config = Config(
                max_pool_connections=50,  # Increase connection pool
                retries={'max_attempts': 3, 'mode': 'adaptive'},
                connect_timeout=5,  # Faster connection timeout
                read_timeout=30  # Read timeout for Kendra queries
            )
            client_config['config'] = botocore_config
            
            self._clients[key] = session.client(service_name, **client_config)
            logger.info(f"✅ Created new {service_name} client for region {actual_region} (will be reused)")
        
        return self._clients[key]
    
    def prewarm_clients(self):
        """Pre-warm commonly used clients to avoid cold start latency."""
        logger.info("🔥 Pre-warming AWS clients...")
        # Pre-create Kendra and S3 clients
        self.get_client('kendra')
        self.get_client('s3')
        self.get_client('bedrock-agent-runtime')
        logger.info("✅ AWS clients pre-warmed")


# Global client manager instance
_client_manager = AWSClientManager()

# Pre-warm clients at module load time to reduce first query latency
_client_manager.prewarm_clients()


class KendraService:
    """
    Kendra query service with TRUE async support.
    
    Performance improvements:
    - Uses ThreadPoolExecutor to run boto3 calls in parallel threads
    - Connection pooling via AWSClientManager
    - Proper async/await with asyncio.gather()
    """
    
    @staticmethod
    async def list_indexes(region: Optional[str] = None) -> Dict[str, Any]:
        """
        List all Kendra indexes in the specified region.
        
        Args:
            region: AWS region (uses default if not provided)
        
        Returns:
            Dict with list of indexes and metadata
        """
        try:
            actual_region = region or config.aws.region
            logger.info(f"Listing Kendra indexes for region: {actual_region}")
            
            # Run boto3 call in thread pool for true async
            loop = asyncio.get_event_loop()
            kendra_client = _client_manager.get_client('kendra', actual_region)
            
            def _list_indices():
                """Synchronous function to run in thread pool."""
                indexes = []
                response = kendra_client.list_indices()
                
                # Process first page
                for index in response.get('IndexConfigurationSummaryItems', []):
                    indexes.append({
                        'id': index.get('Id'),
                        'name': index.get('Name'),
                        'status': index.get('Status'),
                        'created_at': index.get('CreatedAt').isoformat() if index.get('CreatedAt') else None,
                        'updated_at': index.get('UpdatedAt').isoformat() if index.get('UpdatedAt') else None,
                        'edition': index.get('Edition'),
                    })
                
                # Handle pagination
                next_token = response.get('NextToken')
                while next_token:
                    response = kendra_client.list_indices(NextToken=next_token)
                    for index in response.get('IndexConfigurationSummaryItems', []):
                        indexes.append({
                            'id': index.get('Id'),
                            'name': index.get('Name'),
                            'status': index.get('Status'),
                            'created_at': index.get('CreatedAt').isoformat() if index.get('CreatedAt') else None,
                            'updated_at': index.get('UpdatedAt').isoformat() if index.get('UpdatedAt') else None,
                            'edition': index.get('Edition'),
                        })
                    next_token = response.get('NextToken')
                
                return indexes
            
            # Run in thread pool
            indexes = await loop.run_in_executor(_executor, _list_indices)
            
            result = {
                'region': actual_region,
                'count': len(indexes),
                'indexes': indexes,
            }
            
            logger.info(f"Successfully listed {len(indexes)} Kendra indexes")
            return result

        except Exception as e:
            logger.error(f"Error listing Kendra indexes: {e}")
            return {'error': str(e), 'region': region or config.aws.region}
    
    @staticmethod
    async def query(
        query: str,
        index_id: str,
        region: Optional[str] = None,
        datasource_ids: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Query Kendra index with TRUE async support.
        
        Args:
            query: Search query
            index_id: Kendra index ID
            region: AWS region override
            datasource_ids: Optional datasource filter
        
        Returns:
            Dict with query results
        """
        try:
            actual_region = region or config.aws.region
            logger.info(f"Querying Kendra: '{query}' on index: {index_id}")
            
            # Run boto3 call in thread pool for true async
            loop = asyncio.get_event_loop()
            kendra_client = _client_manager.get_client('kendra', actual_region)
            
            def _query_kendra():
                """Synchronous function to run in thread pool."""
                query_params = {
                    'IndexId': index_id,
                    'QueryText': query.strip()[0:999],  # Truncate to 999 chars
                    'PageSize': 10  # Explicit page size
                }
                
                # Add datasource filter if provided
                attribute_filter = QueryFilterBuilder.build_datasource_filter(datasource_ids)
                if attribute_filter:
                    query_params['AttributeFilter'] = attribute_filter
                
                # Use retrieve() method instead of query()
                response = kendra_client.retrieve(**query_params)
                
                # Process results
                results = {
                    'query': query,
                    'total_results_count': response.get('TotalNumberOfResults', 0),
                    'results': [],
                }
                
                for item in response.get('ResultItems', []):
                    result_item = {
                        'id': item.get('Id'),
                        'type': item.get('Type'),
                        'document_title': item.get('DocumentTitle', {}).get('Text', ''),
                        'document_uri': item.get('DocumentURI', ''),
                        'score': item.get('ScoreAttributes', {}).get('ScoreConfidence', ''),
                    }
                    
                    if 'DocumentExcerpt' in item and 'Text' in item['DocumentExcerpt']:
                        result_item['excerpt'] = item['DocumentExcerpt']['Text']
                    
                    if 'AdditionalAttributes' in item:
                        result_item['additional_attributes'] = item['AdditionalAttributes']
                    
                    results['results'].append(result_item)
                
                return results
            
            # Run in thread pool
            results = await loop.run_in_executor(_executor, _query_kendra)
            
            logger.info(f"Kendra query returned {len(results['results'])} results")
            return results

        except Exception as e:
            logger.error(f"Error querying Kendra: {e}")
            return {'error': str(e), 'query': query, 'index_id': index_id}
    
    @staticmethod
    async def query_multiple_parallel(
        queries: List[str],
        index_id: str,
        region: Optional[str] = None,
        datasource_ids: Optional[List[str]] = None,
        user_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Execute multiple Kendra queries in TRUE parallel.

        Args:
            queries: List of search queries
            index_id: Kendra index ID
            region: AWS region override
            datasource_ids: Optional datasource filter
            user_id: Optional user email for Kendra UserContext (ACL filtering)

        Returns:
            List of all result items from all queries (flattened)
        """
        logger.info(f"Executing {len(queries)} Kendra queries in parallel")

        actual_region = region or config.aws.region
        kendra_client = _client_manager.get_client('kendra', actual_region)
        loop = asyncio.get_event_loop()

        def _query_single_sync(q: str) -> List[Dict[str, Any]]:
            """Execute single query synchronously (runs in thread pool)."""
            import time
            query_start = time.time()
            try:
                query_params = {
                    'IndexId': index_id,
                    'QueryText': q.strip()[0:999],
                    'PageSize': 10,
                }

                attribute_filter = QueryFilterBuilder.build_datasource_filter(datasource_ids)
                if attribute_filter:
                    query_params['AttributeFilter'] = attribute_filter

                if user_id:
                    query_params['UserContext'] = {'UserId': user_id}

                response = kendra_client.retrieve(**query_params)
                result_items = response.get('ResultItems', [])
                query_time = time.time() - query_start
                logger.info(f"⏱️ Individual query '{q[:50]}...' took {query_time:.3f}s ({len(result_items)} results)")
                return result_items

            except Exception as e:
                logger.error(f"Error in query '{q}': {e}")
                return []
        
        # Check if caching is enabled
        cache_enabled = config.cache.enabled
        query_cache = _get_query_cache() if cache_enabled else None
        
        async def _query_with_cache(q: str) -> List[Dict[str, Any]]:
            """Query with caching - check cache first, then query Kendra."""
            if cache_enabled and query_cache:
                # Check cache first
                cached = await query_cache.get(q, index_id, datasource_ids)
                if cached is not None:
                    return cached
                
                # Cache miss - query Kendra
                result = await loop.run_in_executor(_executor, _query_single_sync, q)
                
                # Cache the result
                await query_cache.set(q, index_id, datasource_ids, result)
                return result
            else:
                # Caching disabled - query directly
                return await loop.run_in_executor(_executor, _query_single_sync, q)
        
        # Create async tasks with caching
        tasks = [_query_with_cache(query) for query in queries]
        
        # Execute all queries in TRUE parallel
        query_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Flatten results
        all_results = []
        for i, result in enumerate(query_results):
            if isinstance(result, Exception):
                logger.error(f"Exception in query '{queries[i]}': {result}")
            elif isinstance(result, list):
                all_results.extend(result)
        
        # Log cache stats periodically
        if cache_enabled and query_cache:
            cache_stats = query_cache.get_stats()
            logger.info(f"Parallel execution complete: {len(all_results)} total results (Cache: {cache_stats['hit_rate']} hit rate)")
        else:
            logger.info(f"Parallel execution complete: {len(all_results)} total results (Cache: disabled)")
        return all_results
    
    @staticmethod
    def get_cache_stats() -> Dict[str, Any]:
        """Get query cache statistics."""
        if config.cache.enabled:
            return _get_query_cache().get_stats()
        return {"enabled": False, "message": "Caching is disabled"}


class RerankingService:
    """Bedrock reranking service with async support."""
    
    # Initialize bedrock client ONCE at module load time (not per-request)
    # This is critical to avoid cold start issues
    _bedrock_client = None
    
    @classmethod
    def _get_bedrock_client(cls):
        """Get or create bedrock client singleton."""
        if cls._bedrock_client is None:
            logger.info("Initializing Bedrock client for reranking (one-time)")
            cls._bedrock_client = boto3.client(
                'bedrock-agent-runtime',
                region_name=config.aws.region,
                config=Config(
                    max_pool_connections=10,
                    retries={'max_attempts': 1, 'mode': 'standard'},
                    connect_timeout=5,
                    read_timeout=4,  # matches asyncio.wait_for timeout in tools.py so the thread exits promptly on timeout
                )
            )
        return cls._bedrock_client
    
    @staticmethod
    async def rerank_documents(
        documents: List[Dict[str, Any]],
        query: str,
        max_results: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Rerank documents using Bedrock with TRUE async support.
        
        Args:
            documents: Documents to rerank (from Kendra)
            query: Original query for reranking
            max_results: Number of top results to return
        
        Returns:
            Reranked and formatted documents
        """
        if not documents or len(documents) <= 1:
            # No need to rerank
            return RerankingService._format_documents_without_reranking(documents, max_results)
        
        try:
            logger.info(f"Reranking {len(documents)} documents")
            
            # Use singleton client to avoid cold starts
            bedrock_client = RerankingService._get_bedrock_client()
            loop = asyncio.get_event_loop()
            
            # Prepare documents for reranking
            formatted_docs = DocumentUtils.prepare_documents_for_reranking(documents)
            reranking_request = DocumentUtils.create_reranking_request(
                formatted_docs,
                query,
                config.bedrock.reranking_model_arn,
                max_results
            )
            
            def _rerank():
                """Synchronous reranking call."""
                return bedrock_client.rerank(**reranking_request)
            
            # Run reranking in dedicated executor — isolates from Kendra query threads
            rerank_response = await loop.run_in_executor(_rerank_executor, _rerank)
            reranked_results = rerank_response.get('results', [])
            
            if reranked_results:
                # Optimization: Use heapq.nlargest for top-k selection (faster than full sort)
                # But since results are usually small (<100), simple sort is fine and more readable
                sorted_results = sorted(
                    reranked_results,
                    key=lambda x: x['relevanceScore'],
                    reverse=True
                )[:max_results]  # Slice during sort for efficiency
                
                # Extract documents by index
                final_documents = [
                    formatted_docs[r['index']]['inlineDocumentSource']['jsonDocument']
                    for r in sorted_results
                ]
                
                # Add relevance scores in single pass
                for i, (doc, result) in enumerate(zip(final_documents, sorted_results)):
                    doc['relevance_score'] = result['relevanceScore']
                
                logger.info(f"Reranking successful: {len(final_documents)} documents")
                return final_documents
            else:
                logger.warning("Reranking returned no results, using original order")
                return RerankingService._format_documents_without_reranking(documents, max_results)
                
        except Exception as e:
            logger.error(f"Reranking failed: {e}, using original order")
            return RerankingService._format_documents_without_reranking(documents, max_results)
    
    @staticmethod
    def _format_documents_without_reranking(
        documents: List[Dict[str, Any]],
        max_results: int
    ) -> List[Dict[str, Any]]:
        """
        Format documents without reranking.
        Matches AI-DOC-CHAT fallback behavior.
        """
        formatted = []
        for doc in documents[:max_results]:
            # Get title - handle both dict and string formats
            title = doc.get('DocumentTitle', '')
            if isinstance(title, dict):
                title = title.get('Text', '')
            
            # Get text content - prioritize Content field from combination
            text_content = doc.get('Content', '')
            if not text_content:
                text_content = doc.get('CombinedContent', '')
            if not text_content:
                text_content = doc.get('DocumentExcerpt', {}).get('Text', '')
            
            formatted.append({
                'id': doc.get('Id', ''),
                'title': title,
                'uri': doc.get('DocumentURI', ''),
                'text': text_content,
                'confidence': doc.get('ScoreAttributes', {}).get('ScoreConfidence', 'LOW'),
                'relevance_score': None
            })
        
        logger.info(f"Formatted {len(formatted)} documents without reranking")
        return formatted


class StorageService:
    """S3 storage service for Excel/CSV retrieval with async support."""
    
    @staticmethod
    async def search_excel_files(
        document_uris: List[str],
        query: str,
        max_rows_per_file: int = 20,
        compact_format: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Intelligently search Excel/CSV files from S3 and return only relevant rows.
        
        This is the PREFERRED method - it returns compact, relevant data instead of
        entire Excel files, significantly reducing LLM token usage.
        
        Args:
            document_uris: List of document URIs to check and retrieve
            query: Original user query for intelligent search
            max_rows_per_file: Maximum rows to return per file
            compact_format: Use compact formatting to save tokens
        
        Returns:
            List of Excel search results with relevant rows and headers
        """
        excel_results = []
        processed_uris = set()
        
        # Find Excel files
        excel_tasks = []
        for uri in document_uris:
            if uri in processed_uris:
                continue
            
            if ExcelProcessor.is_excel_file(uri):
                s3_info = ExcelProcessor.extract_s3_info(uri)
                if s3_info:
                    excel_tasks.append((uri, s3_info))
                    processed_uris.add(uri)
        
        if not excel_tasks:
            return []
        
        logger.info(f"🔍 Searching {len(excel_tasks)} Excel files with query: '{query[:100]}...'")
        
        # Retrieve and search files in parallel
        s3_client = _client_manager.get_client('s3')
        loop = asyncio.get_event_loop()
        
        async def _search_single_excel(uri: str, s3_info: Dict[str, str]) -> Optional[Dict[str, Any]]:
            """Retrieve and search single Excel file."""
            try:
                def _get_and_parse():
                    # Get file from S3
                    response = s3_client.get_object(
                        Bucket=s3_info['bucket'],
                        Key=s3_info['key']
                    )
                    content = response['Body'].read()
                    filename = s3_info['key'].split('/')[-1]
                    
                    # Parse Excel content
                    headers, rows, error = ExcelSearchService.parse_excel_content(content, filename)
                    if error:
                        logger.warning(f"Failed to parse {filename}: {error}")
                        return None, filename, len(content)
                    
                    # Search for relevant rows
                    search_result = ExcelSearchService.search_excel(
                        headers=headers,
                        rows=rows,
                        query=query,
                        max_rows=max_rows_per_file,
                        include_context=True
                    )
                    
                    return search_result, filename, len(content)
                
                search_result, filename, file_size = await loop.run_in_executor(_executor, _get_and_parse)
                
                if search_result is None:
                    return None
                
                # Format for LLM
                formatted_text = ExcelSearchService.format_for_llm(
                    search_result,
                    filename,
                    compact=compact_format
                )
                
                result = {
                    's3_uri': f"s3://{s3_info['bucket']}/{s3_info['key']}",
                    'filename': filename,
                    'file_size_bytes': file_size,
                    'search_result': search_result,
                    'formatted_text': formatted_text,
                    'matched_rows': search_result.get('matched_rows', 0),
                    'returned_rows': search_result.get('returned_rows', 0),
                    'total_rows': search_result.get('total_rows_in_file', 0),
                    'search_terms': search_result.get('search_terms', []),
                    'search_mode': 'intelligent'
                }
                
                logger.info(f"✅ Excel search: {filename} - {result['matched_rows']} matches, returning {result['returned_rows']} rows (of {result['total_rows']} total)")
                return result
                
            except Exception as e:
                logger.error(f"Failed to search Excel from {uri}: {e}")
                return None
        
        # Search all files in parallel
        tasks = [_search_single_excel(uri, s3_info) for uri, s3_info in excel_tasks]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out None and exceptions
        for result in results:
            if result and not isinstance(result, Exception):
                excel_results.append(result)
        
        logger.info(f"📊 Excel search complete: {len(excel_results)} files with relevant data")
        return excel_results
    
    @staticmethod
    async def retrieve_excel_files(
        document_uris: List[str]
    ) -> List[Dict[str, Any]]:
        """
        Retrieve Excel/CSV files from S3 in parallel.
        
        DEPRECATED: Use search_excel_files() instead for intelligent search.
        This method returns full base64 content which is expensive for LLM.
        
        Args:
            document_uris: List of document URIs to check and retrieve
        
        Returns:
            List of Excel attachment data
        """
        excel_attachments = []
        processed_uris = set()
        
        # Find Excel files
        excel_tasks = []
        for uri in document_uris:
            if uri in processed_uris:
                continue
            
            if ExcelProcessor.is_excel_file(uri):
                s3_info = ExcelProcessor.extract_s3_info(uri)
                if s3_info:
                    excel_tasks.append((uri, s3_info))
                    processed_uris.add(uri)
        
        if not excel_tasks:
            return []
        
        logger.info(f"Retrieving {len(excel_tasks)} Excel files from S3")
        
        # Retrieve files in parallel
        s3_client = _client_manager.get_client('s3')
        loop = asyncio.get_event_loop()
        
        async def _retrieve_single(uri: str, s3_info: Dict[str, str]) -> Optional[Dict[str, Any]]:
            """Retrieve single Excel file."""
            try:
                def _get_object():
                    response = s3_client.get_object(
                        Bucket=s3_info['bucket'],
                        Key=s3_info['key']
                    )
                    return response['Body'].read()
                
                excel_content = await loop.run_in_executor(_executor, _get_object)
                filename = s3_info['key'].split('/')[-1]
                
                result = ExcelProcessor.format_excel_response(excel_content, filename)
                result['s3_uri'] = f"s3://{s3_info['bucket']}/{s3_info['key']}"
                
                logger.debug(f"Retrieved Excel file: {filename} ({result['size_bytes']} bytes)")
                return result
                
            except Exception as e:
                logger.error(f"Failed to retrieve Excel from {uri}: {e}")
                return None
        
        # Retrieve all files in parallel
        tasks = [_retrieve_single(uri, s3_info) for uri, s3_info in excel_tasks]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out None and exceptions
        for result in results:
            if result and not isinstance(result, Exception):
                excel_attachments.append(result)
        
        logger.info(f"Successfully retrieved {len(excel_attachments)} Excel files")
        return excel_attachments
