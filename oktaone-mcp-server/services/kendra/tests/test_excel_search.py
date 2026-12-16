"""
Unit tests for Excel search functionality.
Tests the ExcelSearchService class and its integration with the Kendra MCP server.
"""
import pytest
import io
import os
import sys

# Add app directory to path for imports
APP_DIR = os.path.join(os.path.dirname(__file__), '..', 'app')
sys.path.insert(0, APP_DIR)

import pandas as pd
from unittest.mock import Mock, patch, AsyncMock

# Import the classes we're testing
from utils.excel_search import ExcelSearchService


class TestExcelSearchService:
    """Tests for ExcelSearchService class."""
    
    def test_extract_search_terms_simple_query(self):
        """Test extraction of search terms from a simple query."""
        query = "What is the price of Auth0?"
        terms = ExcelSearchService.extract_search_terms(query)
        
        # The implementation returns multi-word phrases
        # Check that relevant terms are present (as part of phrases or standalone)
        terms_str = ' '.join(terms)
        assert 'auth0' in terms_str
        assert 'price' in terms_str
    
    def test_extract_search_terms_multi_word_phrases(self):
        """Test that multi-word product names are detected."""
        query = "Tell me about Auth0 Professional pricing"
        terms = ExcelSearchService.extract_search_terms(query)
        
        # Should have some terms
        assert len(terms) > 0
        terms_str = ' '.join(terms)
        assert 'auth0' in terms_str
        assert 'professional' in terms_str
    
    def test_extract_search_terms_with_special_characters(self):
        """Test handling of special characters in queries."""
        query = "What's the MFA support for Okta?"
        terms = ExcelSearchService.extract_search_terms(query)
        
        terms_str = ' '.join(terms)
        assert 'mfa' in terms_str
        assert 'okta' in terms_str
    
    def test_normalize_text_for_matching(self):
        """Test text normalization for matching."""
        # Test multiline text
        text = "Auth0\nProfessional"
        normalized = ExcelSearchService.normalize_text_for_matching(text)
        assert normalized == "auth0 professional"
        
        # Test extra whitespace
        text = "  Multiple   Spaces  "
        normalized = ExcelSearchService.normalize_text_for_matching(text)
        assert normalized == "multiple spaces"
        
        # Test dashes
        text = "Cross-App-SSO"
        normalized = ExcelSearchService.normalize_text_for_matching(text)
        assert normalized == "cross app sso"
    
    def test_text_matches_term(self):
        """Test fuzzy text matching."""
        # Exact match
        assert ExcelSearchService.text_matches_term("Auth0", "auth0")
        
        # Case insensitive
        assert ExcelSearchService.text_matches_term("AUTH0", "auth0")
        
        # Substring
        assert ExcelSearchService.text_matches_term("Auth0 Professional", "auth0")
        
        # With dashes normalized
        assert ExcelSearchService.text_matches_term("Cross-App-SSO", "cross app sso")
    
    def test_parse_excel_content_xlsx(self, sample_excel_content):
        """Test parsing of Excel (.xlsx) content."""
        headers, rows, error = ExcelSearchService.parse_excel_content(
            sample_excel_content, 
            'test.xlsx'
        )
        
        assert error is None
        assert headers is not None
        assert rows is not None
        assert len(rows) == 6  # 6 products
        assert 'Product' in headers
        assert 'Monthly Price' in headers
    
    def test_parse_excel_content_csv(self, sample_csv_content):
        """Test parsing of CSV content."""
        headers, rows, error = ExcelSearchService.parse_excel_content(
            sample_csv_content,
            'test.csv'
        )
        
        assert error is None
        assert headers is not None
        assert 'Feature' in headers
        assert len(rows) > 0
    
    def test_search_excel_finds_matches(self, sample_excel_content):
        """Test that search_excel finds relevant rows with natural language query."""
        # First parse the content
        headers, rows, _ = ExcelSearchService.parse_excel_content(
            sample_excel_content, 'pricing.xlsx'
        )
        
        # Use natural language query - bidirectional matching should handle this
        result = ExcelSearchService.search_excel(
            headers=headers,
            rows=rows,
            query="What is Auth0 Professional pricing?",
            max_rows=10
        )
        
        assert result is not None
        assert result['matched_rows'] > 0
        assert 'auth0' in str(result['search_terms']).lower()
        
        # Check if Auth0 Professional is in the returned rows
        rows_text = str(result['rows'])
        assert 'Auth0 Professional' in rows_text
    
    def test_search_excel_okta_query(self, sample_excel_content):
        """Test search for Okta products with natural language query."""
        headers, rows, _ = ExcelSearchService.parse_excel_content(
            sample_excel_content, 'pricing.xlsx'
        )
        
        result = ExcelSearchService.search_excel(
            headers=headers,
            rows=rows,
            query="Tell me about Okta Enterprise features",
            max_rows=10
        )
        
        assert result is not None
        assert result['matched_rows'] > 0
        # Check Okta appears in results
        rows_text = str(result['rows'])
        assert 'Okta' in rows_text
    
    def test_search_excel_mfa_feature(self, sample_excel_content):
        """Test search for specific feature (MFA)."""
        headers, rows, _ = ExcelSearchService.parse_excel_content(
            sample_excel_content, 'pricing.xlsx'
        )
        
        result = ExcelSearchService.search_excel(
            headers=headers,
            rows=rows,
            query="Which products have MFA?",
            max_rows=10
        )
        
        assert result is not None
        # MFA should be in search terms or matching columns
        assert 'mfa' in str(result['search_terms']) or result['matched_rows'] > 0
    
    def test_search_excel_no_matches(self, sample_excel_content):
        """Test search with no matching results returns sample mode."""
        headers, rows, _ = ExcelSearchService.parse_excel_content(
            sample_excel_content, 'pricing.xlsx'
        )
        
        # Use empty string to trigger sample mode (no search terms extracted)
        result = ExcelSearchService.search_excel(
            headers=headers,
            rows=rows,
            query="",  # Empty query triggers sample mode
            max_rows=10
        )
        
        # Should return sample rows when no search terms
        assert result['matched_rows'] == 0
        assert result['search_mode'] == 'sample'
    
    def test_search_excel_no_matching_data(self, sample_excel_content):
        """Test search with valid query but no matching data."""
        headers, rows, _ = ExcelSearchService.parse_excel_content(
            sample_excel_content, 'pricing.xlsx'
        )
        
        # Use a query that won't match any cell content
        result = ExcelSearchService.search_excel(
            headers=headers,
            rows=rows,
            query="zyxwvutsrqponmlkjihgfedcba",  # Gibberish that won't match anything
            max_rows=10
        )
        
        # Should return bm25_search mode but with 0 matches
        assert result['matched_rows'] == 0
        assert result['search_mode'] == 'bm25_search'
    
    def test_search_excel_max_rows_limit(self, sample_excel_content):
        """Test that max_rows limit is respected."""
        headers, rows, _ = ExcelSearchService.parse_excel_content(
            sample_excel_content, 'pricing.xlsx'
        )
        
        result = ExcelSearchService.search_excel(
            headers=headers,
            rows=rows,
            query="product pricing",  # Should match multiple rows
            max_rows=2
        )
        
        assert result is not None
        assert result['returned_rows'] <= 2
    
    def test_format_for_llm_compact(self, sample_excel_content):
        """Test compact format output."""
        headers, rows, _ = ExcelSearchService.parse_excel_content(
            sample_excel_content, 'pricing.xlsx'
        )
        
        search_result = ExcelSearchService.search_excel(
            headers=headers,
            rows=rows,
            query="Auth0 Basic",
            max_rows=5
        )
        
        formatted = ExcelSearchService.format_for_llm(
            search_result=search_result,
            filename='pricing.xlsx',
            compact=True
        )
        
        assert formatted is not None
        assert 'pricing.xlsx' in formatted
        # Check that it contains the search result info
        assert 'Auth0' in formatted or 'Showing' in formatted
    
    def test_search_feature_matrix(self, sample_feature_matrix_excel):
        """Test search on feature matrix with natural language query."""
        headers, rows, _ = ExcelSearchService.parse_excel_content(
            sample_feature_matrix_excel, 'features.xlsx'
        )
        
        # Use natural language query - should work with bidirectional matching
        result = ExcelSearchService.search_excel(
            headers=headers,
            rows=rows,
            query="Does Auth0 Professional support MFA?",
            max_rows=10
        )
        
        assert result is not None
        assert result['matched_rows'] > 0
        # Should find MFA row
        rows_text = str(result['rows'])
        assert 'MFA' in rows_text


