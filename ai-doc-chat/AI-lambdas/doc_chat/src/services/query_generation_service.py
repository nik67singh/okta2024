from typing import Dict, Any, List, Optional
from .base_service import BaseService
from ..utils.prompt_formatter import PromptFormatter
from ..utils.perf_measure_util import PerformanceMonitor
from ..llm import ManageLLM

class QueryGenerationService(BaseService):
    """
    Service for generating search queries from user questions.
    """
    def __init__(self):
        super().__init__()
        self.llm_client = None
        self.db_records = None
        self.prompt_formatter = PromptFormatter()
        
    def initialize(self, config: Dict[str, Any]) -> None:
        """
        Initialize the query generation service.
        
        Args:
            config: Configuration dictionary with dependencies
        """
        self.llm_client = config['llm_client']
        self.db_records = config['db_records']
        
    @PerformanceMonitor.measure_execution_time("Query Generation")
    def generate_queries(self, question: str, chat_history: List, image: Optional[str] = None, file: Optional[str] = None) -> List[str]:
        """
        Generate search queries based on user question and chat history.
        
        Args:
            question: User question
            chat_history: Previous conversation history
            image: Optional base64-encoded image
            file: Optional base64-encoded file

        Returns:
            List[str]: Generated search queries
        """
        # Get LLM configuration 
        llm_config = self.db_records.get_condensed_question_config()

        additional_params = {}
        if image:
            additional_params['image'] = image

        # Generate queries
        q_list = self.llm_client.invoke_llm(
            llm_config, self.db_records.get_condensed_question_prompt_template(), question, context="",
            chat_history=chat_history, **additional_params)
        
        # Process query response
        queries = self.prompt_formatter.process_query_response(q_list[0])
        
        self.logger.info(f"Generated queries: {queries}")
        return queries