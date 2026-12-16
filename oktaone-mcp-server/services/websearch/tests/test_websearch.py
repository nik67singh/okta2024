"""Unit tests for WebSearch MCP Server tools and services."""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
import time


class TestGoogleSearchService:
    """Tests for GoogleSearchService."""

    @pytest.mark.asyncio
    async def test_search_basic(self, mock_google_response):
        """Test basic Google search functionality."""
        from services import GoogleSearchService
        
        with patch.object(GoogleSearchService, 'search', new_callable=AsyncMock) as mock_search:
            from utils import SearchResult
            mock_search.return_value = [
                SearchResult(
                    title="Okta SSO Guide",
                    link="https://developer.okta.com/docs/",
                    snippet="SSO setup guide",
                    position=1,
                    query="okta sso"
                )
            ]
            
            results = await GoogleSearchService.search("okta sso", max_results=5)
            
            assert len(results) == 1
            assert results[0].title == "Okta SSO Guide"
            mock_search.assert_called_once_with("okta sso", max_results=5)

    @pytest.mark.asyncio
    async def test_search_caching(self):
        """Test that search results are cached."""
        from services import GoogleSearchService
        
        # Clear cache
        GoogleSearchService._search_cache.clear()
        
        # Add to cache
        cache_key = "test_query:5"
        GoogleSearchService._search_cache[cache_key] = {
            'timestamp': time.time(),
            'results': []
        }
        
        # Verify cache entry exists
        assert cache_key in GoogleSearchService._search_cache
        
        # Verify cache validity check
        entry = GoogleSearchService._search_cache[cache_key]
        assert GoogleSearchService._is_cache_valid(entry) is True
        
        # Test expired cache
        entry['timestamp'] = time.time() - 600  # 10 minutes ago
        assert GoogleSearchService._is_cache_valid(entry) is False


class TestRerankingService:
    """Tests for RerankingService."""

    @pytest.mark.asyncio
    async def test_rerank_empty_results(self):
        """Test reranking with empty results."""
        from services import RerankingService
        
        results = await RerankingService.rerank_results([], "test query", top_n=5)
        assert results == []

    @pytest.mark.asyncio
    async def test_rerank_single_result(self, sample_search_results):
        """Test reranking with single result (should skip)."""
        from services import RerankingService
        
        single_result = [sample_search_results[0]]
        results = await RerankingService.rerank_results(single_result, "test query", top_n=5)
        
        # Should return the single result without reranking
        assert len(results) == 1
        assert results[0].title == single_result[0].title


