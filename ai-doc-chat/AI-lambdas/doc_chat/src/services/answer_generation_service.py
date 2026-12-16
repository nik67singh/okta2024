from typing import Dict, Any, List, Tuple, Optional
from .base_service import BaseService
from ..utils.prompt_formatter import PromptFormatter
from ..utils.perf_measure_util import PerformanceMonitor


class AnswerGenerationService(BaseService):
    """
    Service for generating answers from retrieved documents.
    """
    
    # Constants for formatting
    SEPARATOR_LINE_LENGTH = 30
    
    def __init__(self):
        super().__init__()
        self.llm_client = None
        self.db_records = None
        self.prompt_formatter = PromptFormatter()
        
    def initialize(self, config: Dict[str, Any]) -> None:
        """
        Initialize the answer generation service.
        
        Args:
            config: Configuration dictionary with dependencies
        """
        self.llm_client = config['llm_client']
        self.db_records = config['db_records']
        
    @PerformanceMonitor.measure_execution_time("Answer Generation")
    def generate_answer(self, 
                        documents: List[Dict[str, Any]],
                        question: str,
                        chat_history: List,
                        image: Optional[str] = None,
                        file: Optional[str] = None,
                        excel_files: Optional[List[Dict[str, Any]]] = None) -> Tuple[str, List]:
        """
        Generate answer based on documents, question, and optional inputs.

        Args:
            documents: Relevant documents
            question: User question
            chat_history: Previous conversation history
            image: Optional base64-encoded image
            file: Optional base64-encoded file
            excel_files: Optional list of Excel file attachments

        Returns:
            Tuple[str, List]: Generated answer and updated chat history
        """
        # Format context from documents
        context = self.prompt_formatter.format_document_context(documents)
        
        # Add Excel file information to context if available
        if excel_files:
            excel_context = self._format_excel_files_context(excel_files)
            context = f"{context}\n\n{excel_context}"

        # Get LLM config and create prompt
        llm_config = self.db_records.get_combine_docs_llm_config()

        # Prepare additional parameters for LLM invocation
        additional_params = {}
        if image:
            additional_params['image'] = image
        if file:
            additional_params['file'] = file

        # Generate answer with LLM, passing additional parameters if available
        answer, token_usage = self.llm_client.invoke_llm(
            llm_config,
            self.db_records.get_combine_docs_chain_template(),
            question,
            context=context,
            chat_history=chat_history,
            **additional_params  # Pass only non-None parameters
        )

        self.logger.info(f"LLM token usage: {token_usage}")
        
        # Update chat history
        updated_chat_history = chat_history.copy()
        updated_chat_history.append((question, answer))
        
        return answer, updated_chat_history
    
    def _format_excel_files_context(self, excel_files: List[Dict[str, Any]]) -> str:
        """
        Format Excel file attachments into context for the LLM.
        
        Args:
            excel_files: List of Excel file attachment metadata
            
        Returns:
            str: Formatted context describing available Excel files
        """
        if not excel_files:
            return ""
            
        context = "=== EXCEL FILES AVAILABLE ===\n"
        context += "The following Excel files are available for analysis:\n\n"
        
        for i, excel_file in enumerate(excel_files, 1):
            filename = excel_file.get('filename', 'Unknown file')
            size_bytes = excel_file.get('size_bytes', 0)
            size_mb = round(size_bytes / (1024 * 1024), 2) if size_bytes > 0 else 0
            s3_uri = excel_file.get('s3_uri', 'Unknown location')
            
            context += f"{i}. **{filename}**\n"
            context += f"   - Size: {size_mb} MB ({size_bytes:,} bytes)\n"
            context += f"   - Location: {s3_uri}\n"
            context += f"   - Status: Complete file available for analysis\n\n"
        
        context += "IMPORTANT: You have access to the complete Excel files mentioned above. "
        context += "When answering questions about data in these files, you can reference the full content, "
        context += "including all sheets, formulas, charts, and formatting. Provide comprehensive analysis "
        context += "based on the complete file contents rather than just the document chunks.\n"
        context += "=" * self.SEPARATOR_LINE_LENGTH
        
        return context