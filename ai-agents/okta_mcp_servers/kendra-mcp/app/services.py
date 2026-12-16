"""Business logic services for Kendra MCP Server with TRUE async support."""

import asyncio
import logging
from typing import Any, Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor
import boto3
from botocore.config import Config

from config import config
from utils import DocumentUtils, ExcelProcessor, QueryFilterBuilder

logger = logging.getLogger(__name__)

# Thread pool for running synchronous boto3 calls in parallel
# This is the key to TRUE async behavior with boto3
_executor = ThreadPoolExecutor(max_workers=10)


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
                retries={'max_attempts': 3, 'mode': 'adaptive'}
            )
            client_config['config'] = botocore_config
            
            self._clients[key] = session.client(service_name, **client_config)
            logger.info(f"✅ Created new {service_name} client for region {actual_region} (will be reused)")
        
        return self._clients[key]


# Global client manager instance
_client_manager = AWSClientManager()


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
        datasource_ids: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Execute multiple Kendra queries in TRUE parallel.
        
        This is the KEY performance improvement - queries run concurrently!
        
        Args:
            queries: List of search queries
            index_id: Kendra index ID
            region: AWS region override
            datasource_ids: Optional datasource filter
        
        Returns:
            List of all result items from all queries (flattened)
        """
        logger.info(f"Executing {len(queries)} Kendra queries in parallel")
        
        actual_region = region or config.aws.region
        kendra_client = _client_manager.get_client('kendra', actual_region)
        loop = asyncio.get_event_loop()
        
        def _query_single(q: str) -> List[Dict[str, Any]]:
            """Execute single query synchronously."""
            import time
            query_start = time.time()
            try:
                query_params = {
                    'IndexId': index_id,
                    'QueryText': q.strip()[0:999],  # Truncate to 999 chars like AI-DOC-CHAT
                    'PageSize': 10  # Explicit page size matching AI-DOC-CHAT configuration
                }
                
                # Add datasource filter
                attribute_filter = QueryFilterBuilder.build_datasource_filter(datasource_ids)
                if attribute_filter:
                    query_params['AttributeFilter'] = attribute_filter
                
                # Use retrieve() method instead of query() to match AI-DOC-CHAT
                response = kendra_client.retrieve(**query_params)
                result_items = response.get('ResultItems', [])
                query_time = time.time() - query_start
                logger.info(f"⏱️ Individual query '{q[:50]}...' took {query_time:.3f}s ({len(result_items)} results)")
                return result_items
                
            except Exception as e:
                logger.error(f"Error in query '{q}': {e}")
                return []
        
        # Create async tasks - each runs in thread pool
        tasks = [
            loop.run_in_executor(_executor, _query_single, query)
            for query in queries
        ]
        
        # Execute all queries in TRUE parallel
        query_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Flatten results
        all_results = []
        for i, result in enumerate(query_results):
            if isinstance(result, Exception):
                logger.error(f"Exception in query '{queries[i]}': {result}")
            elif isinstance(result, list):
                all_results.extend(result)
        
        logger.info(f"Parallel execution complete: {len(all_results)} total results")
        return all_results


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
            cls._bedrock_client = _client_manager.get_client('bedrock-agent-runtime')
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
            
            # Run reranking in thread pool
            rerank_response = await loop.run_in_executor(_executor, _rerank)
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
    async def retrieve_excel_files(
        document_uris: List[str]
    ) -> List[Dict[str, Any]]:
        """
        Retrieve Excel/CSV files from S3 in parallel.
        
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
