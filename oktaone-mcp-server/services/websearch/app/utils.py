"""Utility functions for WebSearch MCP Server."""

import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    """Search result data structure."""
    title: str
    link: str
    snippet: str
    position: int
    query: str
    relevance_score: Optional[float] = None


class DomainFilter:
    """Filter search results by allowed domains."""
    
    @staticmethod
    def is_allowed_domain(url: str, allowed_domains: List[str]) -> bool:
        """
        Check if URL is from an allowed domain.
        
        Args:
            url: URL to check
            allowed_domains: List of allowed domains (e.g., ['okta.com', 'auth0.com'])
        
        Returns:
            True if URL is from an allowed domain
        """
        try:
            parsed = urlparse(url)
            domain = parsed.netloc.lower()
            
            # Remove 'www.' prefix if present
            if domain.startswith('www.'):
                domain = domain[4:]
            
            # Check if domain matches or is subdomain of allowed domains
            for allowed in allowed_domains:
                if domain == allowed or domain.endswith(f'.{allowed}'):
                    return True
            
            return False
        
        except Exception as e:
            logger.warning(f"Error parsing URL {url}: {e}")
            return False
    
    @staticmethod
    def filter_results(
        results: List[Dict[str, Any]],
        allowed_domains: List[str]
    ) -> List[Dict[str, Any]]:
        """
        Filter search results to only include allowed domains.

        Args:
            results: Raw search results from search engine
            allowed_domains: List of allowed domains (empty list = no filtering)

        Returns:
            Filtered list of results
        """
        # If no domain restrictions configured, return all results
        if not allowed_domains:
            logger.info(f"No domain restrictions configured, returning all {len(results)} results")
            return results

        filtered = []
        for result in results:
            url = result.get('link', '')
            if DomainFilter.is_allowed_domain(url, allowed_domains):
                filtered.append(result)
            else:
                logger.debug(f"Filtered out result from disallowed domain: {url}")

        logger.info(f"Filtered {len(results)} results to {len(filtered)} from allowed domains")
        return filtered


class ResultFormatter:
    """Format search results for MCP response."""
    
    @staticmethod
    def format_search_result(
        result: Dict[str, Any], 
        position: int, 
        query: str
    ) -> SearchResult:
        """
        Format a single search result.
        
        Args:
            result: Raw result from search API
            position: Position in search results (1-based)
            query: Original search query
        
        Returns:
            Formatted SearchResult
        """
        return SearchResult(
            title=result.get('title', 'No Title'),
            link=result.get('link', ''),
            snippet=result.get('snippet', ''),
            position=position,
            query=query
        )
    
    @staticmethod
    def format_results_for_response(
        results: List[SearchResult],
        query: str,
        total_raw_results: int,
        features_used: Dict[str, bool],
        performance: Optional[Dict[str, Any]] = None,
        scraped_content: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Format search results for MCP tool response.
        
        Args:
            results: List of SearchResult objects
            query: Original search query
            total_raw_results: Number of raw results before reranking
            features_used: Dict of features used (reranking, etc.)
            performance: Optional performance metrics
            scraped_content: Optional dict of scraped webpage content
        
        Returns:
            Formatted response dict
        """
        formatted_results = []
        
        for r in results:
            result_dict = {
                'title': r.title,
                'url': r.link,
                'snippet': r.snippet,
                'position': r.position,
                'relevance_score': r.relevance_score
            }
            
            # Add scraped content if available for this URL
            if scraped_content and r.link in scraped_content:
                content = scraped_content[r.link]
                # Content is a dict, not an object
                if isinstance(content, dict) and content.get('success'):
                    result_dict['full_content'] = {
                        'title': content.get('title', ''),
                        'meta_description': content.get('meta_description', ''),
                        'content': content.get('content', ''),
                        'url': content.get('url', r.link),
                        'chunks_found': content.get('chunks_found', 0),
                        'chunks_returned': content.get('chunks_returned', 0),
                        'bm25_ranked': content.get('bm25_ranked', False),
                        'relevance_scores': content.get('relevance_scores', [])
                    }
                elif isinstance(content, dict) and content.get('error'):
                    result_dict['full_content'] = {
                        'error': content.get('error'),
                        'success': False
                    }
            
            formatted_results.append(result_dict)
        
        response = {
            'query': query,
            'total_results': total_raw_results,
            'returned_results': len(formatted_results),
            'results': formatted_results,
            'features_used': features_used
        }
        
        if performance:
            response['performance'] = performance
        
        return response
    
    @staticmethod
    def build_site_restriction_query(query: str, domains: List[str]) -> str:
        """
        Build search query with site restrictions (works with DuckDuckGo).

        Args:
            query: Original search query
            domains: List of allowed domains (empty list = no restrictions)

        Returns:
            Query string with site restrictions or original query if no domains
        """
        # If no domain restrictions, return original query
        if not domains:
            logger.info("No domain restrictions configured, using original query")
            return query

        # Build: (site:example.com OR site:another.com) query
        site_restrictions = " OR ".join([f"site:{domain}" for domain in domains])
        return f"({site_restrictions}) {query}"


class URLValidator:
    """Validate and normalize URLs."""
    
    @staticmethod
    def is_valid_url(url: str) -> bool:
        """
        Check if URL is valid.
        
        Args:
            url: URL to validate
        
        Returns:
            True if URL is valid
        """
        try:
            result = urlparse(url)
            return all([result.scheme, result.netloc])
        except Exception:
            return False
    
    @staticmethod
    def normalize_url(url: str) -> str:
        """
        Normalize URL for comparison.
        
        Args:
            url: URL to normalize
        
        Returns:
            Normalized URL
        """
        try:
            parsed = urlparse(url)
            # Remove trailing slash, convert to lowercase
            normalized = f"{parsed.scheme}://{parsed.netloc.lower()}{parsed.path}".rstrip('/')
            if parsed.query:
                normalized += f"?{parsed.query}"
            return normalized
        except Exception:
            return url
