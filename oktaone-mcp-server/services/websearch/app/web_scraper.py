"""
Intelligent Web Scraper for WebSearch MCP Server with BM25 Ranking.

Extracts and ranks content from webpages using BM25:
- Scrapes full page content using ThreadPoolExecutor for parallel I/O
- Splits into meaningful chunks
- Ranks chunks by relevance to query using BM25 (with singleton stemmer)
- Returns only the most relevant content

Keeps token count low while maximizing relevance.
"""

import asyncio
import logging
import os
import re
import warnings
from typing import Dict, List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor
import requests
from bs4 import BeautifulSoup

# Suppress SSL warnings when DISABLE_SSL_VERIFY is set (for corporate proxy)
if os.getenv("DISABLE_SSL_VERIFY", "false").lower() == "true":
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger(__name__)

# Optional imports for BM25 ranking
try:
    import bm25s
    BM25_AVAILABLE = True
except ImportError:
    BM25_AVAILABLE = False
    logger.warning("bm25s not available - web scraper will use basic extraction")

# Optional import for stemming (improves BM25 quality)
# CRITICAL: Singleton pattern - create ONCE at module load to avoid slow re-initialization
try:
    import Stemmer
    STEMMER_AVAILABLE = True
    _STEMMER_INSTANCE = Stemmer.Stemmer("english")
    logger.info("✅ PyStemmer initialized (singleton)")
except ImportError:
    STEMMER_AVAILABLE = False
    _STEMMER_INSTANCE = None
    logger.info("PyStemmer not available - BM25 will work without stemming")

# Thread pool for parallel scraping - shared across all requests
# Using requests (sync) + ThreadPoolExecutor is often faster than aiohttp for small batches
_scraper_executor = ThreadPoolExecutor(max_workers=10)

# Request timeout
REQUEST_TIMEOUT = 10  # seconds

# User agent to avoid blocks
USER_AGENT = "Mozilla/5.0 (compatible; OktaMCPBot/1.0; +https://okta.com)"

# BM25 Configuration - INCREASED for better LLM context
MAX_CHUNKS_TO_RETURN = 10  # Maximum relevant chunks per page (was 5)
MIN_CHUNK_LENGTH = 30  # Minimum characters for a chunk (was 50)
MAX_CHUNK_LENGTH = 800  # Maximum characters per chunk (was 500)
BM25_MIN_SCORE = 0.05  # Minimum score to consider relevant (was 0.1)


