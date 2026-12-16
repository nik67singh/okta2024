import json
import logging
import traceback
import time
from typing import Dict, Any, List

# internal imports
from .services.connection_service import ConnectionService
from .services.query_generation_service import QueryGenerationService
from .services.doc_retrieval_service import DocumentRetrievalService
from .services.doc_rerank_service import DocumentRerankingService
from .services.answer_generation_service import AnswerGenerationService
from .services.excel_file_retrieval_service import ExcelFileRetrievalService
from .llm import ManageLLM
from commons.db.dynamodb import DbRecords
from .utils.perf_measure_util import PerformanceMonitor
from .utils.chat_history_utils import ChatHistoryUtils
from .utils.doc_utils import DocumentUtils
from .utils.logger_util import LoggerUtil
from .services.guardrail_service import GuardrailService

logger = LoggerUtil.get_logger('DocChatRerank', level=logging.INFO, console_output=True)

class DocChatRerank:
    """
    Orchestrates document-based chat workflows by coordinating various services.
    """
    
    def __init__(self, event: Dict[str, Any] = None, is_local: bool = False):
        """Initialize the orchestrator class and its required services."""
        # Core dependencies
        self.chat_history_utils = ChatHistoryUtils()
        self.doc_utils = DocumentUtils() 
        # Services
        self.connection_service = ConnectionService()
        self.query_generation_service = QueryGenerationService()
        self.document_retrieval_service = DocumentRetrievalService()
        self.document_reranking_service = DocumentRerankingService()
        self.answer_generation_service = AnswerGenerationService()
        self.excel_file_retrieval_service = ExcelFileRetrievalService()
        
        # State
        self.llm_client = None
        self.db_records = None
        self.chat_history = []
        self.source_docs = []
        self.feedback_id = None
        self.payload = None
        self.guardrail_service = None
        
        body = json.loads(event["body"])
        self.payload = body["payload"]
        try:
            logger.info(f"Processing Payload: {self.payload}")
            # Initialize services in sequence
            self._initialize_services(is_local)
        except Exception as e:
            logger.error(f"Error initializing services: {str(e)}")
            logger.error(f"Error stack trace: {traceback.format_exc()}")
            raise e            

    @PerformanceMonitor.measure_execution_time("Pipeline Execution")
    def process_request(self) -> Dict[str, Any]:
        """
        Process a chat request by orchestrating all the required services.
        
        Args:
            event: Lambda event with user question and metadata
            is_local: Whether running in local development mode
            
        Returns:
            Dict[str, Any]: Response with answer and metadata
        """
        
        try:
            # Extract payload
            
            question = self.guardrail_service.apply_guardrail_policy(self.payload["question"], "input").strip()
            logger.info(f"Guardrail Question: {question}")
            # Prepare additional parameters for LLM invocation
            additional_params = {}
            if self.payload.get("image", "") != "":
                additional_params['image'] = self.payload.get("image", "")
            if self.payload.get("file", "") != "":
                additional_params['file'] = self.payload.get("file", "")

            # Generate queries
            queries = self.query_generation_service.generate_queries(
                question= question,
                chat_history=self.chat_history, **additional_params
            )

            # Append the original Question
            queries.append(question)


            # Retrieve documents
            documents = self.document_retrieval_service.retrieve_documents(queries)
            
            # Rerank documents
            reranked_documents = self.document_reranking_service.rerank_documents(
                documents=documents,
                question=question
            )

            # Enhance documents with full Excel files if any are found
            enhancement_result = self.excel_file_retrieval_service.enhance_documents_with_excel(reranked_documents)
            enhanced_documents = enhancement_result['documents']
            excel_attachments = enhancement_result['excel_attachments']

            # Update S3 links to Google Drive links before answer generation
            enhanced_documents = self.doc_utils.update_document_links(enhanced_documents)

            # Generate answer
            # If we have Excel attachments, include them in the additional params
            if excel_attachments:
                # For now, add Excel attachment info to context through additional_params
                # Future enhancement: modify LLM to handle actual file attachments
                additional_params['excel_files'] = excel_attachments
            
            answer, self.chat_history = self.answer_generation_service.generate_answer(
                documents=enhanced_documents,
                question=question,
                chat_history=self.chat_history,
                **additional_params
            )
            
            # Keep only last 3 messages in chat history
            self.chat_history = self.chat_history[-3:]
            
            # Store feedback ID
            retriever = self.document_retrieval_service.get_retriever()
            self.feedback_id = self.db_records.store_feedback_id(
                query_id=retriever.get_query_id(),
                result_id=self.doc_utils.get_result_id(result=enhanced_documents)
            )
                                    
            # Format source documents
            self.source_docs = self.doc_utils.get_docs(enhanced_documents)
            
            # Prepare response
            response = {
                "answer": self.guardrail_service.apply_guardrail_policy(answer.strip(), "output"),
                "chat_history": self.chat_history,
                "source_docs": self.source_docs,
                "feedback_id": self.feedback_id,
                "overall_docs_confidence_score": self.doc_utils.get_confidence_score(enhanced_documents),
                "excel_attachments": excel_attachments
            }
            logger.info("Pipeline processing completed successfully.")
            return response
            
        except Exception as e:
            logger.error(f"Error in process_request: {str(e)}")
            logger.error(f"Error stack trace: {traceback.format_exc()}")
            return {
                "answer": "An error occurred while processing your request. Please try again later.",
                "chat_history": self.chat_history or [],
                "source_docs": [],
                "feedback_id": None,
                "overall_docs_confidence_score": 0.0,
                "excel_attachments": []
            }
    
    def _initialize_services(self, is_local: bool) -> None:
        """
        Initialize all required services in the correct sequence.
        
        Args:
            payload: Request payload
            is_local: Whether running in local development mode
        """
        
        source = self.payload.get("source", None)
            
        if not source:
            raise ValueError("Missing 'source' in payload")
        
        # Initialize connection service
        if is_local:
            logger.info("Running in local mode")
            self.connection_service.initialize({'is_local': is_local})
        boto3_session = self.connection_service.get_boto3_session()
        
        # Initialize LLM client
        self.llm_client = ManageLLM(boto_client=boto3_session)
        
        # Initialize DB records
        self.db_records = DbRecords(boto_client=boto3_session, source=source)
        
        # Load chat history
        self.chat_history = self.chat_history_utils.load_chat_history(self.payload)
        
        # Initialize remaining services with dependencies
        self.query_generation_service.initialize({
            'llm_client': self.llm_client,
            'db_records': self.db_records
        })

        self.document_retrieval_service.initialize(config={
            'boto3_session': boto3_session,
            'db_records': self.db_records,
            'Groups': self.payload.get('group', []),
            'UserId': self.payload.get('user', None)
        },
        )
        
        self.document_reranking_service.initialize({
            'llm_client': self.llm_client
        })
        
        self.answer_generation_service.initialize({
            'llm_client': self.llm_client,
            'db_records': self.db_records
        })

        self.excel_file_retrieval_service.initialize({
            'boto3_session': boto3_session
        })

        self.guardrail_service = GuardrailService(
            bedrock_client=self.llm_client.get_bedrock_client()
        )