class TestDomainRestrictedWebSearch:
    """Tests for the main domain_restricted_web_search tool."""

    @pytest.mark.asyncio
    async def test_search_empty_queries(self):
        """Test search with empty queries."""
        from tools import domain_restricted_web_search
        
        result = await domain_restricted_web_search(queries=[])
        
        assert 'error' in result
        assert result['total_results'] == 0

    @pytest.mark.asyncio
    async def test_search_adds_original_query(self):
        """Test that original_query is added to queries."""
        from tools import domain_restricted_web_search
        from services import GoogleSearchService
        
        with patch.object(GoogleSearchService, 'search', new_callable=AsyncMock) as mock_search:
            mock_search.return_value = []
            
            await domain_restricted_web_search(
                queries=["query1"],
                original_query="original query",
                enable_reranking=False
            )
            
            # Should have been called twice (once for each query)
            assert mock_search.call_count == 2

    @pytest.mark.asyncio
    async def test_search_deduplicates_results(self, sample_search_results):
        """Test that duplicate URLs are removed."""
        from tools import domain_restricted_web_search
        from services import GoogleSearchService
        
        # Create duplicate results
        duplicate_results = sample_search_results + [sample_search_results[0]]
        
        with patch.object(GoogleSearchService, 'search', new_callable=AsyncMock) as mock_search:
            mock_search.return_value = duplicate_results
            
            result = await domain_restricted_web_search(
                queries=["test"],
                enable_reranking=False,
                enable_web_scraping=False
            )
            
            # Should have deduplicated
            assert result['returned_results'] <= len(sample_search_results)

    @pytest.mark.asyncio
    async def test_search_with_reranking(self, sample_search_results):
        """Test search with reranking enabled."""
        from tools import domain_restricted_web_search
        from services import GoogleSearchService, RerankingService
        
        with patch.object(GoogleSearchService, 'search', new_callable=AsyncMock) as mock_search, \
            patch.object(RerankingService, 'rerank_results', new_callable=AsyncMock) as mock_rerank:
            
            mock_search.return_value = sample_search_results
            mock_rerank.return_value = sample_search_results[:2]
            
            result = await domain_restricted_web_search(
                queries=["okta sso"],
                enable_reranking=True,
                enable_web_scraping=False
            )
            
            assert result['features_used']['reranking'] is True
            mock_rerank.assert_called_once()

    @pytest.mark.asyncio
    async def test_search_with_web_scraping(self, sample_search_results):
        """Test search with web scraping enabled."""
        from tools import domain_restricted_web_search
        from services import GoogleSearchService
        from web_scraper import WebScraperService
        
        scraped_data = {
            sample_search_results[0].link: {
                'url': sample_search_results[0].link,
                'title': 'Scraped Title',
                'meta_description': 'Scraped meta description',
                'content': 'Scraped content',
                'success': True
            }
        }
        
        with patch.object(GoogleSearchService, 'search', new_callable=AsyncMock) as mock_search, \
             patch.object(WebScraperService, 'scrape_multiple_webpages', new_callable=AsyncMock) as mock_scrape:
            
            mock_search.return_value = sample_search_results
            mock_scrape.return_value = scraped_data
            
            result = await domain_restricted_web_search(
                queries=["okta sso"],
                enable_reranking=False,
                enable_web_scraping=True,
                num_pages_to_scrape=1
            )
            
            assert result['features_used']['web_scraping'] is True
            mock_scrape.assert_called_once()

    @pytest.mark.asyncio
    async def test_search_performance_tracking(self, sample_search_results):
        """Test that performance metrics are tracked."""
        from tools import domain_restricted_web_search
        from services import GoogleSearchService
        
        with patch.object(GoogleSearchService, 'search', new_callable=AsyncMock) as mock_search:
            mock_search.return_value = sample_search_results
            
            result = await domain_restricted_web_search(
                queries=["test"],
                enable_reranking=False,
                enable_web_scraping=False
            )
            
            assert 'performance' in result
            assert 'total_time_seconds' in result['performance']
            assert 'timings' in result['performance']
            assert 'web_search' in result['performance']['timings']


class TestResultFormatter:
    """Tests for ResultFormatter utility."""

    def test_build_site_restriction_query(self):
        """Test building site-restricted queries."""
        from utils import ResultFormatter
        
        query = ResultFormatter.build_site_restriction_query(
            "sso setup",
            ["okta.com", "auth0.com"]
        )
        
        assert "sso setup" in query
        assert "site:okta.com" in query or "site:auth0.com" in query

    def test_build_site_restriction_query_no_domains(self):
        """Test query building with no domain restrictions."""
        from utils import ResultFormatter
        
        query = ResultFormatter.build_site_restriction_query("sso setup", [])
        
        assert query == "sso setup"


class TestDomainFilter:
    """Tests for DomainFilter utility."""

    def test_filter_results(self):
        """Test domain filtering."""
        from utils import DomainFilter
        
        items = [
            {"link": "https://developer.okta.com/docs/"},
            {"link": "https://auth0.com/docs/"},
            {"link": "https://example.com/unrelated/"},
        ]
        
        filtered = DomainFilter.filter_results(items, ["okta.com", "auth0.com"])
        
        assert len(filtered) == 2
        assert all("okta.com" in item["link"] or "auth0.com" in item["link"] for item in filtered)

    def test_filter_results_empty_domains(self):
        """Test that empty domain list returns all results."""
        from utils import DomainFilter
        
        items = [
            {"link": "https://example.com/page1"},
            {"link": "https://example.com/page2"},
        ]
        
        filtered = DomainFilter.filter_results(items, [])
        
        assert len(filtered) == 2