class WebScraperService:
    """Intelligent web scraper with BM25-based content ranking."""
    
    @staticmethod
    def _clean_text(text: str) -> str:
        """Clean and normalize text."""
        if not text:
            return ""
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text)
        # Remove leading/trailing whitespace
        text = text.strip()
        return text
    
    @staticmethod
    def _is_meaningful_paragraph(text: str) -> bool:
        """Check if paragraph contains meaningful content."""
        if not text or len(text) < 50:
            return False
        # Skip navigation-like text
        skip_patterns = [
            r'^(skip to|jump to|go to|navigate to)',
            r'^(home|menu|search|login|sign in|sign up)',
            r'^(cookie|privacy|terms)',
            r'^\d+$',  # Just numbers
        ]
        text_lower = text.lower()
        for pattern in skip_patterns:
            if re.match(pattern, text_lower):
                return False
        return True
    
    @staticmethod
    def _extract_all_chunks(soup: BeautifulSoup) -> List[str]:
        """
        Extract all meaningful text chunks from the page.
        
        Chunks can be paragraphs, list items, headers, etc.
        """
        chunks = []
        
        # Remove unwanted elements
        for element in soup(['script', 'style', 'nav', 'footer', 'header', 
                            'aside', 'noscript', 'iframe', 'form']):
            element.decompose()
        
        # Find main content area
        main_content = (
            soup.find('main') or 
            soup.find('article') or 
            soup.find('div', class_=re.compile(r'content|article|post|body', re.I)) or
            soup.find('div', id=re.compile(r'content|article|post|body', re.I)) or
            soup.body
        )
        
        if not main_content:
            return chunks
        
        # Extract text from various elements
        for element in main_content.find_all(['p', 'li', 'h1', 'h2', 'h3', 'h4', 'td', 'th', 'dd', 'dt']):
            text = WebScraperService._clean_text(element.get_text())
            
            if len(text) >= MIN_CHUNK_LENGTH:
                # Truncate very long chunks
                if len(text) > MAX_CHUNK_LENGTH:
                    text = text[:MAX_CHUNK_LENGTH - 3] + "..."
                chunks.append(text)
        
        # Also extract code blocks (important for technical docs)
        for code in main_content.find_all(['pre', 'code']):
            text = WebScraperService._clean_text(code.get_text())
            if len(text) >= 20:  # Lower threshold for code
                if len(text) > MAX_CHUNK_LENGTH:
                    text = text[:MAX_CHUNK_LENGTH - 3] + "..."
                chunks.append(f"[Code] {text}")
        
        return chunks
    
    @staticmethod
    def _rank_chunks_bm25(chunks: List[str], query: str) -> List[Tuple[str, float]]:
        """
        Rank chunks by relevance to query using BM25.
        
        PERFORMANCE: Uses singleton _STEMMER_INSTANCE initialized at module load.
        DO NOT create new Stemmer instances here - it's slow (~100ms per instance).
        
        Args:
            chunks: List of text chunks
            query: Search query
            
        Returns:
            List of (chunk, score) tuples sorted by score descending
        """
        if not chunks or not query:
            return [(c, 0.0) for c in chunks]
        
        if not BM25_AVAILABLE:
            # Fallback: simple keyword matching
            return WebScraperService._rank_chunks_simple(chunks, query)
        
        try:
            # CRITICAL: Use singleton stemmer - DO NOT create new instance!
            # Creating a new Stemmer() is ~100ms, reusing singleton is <1ms
            stemmer = _STEMMER_INSTANCE
            corpus_tokens = bm25s.tokenize(chunks, stopwords="en", stemmer=stemmer)
            
            # Create and index
            retriever = bm25s.BM25()
            retriever.index(corpus_tokens)
            
            # Tokenize query
            query_tokens = bm25s.tokenize([query], stopwords="en", stemmer=stemmer)
            
            # Get all scores (we want to rank all chunks)
            k = min(len(chunks), MAX_CHUNKS_TO_RETURN * 2)
            results, scores = retriever.retrieve(query_tokens, k=k)
            
            # Build ranked list
            ranked = []
            for i in range(results.shape[1]):
                doc_idx = int(results[0, i])
                score = float(scores[0, i])
                if doc_idx < len(chunks) and score > BM25_MIN_SCORE:
                    ranked.append((chunks[doc_idx], score))
            
            return ranked
            
        except Exception as e:
            logger.warning(f"BM25 ranking failed, using simple matching: {e}")
            return WebScraperService._rank_chunks_simple(chunks, query)
    
    @staticmethod
    def _rank_chunks_simple(chunks: List[str], query: str) -> List[Tuple[str, float]]:
        """
        Simple fallback ranking based on keyword matching.
        """
        query_terms = set(query.lower().split())
        ranked = []
        
        for chunk in chunks:
            chunk_lower = chunk.lower()
            # Count matching terms
            matches = sum(1 for term in query_terms if term in chunk_lower)
            if matches > 0:
                score = matches / len(query_terms)
                ranked.append((chunk, score))
        
        ranked.sort(key=lambda x: x[1], reverse=True)
        return ranked
    
    @staticmethod
    def _extract_content(html: str, url: str, query: str = None) -> Dict[str, str]:
        """
        Extract and rank content from HTML using BM25.
        
        If query is provided, uses BM25 to find most relevant chunks.
        Otherwise falls back to extracting first paragraphs.
        
        Returns:
            Dict with 'meta_description', 'content', 'title', 'relevance_scores'
        """
        try:
            soup = BeautifulSoup(html, 'html.parser')
            
            # Extract title before removing elements
            title = ""
            if soup.title:
                title = WebScraperService._clean_text(soup.title.string or "")
            
            # Extract meta description
            meta_desc = ""
            meta_tag = soup.find('meta', attrs={'name': 'description'})
            if meta_tag and meta_tag.get('content'):
                meta_desc = WebScraperService._clean_text(meta_tag['content'])
            
            # Try og:description as fallback
            if not meta_desc:
                og_desc = soup.find('meta', attrs={'property': 'og:description'})
                if og_desc and og_desc.get('content'):
                    meta_desc = WebScraperService._clean_text(og_desc['content'])
            
            # Extract all chunks for BM25 ranking
            chunks = WebScraperService._extract_all_chunks(soup)
            
            if not chunks:
                return {
                    'title': title,
                    'meta_description': meta_desc[:300] if meta_desc else "",
                    'content': "",
                    'url': url,
                    'success': True,
                    'chunks_found': 0,
                    'chunks_returned': 0
                }
            
            # If query provided, rank chunks by relevance
            if query and BM25_AVAILABLE:
                ranked_chunks = WebScraperService._rank_chunks_bm25(chunks, query)
                
                # Take top relevant chunks
                top_chunks = ranked_chunks[:MAX_CHUNKS_TO_RETURN]
                
                if top_chunks:
                    # Format with relevance scores
                    content_parts = []
                    relevance_scores = []
                    for chunk, score in top_chunks:
                        content_parts.append(chunk)
                        relevance_scores.append(round(score, 3))
                    
                    content = "\n\n".join(content_parts)
                    
                    # Truncate if too long - increased from 2000 to 4000 for better LLM context
                    if len(content) > 4000:
                        content = content[:3997] + "..."
                    
                    return {
                        'title': title,
                        'meta_description': meta_desc[:300] if meta_desc else "",
                        'content': content,
                        'url': url,
                        'success': True,
                        'chunks_found': len(chunks),
                        'chunks_returned': len(top_chunks),
                        'relevance_scores': relevance_scores,
                        'bm25_ranked': True
                    }
            
            # Fallback: use first few meaningful paragraphs
            paragraphs = []
            for chunk in chunks[:5]:
                if WebScraperService._is_meaningful_paragraph(chunk):
                    paragraphs.append(chunk)
                    if len(paragraphs) >= 3:
                        break
            
            content = "\n\n".join(paragraphs)
            
            # Truncate if still too long - increased from 1500 to 3000
            if len(content) > 3000:
                content = content[:2997] + "..."
            
            return {
                'title': title,
                'meta_description': meta_desc[:300] if meta_desc else "",
                'content': content,
                'url': url,
                'success': True,
                'chunks_found': len(chunks),
                'chunks_returned': len(paragraphs),
                'bm25_ranked': False
            }
            
        except Exception as e:
            logger.error(f"Error extracting content from {url}: {e}")
            return {
                'title': '',
                'meta_description': '',
                'content': '',
                'url': url,
                'success': False,
                'error': str(e)
            }
    
    @staticmethod
    def _scrape_sync(url: str, query: str = None) -> Dict[str, str]:
        """
        Synchronous scraping function to run in ThreadPoolExecutor.
        
        Uses requests (sync) which is faster for small batches than aiohttp setup overhead.
        """
        try:
            headers = {'User-Agent': USER_AGENT}
            # SSL verification: disabled for corporate proxy, configurable via env var
            verify_ssl = os.getenv("DISABLE_SSL_VERIFY", "false").lower() != "true"
            response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT, verify=verify_ssl)
            
            if response.status_code != 200:
                logger.warning(f"Failed to fetch {url}: HTTP {response.status_code}")
                return {
                    'url': url,
                    'success': False,
                    'error': f"HTTP {response.status_code}"
                }
            
            return WebScraperService._extract_content(response.text, url, query)
            
        except requests.Timeout:
            logger.warning(f"Timeout scraping {url}")
            return {'url': url, 'success': False, 'error': 'Timeout'}
        except Exception as e:
            logger.error(f"Error scraping {url}: {e}")
            return {'url': url, 'success': False, 'error': str(e)}
    
    @staticmethod
    async def scrape_webpage(url: str, query: str = None) -> Dict[str, str]:
        """
        Scrape a single webpage and extract relevant content.
        
        Runs sync request in ThreadPoolExecutor for true parallelism.
        
        Args:
            url: URL to scrape
            query: Optional search query for BM25 ranking
            
        Returns:
            Dict with extracted content
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            _scraper_executor,
            WebScraperService._scrape_sync,
            url,
            query
        )
    
    @staticmethod
    async def scrape_multiple_webpages(urls: List[str], query: str = None) -> Dict[str, Dict[str, str]]:
        """
        Scrape multiple webpages in parallel using ThreadPoolExecutor.
        
        Uses sync requests + ThreadPoolExecutor for better performance than aiohttp
        for small batches (5-10 URLs).
        
        Args:
            urls: List of URLs to scrape
            query: Optional search query for BM25 ranking of content
            
        Returns:
            Dict mapping URL to extracted content
        """
        if not urls:
            return {}
        
        bm25_status = "with BM25 ranking" if query and BM25_AVAILABLE else "basic extraction"
        logger.info(f"🌐 Scraping {len(urls)} webpages in parallel ({bm25_status})")
        
        # Use ThreadPoolExecutor for true parallel I/O
        loop = asyncio.get_event_loop()
        
        # Submit all scraping tasks to thread pool
        futures = [
            loop.run_in_executor(_scraper_executor, WebScraperService._scrape_sync, url, query)
            for url in urls
        ]
        
        # Wait for all to complete
        results = await asyncio.gather(*futures, return_exceptions=True)
        
        # Build result dict
        scraped = {}
        for url, result in zip(urls, results):
            if isinstance(result, Exception):
                scraped[url] = {
                    'url': url,
                    'success': False,
                    'error': str(result)
                }
            else:
                scraped[url] = result
        
        successful = sum(1 for r in scraped.values() if r.get('success'))
        logger.info(f"✅ Successfully scraped {successful}/{len(urls)} webpages")
        
        return scraped
