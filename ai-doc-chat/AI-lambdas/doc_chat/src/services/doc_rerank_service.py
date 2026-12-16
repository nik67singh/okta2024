from typing import Dict, Any, List
from .base_service import BaseService
from ..utils.doc_utils import DocumentUtils
from ..utils.perf_measure_util import PerformanceMonitor

class DocumentRerankingService(BaseService):
    """
    Service for reranking documents based on relevance.
    """
    def __init__(self):
        super().__init__()
        self.doc_utils = DocumentUtils()
        self.llm_client = None
        
    def initialize(self, config: Dict[str, Any]) -> None:
        """
        Initialize the document reranking service.
        
        Args:
            config: Configuration dictionary with dependencies
        """
        self.llm_client = config['llm_client']
        
    @PerformanceMonitor.measure_execution_time("Document Reranking")
    def rerank_documents(self, documents: List[Dict[str, Any]], question: str) -> List[Dict[str, Any]]:
        """
        Rerank documents based on relevance to question.
        
        Args:
            documents: List of documents to rerank
            question: User question
            
        Returns:
            List[Dict[str, Any]]: Reranked documents
        """
        
        if not documents or len(documents) < 1:
            return []

        # Format documents for reranking
        formatted_documents = self.doc_utils.prepare_documents_for_reranking(documents)
        reranking_request = self.doc_utils.create_reranking_request(formatted_documents, question, num_results=min(len(documents), 5))

        try:
            # Execute reranking
            reranked_docs = self.llm_client.rerank_documents(rerank_requests=reranking_request)
            self.logger.debug(f"Reranking results: {reranked_docs}")
            
            # Process results
            final_contents = self.doc_utils.process_reranked_documents(reranked_docs, formatted_documents)
            return final_contents

        except Exception as e:
            self.logger.error(f"Error in reranking: {str(e)}", exc_info=True)
            self.logger.info("Falling back to original document order...")

            # Fall back to original document order
            final_contents = self.doc_utils.format_fallback_documents(documents)
            return final_contents