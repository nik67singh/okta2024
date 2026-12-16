"""MCP tool definitions for Kendra server - Clean interface layer."""

import logging
import time
from typing import Any, Dict, List, Optional

from services import KendraService, RerankingService, StorageService
from utils import DocumentUtils
from config import config

logger = logging.getLogger(__name__)


async def advanced_rag_query(
    queries: List[str],
    indexId: str,
    original_query: Optional[str] = None,
    datasource_ids: Optional[List[str]] = None,
    enable_reranking: bool = True,
    enable_excel_processing: bool = True,
    max_results: int = 5
) -> Dict[str, Any]:
    """
    Advanced RAG pipeline that replicates ai-doc-chat capabilities.

    This tool implements a comprehensive RAG pipeline with:
    - Multi-query parallel execution (queries provided by caller)
    - Kendra datasource filtering
    - Document chunk combination and deduplication
    - Advanced reranking using Bedrock models
    - Excel/CSV file detection and retrieval
    - Confidence scoring and metadata enhancement

    Parameters:
        queries (List[str]): List of search queries to execute (required)
        indexId (str): Kendra index ID (required)
        original_query (str, optional): Original user query for tracking/context. Defaults to None.
        datasource_ids (List[str], optional): List of Kendra datasource IDs to filter results. Defaults to None.
        enable_reranking (bool, optional): Enable document reranking using Bedrock. Defaults to True.
        enable_excel_processing (bool, optional): Enable Excel/CSV file detection and retrieval. Defaults to True.
        max_results (int, optional): Maximum number of results to return. Defaults to 5.

    Returns:
        Dict containing enhanced results, confidence scores, and Excel attachments
    """
    
    if not indexId:
        return {'error': 'indexId is required', 'queries': queries}

    # Start overall timing
    start_time = time.time()
    timings = {}

    try:
        # Append original_query to queries if provided and not already in the list
        all_queries = queries.copy()
        if original_query and original_query.strip() and original_query not in all_queries:
            all_queries.append(original_query)
            logger.info(f"📝 Appended original_query to search queries: '{original_query}'")
        
        logger.info(f"🚀 Starting advanced RAG query with {len(all_queries)} queries on index: {indexId}")
        
        # Step 1: Execute queries in TRUE parallel
        step_start = time.time()
        all_results = await KendraService.query_multiple_parallel(
            queries=all_queries,
            index_id=indexId,
            datasource_ids=datasource_ids
        )
        timings['kendra_parallel_queries'] = round(time.time() - step_start, 3)
        logger.info(f"⏱️  Step 1 - Kendra queries: {timings['kendra_parallel_queries']}s")
        logger.info(f"📊 Retrieved {len(all_results)} total chunks from {len(all_queries)} queries")
        logger.info(f"📊 Average chunks per query: {len(all_results) / len(all_queries):.1f}")
        
        if not all_results:
            total_time = round(time.time() - start_time, 3)
            logger.info(f"✅ Query completed in {total_time}s - No results found")
            return {
                'original_query': original_query,
                'queries': all_queries,
                'total_raw_results': 0,
                'combined_documents': 0,
                'final_results_count': 0,
                'results': [],
                'confidence_score': 0.0,
                'excel_attachments': [],
                'datasource_filter': datasource_ids,
                'features_used': {
                    'reranking': False,
                    'excel_processing': False
                },
                'performance': {
                    'total_time_seconds': total_time,
                    'timings': timings
                }
            }
        
        # Step 2: Combine chunks from same documents
        step_start = time.time()
        combined_results = DocumentUtils.combine_chunks_by_document_uri(all_results)
        timings['chunk_combination'] = round(time.time() - step_start, 3)
        logger.info(f"⏱️  Step 2 - Chunk combination: {timings['chunk_combination']}s")
        logger.info(f"📊 Combined: {len(all_results)} chunks → {len(combined_results)} unique documents")
        
        # Log chunk distribution statistics
        chunk_counts = {}
        for doc in combined_results:
            count = doc.get('ChunkCount', 1)
            chunk_counts[count] = chunk_counts.get(count, 0) + 1
        logger.info(f"📊 Chunk distribution: {dict(sorted(chunk_counts.items()))}")
        if any(count > 1 for count in chunk_counts.keys()):
            multi_chunk_docs = sum(1 for doc in combined_results if doc.get('ChunkCount', 1) > 1)
            logger.info(f"📊 Documents combined from multiple chunks: {multi_chunk_docs}/{len(combined_results)}")
        
        # Step 3: Rerank documents if enabled
        reranking_executed = False
        if enable_reranking and len(combined_results) > 1:
            step_start = time.time()
            rerank_query = original_query if original_query else queries[0]
            logger.info(f"🔄 Starting reranking with query: '{rerank_query[:100]}...'")
            final_documents = await RerankingService.rerank_documents(
                documents=combined_results,
                query=rerank_query,
                max_results=max_results
            )
            timings['bedrock_reranking'] = round(time.time() - step_start, 3)
            reranking_executed = True
            logger.info(f"⏱️  Step 3 - Bedrock reranking: {timings['bedrock_reranking']}s")
            logger.info(f"📊 Reranked: {len(combined_results)} documents → top {len(final_documents)} results")
            
            # Log top reranked documents
            for i, doc in enumerate(final_documents[:3], 1):
                title = doc.get('title', 'Unknown')[:50]
                relevance = doc.get('relevance_score', 'N/A')
                confidence = doc.get('confidence', 'N/A')
                logger.info(f"  {i}. {title}... (relevance={relevance}, confidence={confidence})")
        else:
            step_start = time.time()
            # Format without reranking
            final_documents = RerankingService._format_documents_without_reranking(
                combined_results,
                max_results
            )
            timings['document_formatting'] = round(time.time() - step_start, 3)
            logger.info(f"⏱️  Step 3 - Document formatting (no reranking): {timings['document_formatting']}s")
            logger.info(f"📊 Formatted top {len(final_documents)} documents without reranking")
        
        # Step 4: Process Excel/CSV files if enabled
        excel_attachments = []
        excel_processing_executed = False
        if enable_excel_processing:
            step_start = time.time()
            document_uris = [doc.get('uri', '') for doc in final_documents]
            excel_attachments = await StorageService.retrieve_excel_files(document_uris)
            timings['excel_retrieval'] = round(time.time() - step_start, 3)
            
            if excel_attachments:
                excel_processing_executed = True
                logger.info(f"⏱️  Step 4 - Excel retrieval: {timings['excel_retrieval']}s ({len(excel_attachments)} files)")
                # Mark documents with Excel attachments
                excel_uris = {att['s3_uri'] for att in excel_attachments}
                for doc in final_documents:
                    doc_uri = doc.get('uri', '')
                    if doc_uri in excel_uris:
                        doc['excel_attachment'] = True
                        # Find matching attachment
                        for att in excel_attachments:
                            if att['s3_uri'] == doc_uri:
                                doc['excel_filename'] = att['filename']
                                doc['text'] += f"\n\n[EXCEL FILE ATTACHED: {att['filename']} ({att['size_bytes']} bytes)]"
                                break
            else:
                logger.info(f"⏱️  Step 4 - Excel retrieval: {timings['excel_retrieval']}s (no Excel files found)")
        else:
            logger.info(f"⏱️  Step 4 - Excel processing disabled")
        
        # Step 5: Calculate confidence score
        step_start = time.time()
        confidence_score = DocumentUtils.calculate_confidence_score(final_documents)
        timings['confidence_calculation'] = round(time.time() - step_start, 3)
        logger.info(f"⏱️  Step 5 - Confidence calculation: {timings['confidence_calculation']}s (score: {confidence_score})")
        
        # Calculate total time
        total_time = round(time.time() - start_time, 3)
        
        # Prepare final response
        response = {
            'original_query': original_query,
            'queries': all_queries,
            'total_raw_results': len(all_results),
            'combined_documents': len(combined_results),
            'final_results_count': len(final_documents),
            'results': final_documents,
            'confidence_score': confidence_score,
            'excel_attachments': excel_attachments,
            'datasource_filter': datasource_ids,
            'features_used': {
                'reranking': reranking_executed,
                'excel_processing': excel_processing_executed
            },
            'performance': {
                'total_time_seconds': total_time,
                'timings': timings
            }
        }
        
        logger.info(f"✅ Advanced RAG query completed in {total_time}s. Final results: {len(final_documents)}")
        logger.info(f"📊 Performance breakdown: {timings}")
        return response

    except Exception as e:
        total_time = round(time.time() - start_time, 3)
        logger.error(f"❌ Error in advanced RAG query after {total_time}s: {e}", exc_info=True)
        return {
            'error': str(e),
            'original_query': original_query,
            'queries': all_queries if 'all_queries' in locals() else queries,
            'index_id': indexId,
            'results': [],
            'confidence_score': 0.0,
            'excel_attachments': [],
            'performance': {
                'total_time_seconds': total_time,
                'timings': timings,
                'error': True
            }
        }
