"""Query parsing utilities for LLM responses."""
import json
import re
import ast
from typing import List
import logging

logger = logging.getLogger(__name__)


class QueryParser:
    """Parse search queries from LLM responses."""
    
    @staticmethod
    def parse_queries(response_text: str) -> List[str]:
        """
        Parse queries from LLM response.
        
        Supports:
        - JSON arrays: ["query1", "query2"]
        - Python lists: ['query1', 'query2']
        - Newline separated: query1\nquery2
        - Numbered lists: 1. query1\n2. query2
        """
        # Try JSON code block extraction
        queries = QueryParser._try_json_extraction(response_text)
        if queries:
            return queries
        
        # Try line-by-line parsing
        return QueryParser._parse_lines(response_text)
    
    @staticmethod
    def _try_json_extraction(text: str) -> List[str]:
        """Extract queries from JSON or Python list format."""
        # Extract from code block
        match = re.search(r'```(?:json)?\s*\n(.*?)\n```', text, re.DOTALL)
        if match:
            text = match.group(1)
        
        if not text.strip().startswith('['):
            return []
        
        # Try JSON
        try:
            queries = json.loads(text)
            if isinstance(queries, list):
                return [str(q).strip() for q in queries if str(q).strip()]
        except json.JSONDecodeError:
            pass
        
        # Try Python literal
        try:
            queries = ast.literal_eval(text.strip())
            if isinstance(queries, list):
                return [str(q).strip() for q in queries if str(q).strip()]
        except (ValueError, SyntaxError):
            pass
        
        return []
    
    @staticmethod
    def _parse_lines(text: str) -> List[str]:
        """Parse queries from newline-separated or numbered list."""
        queries = []
        for line in text.strip().split('\n'):
            line = line.strip()
            if not line:
                continue
            
            # Remove numbering (1., 2., etc.)
            if line[0].isdigit() and '.' in line[:5]:
                line = line.split('.', 1)[1].strip()
            
            # Remove markdown markers
            if line.startswith(('-', '*', '•')):
                line = line[1:].strip()
            
            # Remove quotes
            line = line.strip('"\'')
            
            if line:
                queries.append(line)
        
        return queries