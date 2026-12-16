"""Utility functions for Kendra MCP Server - Document processing and AWS helpers."""

import base64
import logging
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse, unquote

logger = logging.getLogger(__name__)


class DocumentUtils:
    """Utility class for document processing and formatting."""

    @staticmethod
    def _get_score_confidence_value(confidence: str) -> float:
        """
        Convert confidence string to numeric value for sorting.
        Matches AI-DOC-CHAT implementation exactly.
        
        Args:
            confidence: Confidence string from Kendra
            
        Returns:
            float: Numeric confidence value
        """
        confidence_map = {
            "VERY_HIGH": 1.0,
            "HIGH": 0.75,
            "MEDIUM": 0.50,
            "LOW": 0.25,
            "NOT_AVAILABLE": 0.0,
        }
        return confidence_map.get(confidence, 0.0)

    @staticmethod
    def combine_chunks_by_document_uri(all_results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Combine content from chunks with the same DocumentURI to provide better context.
        Replicates AI-DOC-CHAT logic exactly with comprehensive logging.
        
        Args:
            all_results: List of document results from Kendra
            
        Returns:
            List[Dict[str, Any]]: Combined documents with merged content per unique DocumentURI
        """
        if not all_results:
            logger.info("No results to combine")
            return []
        
        logger.info(f"Starting chunk combination for {len(all_results)} total results")
        
        # Group documents by DocumentURI
        document_groups = {}
        for result in all_results:
            doc_uri = result.get('DocumentURI', '')
            if doc_uri not in document_groups:
                document_groups[doc_uri] = []
            document_groups[doc_uri].append(result)
        
        logger.info(f"Grouped into {len(document_groups)} unique document URIs")
        
        # Combine chunks for each document URI
        combined_results = []
        for doc_uri, chunks in document_groups.items():
            if not chunks:
                continue
            
            # If there are multiple chunks, combine their content
            if len(chunks) > 1:
                logger.info(f"Processing document with {len(chunks)} chunks: {doc_uri}")
                
                # Sort chunks by confidence score (highest first) to prioritize better content
                sorted_chunks = sorted(
                    chunks, 
                    key=lambda x: DocumentUtils._get_score_confidence_value(
                        x.get('ScoreAttributes', {}).get('ScoreConfidence', 'LOW')
                    ),
                    reverse=True
                )
                
                # Use the first (highest confidence) chunk as the base document
                base_doc = sorted_chunks[0].copy()
                
                # Combine content from all chunks
                combined_content = []
                seen_content = set()  # To avoid duplicate content within the same document
                
                for i, chunk in enumerate(sorted_chunks):
                    # Handle both 'Content' field (from retrieve) and 'DocumentExcerpt' (from query)
                    content = chunk.get('Content', '').strip()
                    if not content:
                        content = chunk.get('DocumentExcerpt', {}).get('Text', '').strip()
                    
                    if content and content not in seen_content:
                        combined_content.append(content)
                        seen_content.add(content)
                        confidence = chunk.get('ScoreAttributes', {}).get('ScoreConfidence', 'UNKNOWN')
                        logger.debug(f"  Chunk {i+1}/{len(sorted_chunks)}: {len(content)} chars, confidence={confidence}")
                
                # Join content with double newlines for better separation
                base_doc['Content'] = '\n\n'.join(combined_content)
                base_doc['CombinedContent'] = base_doc['Content']  # Keep both for compatibility
                
                # Use the highest confidence score among all chunks
                base_doc.setdefault('ScoreAttributes', {})['ScoreConfidence'] = sorted_chunks[0].get('ScoreAttributes', {}).get('ScoreConfidence', 'LOW')
                
                # Add metadata about combination
                base_doc['ChunkCount'] = len(chunks)
                base_doc['CombinedFromChunks'] = True
                
                logger.info(f"Combined {len(chunks)} chunks for document: {doc_uri}")
                logger.info(f"  Final content length: {len(base_doc['Content'])} characters")
                logger.info(f"  Highest confidence: {base_doc['ScoreAttributes']['ScoreConfidence']}")
                
                combined_results.append(base_doc)
            else:
                # Single chunk - use as is
                base_doc = chunks[0].copy()
                
                # Ensure Content field exists
                if 'Content' not in base_doc:
                    base_doc['Content'] = base_doc.get('DocumentExcerpt', {}).get('Text', '')
                base_doc['CombinedContent'] = base_doc['Content']
                base_doc['ChunkCount'] = 1
                base_doc['CombinedFromChunks'] = False
                
                logger.debug(f"Single chunk document: {doc_uri}")
                combined_results.append(base_doc)
        
        logger.info(f"Chunk combination complete: {len(all_results)} chunks → {len(combined_results)} unique documents")
        return combined_results

    @staticmethod
    def prepare_documents_for_reranking(documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Prepare documents for Bedrock reranking.
        Matches AI-DOC-CHAT implementation with proper field handling.
        
        Optimized: Uses list comprehension for better performance.
        """
        formatted_docs = []
        for doc in documents:
            # Try Content first (from retrieve or our combination), then fall back to DocumentExcerpt
            text_content = doc.get('Content', '')
            if not text_content:
                text_content = doc.get('CombinedContent', '')
            if not text_content:
                text_content = doc.get('DocumentExcerpt', {}).get('Text', '')
            
            # Get title - handle both dict and string formats
            title = doc.get('DocumentTitle', '')
            if isinstance(title, dict):
                title = title.get('Text', '')
            
            formatted_doc = {
                'inlineDocumentSource': {
                    'jsonDocument': {
                        'id': doc.get('Id', ''),
                        'text': text_content,
                        'title': title,
                        'uri': doc.get('DocumentURI', ''),
                        'confidence': doc.get('ScoreAttributes', {}).get('ScoreConfidence', 'LOW')
                    },
                    'type': 'JSON'
                },
                'type': 'INLINE'
            }
            formatted_docs.append(formatted_doc)
            
        logger.debug(f"Prepared {len(formatted_docs)} documents for reranking")
        return formatted_docs

    @staticmethod
    def create_reranking_request(
        formatted_documents: List[Dict[str, Any]], 
        query: str, 
        model_arn: str,
        num_results: int = 5
    ) -> Dict[str, Any]:
        """Create Bedrock reranking request."""
        return {
            'queries': [{
                'textQuery': {
                    'text': query
                },
                'type': 'TEXT'
            }],
            'rerankingConfiguration': {
                'bedrockRerankingConfiguration': {
                    'modelConfiguration': {
                        'modelArn': model_arn,
                    },
                    'numberOfResults': min(num_results, len(formatted_documents))
                },
                'type': 'BEDROCK_RERANKING_MODEL'
            },
            'sources': formatted_documents
        }

    @staticmethod
    def calculate_confidence_score(documents: List[Dict[str, Any]]) -> float:
        """Calculate average confidence score from documents."""
        confidence_map = {
            "NOT_AVAILABLE": 0.0,
            "LOW": 0.25,
            "MEDIUM": 0.50,
            "HIGH": 0.75,
            "VERY_HIGH": 1.0,
        }

        if not documents:
            return 0.0

        scores = []
        for doc in documents:
            confidence = doc.get('confidence', 'NOT_AVAILABLE')
            score = confidence_map.get(confidence, 0.0)
            scores.append(score)

        return round(sum(scores) / len(scores) if scores else 0.0, 2)


class ExcelProcessor:
    """Utility class for handling Excel and CSV files."""

    EXCEL_EXTENSIONS = ('.xlsx', '.xls', '.csv')
    
    EXTENSION_TO_MIME_TYPE = {
        'csv': 'text/csv',
        'xls': 'application/vnd.ms-excel',
        'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    }

    @staticmethod
    def is_excel_file(uri: str) -> bool:
        """Check if URI points to Excel/CSV file."""
        decoded_uri = unquote(uri)
        return decoded_uri.lower().endswith(ExcelProcessor.EXCEL_EXTENSIONS)

    @staticmethod
    def extract_s3_info(uri: str) -> Optional[Dict[str, str]]:
        """Extract S3 bucket and key from URI."""
        try:
            decoded_uri = unquote(uri)
            parsed = urlparse(decoded_uri)

            if parsed.scheme == 's3':
                bucket = parsed.netloc
                key = parsed.path.lstrip('/')
            elif 'amazonaws.com' in parsed.netloc:
                hostname_parts = parsed.netloc.split('.')
                if len(hostname_parts) >= 1:
                    bucket = hostname_parts[0]
                    path_parts = parsed.path.strip('/').split('/')
                    key = unquote('/'.join(path_parts))
                else:
                    return None
            else:
                return None

            return {'bucket': bucket, 'key': key}
        except Exception as e:
            logger.debug(f"Failed to extract S3 info from URI {uri}: {e}")
            return None

    @staticmethod
    def format_excel_response(
        excel_content: bytes, 
        filename: str
    ) -> Dict[str, Any]:
        """Format Excel file data for response."""
        file_ext = filename.lower().split('.')[-1] if '.' in filename else ''
        content_type = ExcelProcessor.EXTENSION_TO_MIME_TYPE.get(
            file_ext, 
            'application/octet-stream'
        )
        excel_base64 = base64.b64encode(excel_content).decode('utf-8')

        return {
            'filename': filename,
            'content_type': content_type,
            'size_bytes': len(excel_content),
            'content_base64': excel_base64
        }


class QueryFilterBuilder:
    """Build Kendra AttributeFilter for datasource filtering."""
    
    @staticmethod
    def build_datasource_filter(datasource_ids: List[str]) -> Optional[Dict[str, Any]]:
        """
        Build AttributeFilter for datasource IDs.
        
        Returns None if no datasource_ids provided.
        Single datasource uses EqualsTo, multiple use OrAllFilters.
        """
        if not datasource_ids:
            return None
            
        if len(datasource_ids) == 1:
            # Single datasource - simple EqualsTo
            return {
                'EqualsTo': {
                    'Key': '_data_source_id',
                    'Value': {
                        'StringValue': datasource_ids[0]
                    }
                }
            }
        else:
            # Multiple datasources - OR filter
            or_filters = []
            for ds_id in datasource_ids:
                or_filters.append({
                    'EqualsTo': {
                        'Key': '_data_source_id',
                        'Value': {
                            'StringValue': ds_id
                        }
                    }
                })
            return {
                'OrAllFilters': or_filters
            }