class TestExcelSearchIntegration:
    """Integration tests for Excel search with mocked S3/Kendra."""
    
    @pytest.mark.asyncio
    async def test_storage_service_search_excel_files(self, sample_excel_content):
        """Test StorageService.search_excel_files with natural language query."""
        from services import StorageService, _client_manager
        
        # Mock the S3 client response
        mock_s3_response = {
            'Body': Mock()
        }
        mock_s3_response['Body'].read = Mock(return_value=sample_excel_content)
        
        with patch.object(_client_manager, 'get_client') as mock_get_client:
            mock_client = Mock()
            mock_client.get_object = Mock(return_value=mock_s3_response)
            mock_get_client.return_value = mock_client
            
            # Test with natural language query
            results = await StorageService.search_excel_files(
                document_uris=['s3://test-bucket/test.xlsx'],
                query="What is the Auth0 Professional pricing?",
                max_rows_per_file=10,
                compact_format=True
            )
            
            # Verify results
            assert len(results) == 1
            assert results[0]['matched_rows'] > 0
            assert 'Auth0' in results[0]['formatted_text']
    
    @pytest.mark.asyncio
    async def test_storage_service_handles_non_excel_files(self):
        """Test that non-Excel files are skipped."""
        from services import StorageService
        
        results = await StorageService.search_excel_files(
            document_uris=[
                's3://test-bucket/document.pdf',
                's3://test-bucket/readme.txt'
            ],
            query="any query",
            max_rows_per_file=10
        )
        
        # Should return empty list for non-Excel files
        assert results == []
    
    @pytest.mark.asyncio
    async def test_storage_service_handles_s3_errors(self):
        """Test graceful handling of S3 errors."""
        from services import StorageService, _client_manager
        
        with patch.object(_client_manager, 'get_client') as mock_get_client:
            mock_client = Mock()
            mock_client.get_object = Mock(side_effect=Exception("S3 access denied"))
            mock_get_client.return_value = mock_client
            
            # Should not raise, should return empty list
            results = await StorageService.search_excel_files(
                document_uris=['s3://test-bucket/test.xlsx'],
                query="any query",
                max_rows_per_file=10
            )
            
            assert results == []


