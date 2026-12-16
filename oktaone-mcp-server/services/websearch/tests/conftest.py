"""Pytest configuration and fixtures for WebSearch MCP Server tests."""

import sys
import os
import pytest

# Add app directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))


@pytest.fixture
def sample_search_results():
    """Sample search results for testing."""
    from utils import SearchResult
    return [
        SearchResult(
            title="Okta SSO Setup Guide",
            link="https://developer.okta.com/docs/guides/build-sso-integration/",
            snippet="Learn how to configure Single Sign-On with Okta.",
            position=1,
            query="okta sso"
        ),
        SearchResult(
            title="Auth0 Authentication Overview",
            link="https://auth0.com/docs/authenticate",
            snippet="Comprehensive guide to Auth0 authentication methods.",
            position=2,
            query="okta sso"
        ),
        SearchResult(
            title="SAML Configuration",
            link="https://developer.okta.com/docs/concepts/saml/",
            snippet="Configure SAML-based authentication with Okta.",
            position=3,
            query="okta sso"
        ),
    ]


@pytest.fixture
def sample_html_content():
    """Sample HTML content for web scraper testing."""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Okta Developer Documentation</title>
        <meta name="description" content="Learn how to integrate Okta authentication into your applications.">
    </head>
    <body>
        <nav>Skip to content | Home | Docs</nav>
        <header>Okta Developer</header>
        <main>
            <article>
                <h1>Getting Started with Okta</h1>
                <p>Okta provides secure identity management for your applications. This guide walks you through the basic setup process for integrating Okta into your app.</p>
                <p>First, create an Okta developer account and set up your application. Then configure the OAuth 2.0 settings to enable secure authentication.</p>
                <p>For more advanced configurations, refer to our SAML and OpenID Connect documentation.</p>
            </article>
        </main>
        <footer>Copyright 2024 Okta</footer>
    </body>
    </html>
    """


@pytest.fixture
def mock_google_response():
    """Mock Google Custom Search API response."""
    return {
        "items": [
            {
                "title": "Okta SSO Setup Guide",
                "link": "https://developer.okta.com/docs/guides/build-sso-integration/",
                "snippet": "Learn how to configure Single Sign-On with Okta."
            },
            {
                "title": "Auth0 Authentication Overview", 
                "link": "https://auth0.com/docs/authenticate",
                "snippet": "Comprehensive guide to Auth0 authentication methods."
            }
        ]
    }
