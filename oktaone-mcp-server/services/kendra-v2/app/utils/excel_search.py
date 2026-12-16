"""Intelligent Excel/CSV search service for Kendra MCP Server."""

import io
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Optional imports for Excel processing - will be checked at runtime
try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False
    logger.warning("pandas not available - Excel search will be limited")

# Optional import for BM25 ranking using bm25s (faster implementation)
try:
    import bm25s
    BM25_AVAILABLE = True
except ImportError:
    BM25_AVAILABLE = False
    logger.warning("bm25s not available - falling back to basic matching")

# Optional import for stemming (improves BM25 quality)
try:
    import Stemmer
    STEMMER_AVAILABLE = True
    # Create singleton stemmer instance to avoid repeated initialization
    _STEMMER_INSTANCE = Stemmer.Stemmer("english")
except ImportError:
    STEMMER_AVAILABLE = False
    _STEMMER_INSTANCE = None
    logger.info("PyStemmer not available - BM25 will work without stemming")


class ExcelSearchService:
    """
    Intelligent Excel/CSV search service using BM25 ranking.
    
    Instead of returning entire Excel files (expensive for LLM), this service:
    1. Parses Excel/CSV files with headers preserved
    2. Uses BM25 algorithm for relevance ranking
    3. Searches for relevant rows/cells based on the user query
    4. Returns only matching data + headers in a compact format
    5. Limits output to configurable max rows to control token usage
    
    Works with ANY Excel structure - no hardcoded patterns.
    """
    
    # Configuration constants
    DEFAULT_MAX_ROWS = 25  # Maximum rows to return per file
    DEFAULT_CONTEXT_ROWS = 2  # Extra rows around matches for context
    MIN_TERM_LENGTH = 2  # Minimum length for a search term
    
    # BM25 parameters (tuned for short document/row matching)
    BM25_K1 = 1.2  # Term frequency saturation parameter
    BM25_B = 0.75  # Length normalization parameter
    BM25_MIN_SCORE = 0.1  # Minimum score threshold to consider a match
    
    @staticmethod
    def parse_excel_content(
        content: bytes, 
        filename: str
    ) -> Tuple[Optional[List[str]], Optional[List[List[Any]]], Optional[str]]:
        """
        Parse Excel/CSV content into headers and rows.
        
        OPTIMIZED version:
        - Uses engine='openpyxl' for xlsx (faster than xlrd)
        - Avoids na_values processing overhead
        - Uses fillna instead of row-by-row cleaning
        
        Args:
            content: Raw file bytes
            filename: File name to determine format
            
        Returns:
            Tuple of (headers, rows, error_message)
        """
        if not PANDAS_AVAILABLE:
            return None, None, "pandas not available for Excel parsing"
        
        try:
            file_ext = filename.lower().split('.')[-1] if '.' in filename else ''
            
            # Create BytesIO stream from content
            buffer = io.BytesIO(content)
            
            # Parse based on file type - OPTIMIZED: avoid unnecessary dtype conversion initially
            if file_ext == 'csv':
                df = pd.read_csv(buffer, keep_default_na=True)
            elif file_ext in ('xlsx', 'xls'):
                # Use openpyxl engine for better performance with xlsx
                engine = 'openpyxl' if file_ext == 'xlsx' else None
                df = pd.read_excel(buffer, engine=engine, keep_default_na=True)
            else:
                return None, None, f"Unsupported file format: {file_ext}"
            
            # OPTIMIZED: Use vectorized operations for cleanup
            df = df.fillna('')  # Replace NaN with empty string vectorized
            df = df.astype(str)  # Convert all to string at once
            
            # Convert to headers and rows
            headers = [str(h) if h else f"Column_{i}" for i, h in enumerate(df.columns.tolist())]
            rows = df.values.tolist()
            
            logger.info(f"Parsed Excel file: {filename} - {len(headers)} columns, {len(rows)} rows")
            return headers, rows, None
            
        except Exception as e:
            logger.error(f"Error parsing Excel file {filename}: {e}")
            return None, None, str(e)
    
    # Pre-compiled regex patterns for performance
    _QUOTED_PATTERN = re.compile(r'"([^"]+)"')
    _WORD_PATTERN = re.compile(r'\b[a-zA-Z][a-zA-Z0-9]*\b')
    _NUMBER_PATTERN = re.compile(r'\$?[\d,]+(?:\.\d+)?')
    _DASH_SPLIT_PATTERN = re.compile(r'\s*[-–]\s*')
    
    # Stop words as a frozenset for O(1) lookup
    _STOP_WORDS = frozenset({
        'a', 'an', 'the', 'is', 'are', 'was', 'were', 'be', 'been',
        'for', 'of', 'in', 'to', 'and', 'or', 'with', 'from', 'by',
        'what', 'which', 'who', 'where', 'when', 'why', 'how',
        'can', 'could', 'will', 'would', 'should', 'may', 'might',
        'do', 'does', 'did', 'have', 'has', 'had',
        'this', 'that', 'these', 'those', 'it', 'its',
        'i', 'me', 'my', 'you', 'your', 'we', 'our', 'they', 'their',
        'available', 'include', 'included', 'support', 'supported'
    })
    
    @staticmethod
    def extract_search_terms(query: str) -> List[str]:
        """
        Extract meaningful search terms from the user query.
        
        OPTIMIZED version:
        - Pre-compiled regex patterns
        - Reduced phrase combination generation
        - Limit total terms extracted
        
        No hardcoded product names or patterns.
        """
        if not query or not query.strip():
            return []
        
        original_query = query.strip()
        query_lower = original_query.lower()
        
        terms = []
        
        # Step 1: Extract explicitly quoted phrases (highest priority)
        quoted = ExcelSearchService._QUOTED_PATTERN.findall(original_query)
        terms.extend([q.lower().strip() for q in quoted if len(q.strip()) >= 2])
        
        # Remove quoted parts for further processing
        working_query = ExcelSearchService._QUOTED_PATTERN.sub(' ', query_lower)
        
        # Step 2: Extract individual words 
        words = ExcelSearchService._WORD_PATTERN.findall(working_query)
        
        # OPTIMIZATION: Limit phrase combinations - only do 2-word phrases
        # Skip 3-word and higher to reduce processing time
        for i in range(len(words) - 1):
            phrase = f"{words[i]} {words[i+1]}"
            if len(phrase) >= 4:
                terms.append(phrase)
        
        # Step 3: Extract numbers (with various formats) - limit to first 5
        numbers = ExcelSearchService._NUMBER_PATTERN.findall(original_query)[:5]
        for num in numbers:
            normalized = num.replace('$', '').replace(',', '')
            if normalized and normalized not in ('.', ''):
                terms.append(normalized)
        
        # Step 4: Extract individual words (excluding stop words)
        for word in words:
            word_lower = word.lower()
            if word_lower not in ExcelSearchService._STOP_WORDS and len(word_lower) >= 2:
                terms.append(word_lower)
        
        # Step 5: Deduplicate - simpler approach without substring checking
        seen = set()
        unique_terms = []
        for term in terms:
            term_clean = term.strip().lower()
            if term_clean and term_clean not in seen:
                seen.add(term_clean)
                unique_terms.append(term_clean)
                # OPTIMIZATION: Limit total terms to prevent excessive matching
                if len(unique_terms) >= 20:
                    break
        
        return unique_terms
    
    @staticmethod
    def normalize_text_for_matching(text: str) -> str:
        """
        Normalize text for fuzzy matching.
        Handles variations in spacing, dashes, case, newlines.
        """
        if not text:
            return ""
        text = str(text).lower()
        # Normalize newlines, dashes, underscores to spaces - combined regex for speed
        text = re.sub(r'[\r\n\-–—_]+', ' ', text)
        # Normalize multiple spaces
        text = re.sub(r'\s+', ' ', text)
        return text.strip()
    
    # Pre-compiled pattern for normalization (faster than repeated re.sub)
    _NORMALIZE_PATTERN = re.compile(r'[\r\n\-–—_]+')
    _WHITESPACE_PATTERN = re.compile(r'\s+')
    
    @staticmethod
    def _fast_normalize(text: str) -> str:
        """Fast text normalization - inline version."""
        if not text:
            return ""
        text = str(text).lower()
        text = ExcelSearchService._NORMALIZE_PATTERN.sub(' ', text)
        text = ExcelSearchService._WHITESPACE_PATTERN.sub(' ', text)
        return text.strip()
    
    @staticmethod
    def text_matches_term(text: str, term: str) -> bool:
        """
        Check if text matches the search term, with fuzzy matching.
        
        OPTIMIZED version - simplified matching for speed.
        """
        if not text or not term:
            return False
        
        # Fast lowercase comparison first (most common case)
        text_lower = str(text).lower()
        term_lower = term.lower()
        
        # Simple substring match (covers most cases)
        if term_lower in text_lower:
            return True
        
        # Only do expensive normalization if simple match fails
        text_norm = ExcelSearchService._fast_normalize(text)
        term_norm = ExcelSearchService._fast_normalize(term)
        
        if not term_norm or not text_norm:
            return False
        
        # Check after normalization
        if term_norm in text_norm:
            return True
        
        return False
    
    @staticmethod
    def calculate_row_relevance(
        row: List[Any], 
        headers: List[str],
        search_terms: List[str]
    ) -> Tuple[float, List[str], List[int]]:
        """
        Calculate relevance score for a row based on search terms.
        
        Returns:
            Tuple of (score 0-1, list of matched terms, list of column indices with matches)
        """
        if not search_terms:
            return 0.0, [], []
        
        matched_terms = []
        matched_columns = set()
        
        # Check each cell in the row
        for col_idx, cell in enumerate(row):
            cell_text = str(cell) if cell else ""
            for term in search_terms:
                if ExcelSearchService.text_matches_term(cell_text, term):
                    if term not in matched_terms:
                        matched_terms.append(term)
                    matched_columns.add(col_idx)
        
        # Also check headers (for matrix-style tables where headers matter)
        for col_idx, header in enumerate(headers):
            header_text = str(header) if header else ""
            for term in search_terms:
                if ExcelSearchService.text_matches_term(header_text, term):
                    if term not in matched_terms:
                        matched_terms.append(term)
                    matched_columns.add(col_idx)
        
        if not matched_terms:
            return 0.0, [], []
        
        # Score based on proportion of terms matched
        score = len(matched_terms) / len(search_terms)
        
        # Boost for matching multiple terms
        if len(matched_terms) >= 2:
            score = min(1.0, score * 1.2)
        
        # Boost for matching longer/more specific terms
        avg_term_length = sum(len(t) for t in matched_terms) / len(matched_terms)
        if avg_term_length > 5:
            score = min(1.0, score * 1.1)
        
        return score, matched_terms, list(matched_columns)
    
    @staticmethod
    def tokenize_text(text: str) -> List[str]:
        """
        Tokenize text for BM25 scoring.
        Normalizes and splits text into tokens.
        """
        if not text:
            return []
        # Normalize and split on whitespace and common delimiters
        normalized = str(text).lower().strip()
        # Replace common delimiters with spaces
        for delimiter in [',', ';', ':', '-', '_', '/', '\\', '(', ')', '[', ']']:
            normalized = normalized.replace(delimiter, ' ')
        # Split and filter empty tokens
        tokens = [t.strip() for t in normalized.split() if t.strip()]
        return tokens
    
    @staticmethod
    def row_to_text(row: List[Any], headers: List[str] = None) -> str:
        """
        Convert a row to a single text string for BM25 indexing.
        Optionally includes headers as context.
        """
        parts = []
        for idx, cell in enumerate(row):
            cell_text = str(cell) if cell else ""
            if cell_text:
                # Optionally prefix with header for context
                if headers and idx < len(headers):
                    header = str(headers[idx]) if headers[idx] else ""
                    if header:
                        parts.append(f"{header} {cell_text}")
                    else:
                        parts.append(cell_text)
                else:
                    parts.append(cell_text)
        return " ".join(parts)
    
    @staticmethod
    def calculate_bm25_scores(
        rows: List[List[Any]],
        headers: List[str],
        query: str
    ) -> List[Tuple[int, float]]:
        """
        Calculate BM25 scores for all rows based on the query using bm25s library.
        
        OPTIMIZED version:
        - Uses pre-initialized singleton stemmer
        - Limits retrieval to top-k instead of all rows
        - Early exit for empty queries
        
        Args:
            rows: List of data rows
            headers: Column headers
            query: Search query
            
        Returns:
            List of (row_index, bm25_score) tuples sorted by score descending
        """
        if not rows or not query or not query.strip():
            return []
        
        # Early exit for very small datasets - just return all with score 0
        if len(rows) <= 3:
            return [(i, 0.5) for i in range(len(rows))]
        
        # Build corpus from rows (list of strings) - use list comprehension for speed
        corpus = [ExcelSearchService.row_to_text(row, headers) for row in rows]
        
        # Handle empty corpus
        if not corpus or all(len(t.strip()) == 0 for t in corpus):
            return [(i, 0.0) for i in range(len(rows))]
        
        # Use singleton stemmer (already initialized at module load)
        stemmer = _STEMMER_INSTANCE
        
        # Tokenize corpus using bm25s tokenizer with stopwords removal
        corpus_tokens = bm25s.tokenize(corpus, stopwords="en", stemmer=stemmer)
        
        # Create BM25 retriever and index the corpus
        retriever = bm25s.BM25()
        retriever.index(corpus_tokens)
        
        # Tokenize query
        query_tokens = bm25s.tokenize([query], stopwords="en", stemmer=stemmer)
        
        if query_tokens is None or len(query_tokens) == 0:
            return [(i, 0.0) for i in range(len(rows))]
        
        # Only retrieve top matches (not all rows) - this is much faster
        # For most use cases, we only need top 50-100 matches
        k = min(len(rows), 100)  # Limit to top 100 for speed
        
        # Retrieve documents with scores
        results, scores = retriever.retrieve(query_tokens, k=k)
        
        # Extract results for the single query (index 0)
        indexed_scores = []
        for i in range(results.shape[1]):
            doc_idx = int(results[0, i])
            score = float(scores[0, i])
            if score > 0:  # Only include positive scores
                indexed_scores.append((doc_idx, score))
        
        # Already sorted by score descending from retrieve()
        return indexed_scores
    
    @staticmethod
    def find_matching_columns(
        headers: List[str],
        search_terms: List[str]
    ) -> List[int]:
        """
        Find column indices where headers match search terms.
        Important for matrix-style tables.
        """
        matching_cols = []
        for col_idx, header in enumerate(headers):
            header_text = str(header) if header else ""
            for term in search_terms:
                if ExcelSearchService.text_matches_term(header_text, term):
                    if col_idx not in matching_cols:
                        matching_cols.append(col_idx)
                    break
        return matching_cols
    
    @staticmethod
    def search_excel(
        headers: List[str],
        rows: List[List[Any]],
        query: str,
        max_rows: int = None,
        include_context: bool = True,
        use_bm25: bool = True
    ) -> Dict[str, Any]:
        """
        Search Excel data for rows matching the query using BM25 ranking.
        
        Works with any Excel structure:
        - Flat tables (search rows)
        - Matrix tables (find intersection of matching row + column)
        - Mixed formats
        
        Uses BM25 (Best Matching 25) algorithm for intelligent ranking:
        - TF-IDF based scoring
        - Better handling of term frequency and document length
        - More accurate relevance ranking than simple substring matching
        
        Args:
            headers: Column headers
            rows: Data rows
            query: User's search query
            max_rows: Maximum rows to return
            include_context: Whether to include adjacent rows for context
            use_bm25: Whether to use BM25 ranking (default True)
            
        Returns:
            Dict with matched rows, headers, and metadata
        """
        if max_rows is None:
            max_rows = ExcelSearchService.DEFAULT_MAX_ROWS
        
        search_terms = ExcelSearchService.extract_search_terms(query)
        
        if not search_terms:
            logger.warning(f"No search terms extracted from query: {query}")
            # Return first few rows with all headers as sample
            return {
                'headers': headers,
                'rows': rows[:min(5, len(rows))],
                'total_rows_in_file': len(rows),
                'matched_rows': 0,
                'returned_rows': min(5, len(rows)),
                'search_terms': [],
                'search_mode': 'sample',
                'matching_columns': list(range(len(headers))),
                'message': 'No specific search terms found, returning sample rows'
            }
        
        # Find columns that match search terms (important for matrix tables)
        matching_header_cols = ExcelSearchService.find_matching_columns(headers, search_terms)
        
        # Score all rows using BM25 or fallback to term matching
        scored_rows = []
        all_matched_columns = set(matching_header_cols)
        
        if use_bm25 and rows and BM25_AVAILABLE:
            # Use BM25 for scoring - OPTIMIZED: only get top matches
            bm25_scores = ExcelSearchService.calculate_bm25_scores(rows, headers, query)
            
            # OPTIMIZATION: Only process top rows we need (max_rows + context buffer)
            # Avoid calling calculate_row_relevance for ALL rows - just top matches
            rows_to_process = min(len(bm25_scores), max_rows * 2)
            
            for idx, bm25_score in bm25_scores[:rows_to_process]:
                if bm25_score > 0:
                    row = rows[idx]
                    scored_rows.append({
                        'index': idx,
                        'row': row,
                        'score': bm25_score,
                        'matched_terms': search_terms,  # Assume all terms contributed to BM25 match
                        'matched_columns': matching_header_cols  # Use header matches for column selection
                    })
            
            # OPTIMIZATION: Only calculate matched columns for top few rows
            for scored_row in scored_rows[:10]:
                row = scored_row['row']
                for col_idx, cell in enumerate(row):
                    cell_text = str(cell) if cell else ""
                    for term in search_terms[:5]:  # Check first 5 terms only
                        if ExcelSearchService.text_matches_term(cell_text, term):
                            all_matched_columns.add(col_idx)
                            break
            
            # Already sorted by BM25 score (descending)
            search_mode = 'bm25_search'
        else:
            # Fallback to original term matching
            for idx, row in enumerate(rows):
                score, matched_terms, matched_cols = ExcelSearchService.calculate_row_relevance(
                    row, headers, search_terms
                )
                if score > 0:
                    scored_rows.append({
                        'index': idx,
                        'row': row,
                        'score': score,
                        'matched_terms': matched_terms,
                        'matched_columns': matched_cols
                    })
                    all_matched_columns.update(matched_cols)
            
            # Sort by score descending
            scored_rows.sort(key=lambda x: x['score'], reverse=True)
            search_mode = 'term_matching'
        
        # Take top matches
        top_matches = scored_rows[:max_rows]
        
        # Build result rows with optional context
        result_rows = []
        included_indices = set()
        
        for match in top_matches:
            idx = match['index']
            
            if include_context:
                context_range = range(
                    max(0, idx - ExcelSearchService.DEFAULT_CONTEXT_ROWS),
                    min(len(rows), idx + ExcelSearchService.DEFAULT_CONTEXT_ROWS + 1)
                )
                for context_idx in context_range:
                    if context_idx not in included_indices:
                        included_indices.add(context_idx)
                        result_rows.append({
                            'data': rows[context_idx],
                            'is_match': context_idx == idx,
                            'original_index': context_idx
                        })
            else:
                if idx not in included_indices:
                    included_indices.add(idx)
                    result_rows.append({
                        'data': match['row'],
                        'is_match': True,
                        'original_index': idx
                    })
        
        # Sort by original index
        result_rows.sort(key=lambda x: x['original_index'])
        
        # Limit total rows
        if len(result_rows) > max_rows:
            result_rows = result_rows[:max_rows]
        
        return {
            'headers': headers,
            'rows': [r['data'] for r in result_rows],
            'row_metadata': [{'is_match': r['is_match'], 'index': r['original_index']} for r in result_rows],
            'total_rows_in_file': len(rows),
            'matched_rows': len(scored_rows),
            'returned_rows': len(result_rows),
            'search_terms': search_terms,
            'search_mode': search_mode,
            'matching_columns': sorted(list(all_matched_columns)),
            'top_match_score': top_matches[0]['score'] if top_matches else 0
        }
    
    @staticmethod
    def format_for_llm(
        search_result: Dict[str, Any],
        filename: str,
        compact: bool = True
    ) -> str:
        """
        Format search results in a compact, LLM-friendly format.
        
        For matrix-style tables, includes the relevant columns.
        Always includes enough context for the LLM to understand the data structure.
        """
        headers = search_result.get('headers', [])
        rows = search_result.get('rows', [])
        
        if not rows:
            return f"[Excel: {filename}] No matching data found for: {search_result.get('search_terms', [])}"
        
        lines = []
        
        # Metadata header
        lines.append(f"[Excel: {filename}]")
        lines.append(f"Search: {search_result.get('search_terms', [])}")
        lines.append(f"Showing {search_result.get('returned_rows', len(rows))} of {search_result.get('total_rows_in_file', '?')} rows")
        lines.append("")
        
        if compact:
            # Use matching columns if available, otherwise identify important ones
            matching_cols = search_result.get('matching_columns', [])
            
            if matching_cols:
                display_cols = matching_cols
            else:
                display_cols = ExcelSearchService._identify_important_columns(
                    headers, rows, search_result.get('search_terms', [])
                )
            
            # Always include first column (usually identifier/name)
            if 0 not in display_cols:
                display_cols = [0] + display_cols
            
            # Sort and limit
            display_cols = sorted(set(display_cols))[:10]
            
            # Header row
            header_line = " | ".join(str(headers[i]) if i < len(headers) else '' for i in display_cols)
            lines.append(header_line)
            lines.append("-" * min(len(header_line), 100))
            
            # Data rows
            for row in rows:
                row_line = " | ".join(str(row[i]) if i < len(row) else '' for i in display_cols)
                lines.append(row_line)
        else:
            # Full format
            lines.append(" | ".join(str(h) for h in headers))
            lines.append("-" * 80)
            for row in rows:
                lines.append(" | ".join(str(cell) for cell in row))
        
        return "\n".join(lines)
    
    @staticmethod
    def _identify_important_columns(
        headers: List[str],
        rows: List[List[Any]],
        search_terms: List[str]
    ) -> List[int]:
        """
        Dynamically identify important columns based on data, not hardcoded patterns.
        """
        if not headers:
            return []
        
        column_scores = {i: 0 for i in range(len(headers))}
        
        # Score: Header matches search term
        for i, header in enumerate(headers):
            for term in search_terms:
                if ExcelSearchService.text_matches_term(str(header), term):
                    column_scores[i] += 10
                    break
        
        # Score: Data matches search term
        sample_rows = rows[:min(50, len(rows))]
        for i in range(len(headers)):
            matches = 0
            for row in sample_rows:
                if i < len(row):
                    for term in search_terms:
                        if ExcelSearchService.text_matches_term(str(row[i]), term):
                            matches += 1
                            break
            column_scores[i] += min(5, matches)
        
        # Score: First columns often important
        for i in range(min(2, len(headers))):
            column_scores[i] += 3
        
        # Get top scoring columns
        sorted_cols = sorted(column_scores.items(), key=lambda x: x[1], reverse=True)
        important = [idx for idx, score in sorted_cols if score > 0][:8]
        
        # Ensure we have at least a few columns
        if len(important) < 3:
            for i in range(min(5, len(headers))):
                if i not in important:
                    important.append(i)
        
        return sorted(important)