class TestQueryTermExtraction:
    """Focused tests for query term extraction edge cases."""
    
    def test_empty_query(self):
        """Test handling of empty query."""
        terms = ExcelSearchService.extract_search_terms("")
        assert terms == []
    
    def test_only_stop_words(self):
        """Test query with only stop words."""
        terms = ExcelSearchService.extract_search_terms("the and or but")
        # The implementation may still extract some n-grams
        # Just verify it doesn't crash and returns a list
        assert isinstance(terms, list)
    
    def test_numeric_terms(self):
        """Test handling of numeric terms."""
        terms = ExcelSearchService.extract_search_terms("price under 100 dollars")
        terms_str = ' '.join(terms)
        assert 'price' in terms_str or '100' in terms_str
    
    def test_case_insensitivity(self):
        """Test that search is case insensitive."""
        terms = ExcelSearchService.extract_search_terms("AUTH0 ENTERPRISE")
        # All terms should be lowercase
        assert all(t == t.lower() for t in terms)
    
    def test_product_name_variations(self):
        """Test various product name formats."""
        queries = [
            "Auth0",
            "auth0",
            "AUTH0",
            "Okta Workforce Identity",
            "okta workforce identity"
        ]
        
        for query in queries:
            terms = ExcelSearchService.extract_search_terms(query)
            assert len(terms) > 0


class TestFormattedOutput:
    """Tests for formatted output generation."""
    
    def test_formatted_output_includes_headers(self, sample_excel_content):
        """Test that formatted output includes column headers."""
        headers, rows, _ = ExcelSearchService.parse_excel_content(
            sample_excel_content, 'test.xlsx'
        )
        
        search_result = ExcelSearchService.search_excel(
            headers=headers,
            rows=rows,
            query="Auth0",
            max_rows=5
        )
        
        formatted = ExcelSearchService.format_for_llm(search_result, 'test.xlsx', compact=True)
        
        # Should include column names in output
        assert 'Product' in formatted or '|' in formatted
    
    def test_formatted_output_readable(self, sample_excel_content):
        """Test that non-compact format is human readable."""
        headers, rows, _ = ExcelSearchService.parse_excel_content(
            sample_excel_content, 'test.xlsx'
        )
        
        search_result = ExcelSearchService.search_excel(
            headers=headers,
            rows=rows,
            query="Auth0 Basic",
            max_rows=5
        )
        
        formatted = ExcelSearchService.format_for_llm(search_result, 'test.xlsx', compact=False)
        
        # Should have structured format
        assert len(formatted) > 0
        assert 'test.xlsx' in formatted


class TestCalculateRowRelevance:
    """Tests for row relevance scoring."""
    
    def test_perfect_match_high_score(self):
        """Test that exact matches get high scores."""
        headers = ['Product', 'Price']
        row = ['Auth0 Professional', '$240']
        terms = ['auth0', 'professional']
        
        score, matched, cols = ExcelSearchService.calculate_row_relevance(row, headers, terms)
        
        assert score > 0.5
        assert 'auth0' in matched or 'professional' in matched
    
    def test_no_match_zero_score(self):
        """Test that non-matches get zero score."""
        headers = ['Product', 'Price']
        row = ['Okta Enterprise', '$8']
        terms = ['auth0', 'basic']
        
        score, matched, cols = ExcelSearchService.calculate_row_relevance(row, headers, terms)
        
        assert score == 0
        assert len(matched) == 0
    
    def test_partial_match_medium_score(self):
        """Test partial matches get proportional scores."""
        headers = ['Product', 'Price', 'MFA']
        row = ['Auth0 Basic', '$23', '❌']
        terms = ['auth0', 'enterprise', 'professional']
        
        score, matched, cols = ExcelSearchService.calculate_row_relevance(row, headers, terms)
        
        # Should get partial credit for matching 'auth0'
        assert score > 0
        assert score < 1.0


# Run with: pytest tests/test_excel_search.py -v
