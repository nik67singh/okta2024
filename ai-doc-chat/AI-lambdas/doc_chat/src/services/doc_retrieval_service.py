import os
from typing import Dict, Any, List
from .base_service import BaseService
from concurrent.futures import ThreadPoolExecutor, as_completed
from ..utils.perf_measure_util import PerformanceMonitor
from ..retriver import Retriever


class DocumentRetrievalService(BaseService):
    """
    Service for retrieving documents from knowledge base.
    """
    def __init__(self):
        super().__init__()
        self.retriever = None
        self.boto3_session = None
        
    def initialize(self, config: Dict[str,  Any]) -> None:
        """
        Initialize the document retrieval service.
        
        Args:
            config: Configuration dictionary with dependencies
        """
        self.boto3_session = config['boto3_session']
        db_records = config['db_records']
        groups = config['Groups']
        userId = config['UserId']
        
        # Initialize retriever
        self.retriever = Retriever(
            index_id=db_records.get_index_id(),
            region_name=os.getenv("AWS_REGION_NAME"),
            attribute_filter=db_records.get_attribute_filter(),
            min_score_confidence=0.3,
            groups=groups,
            user_id=userId
        )
        
    @PerformanceMonitor.measure_execution_time("Document Retrieval")
    def retrieve_documents(self, queries: List[str]) -> List[Dict[str, Any]]:
        """
        Retrieve documents from knowledge base based on queries.
        
        Args:
            queries: List of search queries
            
        Returns:
            List[Dict[str, Any]]: Unique document results
        """
        all_results = []
        max_workers = min(len(queries), os.cpu_count() * 2 or 4)  # Use 2x CPU cores or max 4
        
        # Helper function for thread execution
        def execute_query(query):
            self.logger.info(f"Executing query: {query}")
            try:
                return self.retriever._kendra_query(boto3_client=self.boto3_session, query=query)
            except Exception as e:
                self.logger.error(f"Error executing query '{query}': {str(e)}")
                return []
        
        # Execute queries in parallel
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all tasks and map them to their queries for logging
            future_to_query = {executor.submit(execute_query, query): query for query in queries}
            
            # Process results as they complete
            for future in as_completed(future_to_query):
                query = future_to_query[future]
                try:
                    documents = future.result()
                    self.logger.info(f"Query completed: '{query}' returned {len(documents)} documents")
                    all_results.extend(documents)
                except Exception as e:
                    self.logger.error(f"Exception processing query '{query}': {str(e)}")

        # Combine chunks from same document URI before reranking
        combined_results = self._combine_chunks_by_document_uri(all_results)
        self.logger.info(f"Total documents: {len(all_results)}")
        self.logger.info(f"Combined unique documents: {len(combined_results)}")
        
        return combined_results
    
    def _combine_chunks_by_document_uri(self, all_results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Combine content from chunks with the same DocumentURI to provide better context.
        
        Args:
            all_results: List of document results from Kendra
            
        Returns:
            List[Dict[str, Any]]: Combined documents with merged content per unique DocumentURI
        """
        if not all_results:
            return []
            
        # Group documents by DocumentURI
        document_groups = {}
        for result in all_results:
            doc_uri = result.get('DocumentURI', '')
            if doc_uri not in document_groups:
                document_groups[doc_uri] = []
            document_groups[doc_uri].append(result)
        
        # Combine chunks for each document URI
        combined_results = []
        for doc_uri, chunks in document_groups.items():
            if not chunks:
                continue
                
            # Use the first chunk as the base document
            base_doc = chunks[0].copy()
            
            # If there are multiple chunks, combine their content
            if len(chunks) > 1:
                # Sort chunks by confidence score (highest first) to prioritize better content
                sorted_chunks = sorted(
                    chunks, 
                    key=lambda x: self._get_score_confidence_value(x.get('ScoreAttributes', {}).get('ScoreConfidence', 'LOW')),
                    reverse=True
                )
                
                # Combine content from all chunks
                combined_content = []
                seen_content = set()  # To avoid duplicate content within the same document
                
                for chunk in sorted_chunks:
                    content = chunk.get('Content', '').strip()
                    if content and content not in seen_content:
                        combined_content.append(content)
                        seen_content.add(content)
                
                # Join content with double newlines for better separation
                base_doc['Content'] = '\n\n'.join(combined_content)
                
                # Use the highest confidence score among all chunks
                base_doc.setdefault('ScoreAttributes', {})['ScoreConfidence'] = sorted_chunks[0].get('ScoreAttributes', {}).get('ScoreConfidence', 'LOW')
                
                self.logger.info(f"Combined {len(chunks)} chunks for document: {doc_uri}")
            
            combined_results.append(base_doc)
        
        return combined_results
    
    def _get_score_confidence_value(self, confidence: str) -> float:
        """
        Convert confidence string to numeric value for sorting.
        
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
    
    def get_retriever(self) -> Retriever:
        """
        Get the retriever instance.
        
        Returns:
            Retriever: The retriever instance
        """
        return self.retriever
    
    def get_query_id(self) -> str:
        """
        Get the last query ID.
        
        Returns:
            str: Query ID from Kendra
        """
        return self.retriever.get_query_id()