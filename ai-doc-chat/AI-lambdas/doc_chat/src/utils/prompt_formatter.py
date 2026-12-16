from typing import Dict, List, Any


class PromptFormatter:
    """
    Utility class for constructing and formatting prompts for LLM interactions.
    """
    @staticmethod
    def format_document_context(documents: List[Dict[str, Any]]) -> str:
        """
        Formats document contents into a string context for LLM.
        
        Args:
            documents: List of document contents
            
        Returns:
            str: Formatted context string
        """

        if not documents or len(documents) < 1:
            return ""

        return "\n".join([
            f"Title: {doc.get('title', '').strip()} Context: {doc['text']} Link: {'' if ('https://' not in doc.get('uri', '') or 'okta.my.salesforce.com' in doc.get('uri', '') or doc.get('uri', '').startswith('500')) else doc.get('uri', '')}"
            for doc in documents
        ])

    @staticmethod
    def process_query_response(query_response: str) -> List[str]:
        """
        Processes LLM-generated query response into a list of queries.
        
        Args:
            query_response: Raw query response from LLM
            
        Returns:
            List[str]: Processed list of queries
        """
        raw_queries = [x.strip() for x in query_response.strip('[]').split(',') if x.strip()]
        return [q.strip('\"').strip() for q in raw_queries]