"""Client/traffic tagging on Studio API -> okta-one calls.

Contract (libs/python/observability client_context.py): every BFF-bound call carries
X-Okta-One-Client / X-Okta-One-Traffic.
"""
import eval_routes


def test_cookie_headers_default_to_studio_api_eval_runs():
    headers = eval_routes._bff_cookie_headers("sess-value")

    assert headers["X-Okta-One-Client"] == "studio-api"
    assert headers["X-Okta-One-Traffic"] == "eval_runs"
    assert headers["Cookie"] == "okta1_session=sess-value"


def test_cookie_headers_tagged_without_a_session():
    headers = eval_routes._bff_cookie_headers(None)

    assert headers["X-Okta-One-Client"] == "studio-api"
    assert headers["X-Okta-One-Traffic"] == "eval_runs"
    assert "Cookie" not in headers


def test_cookie_headers_accept_interactive_traffic_type():
    headers = eval_routes._bff_cookie_headers("sess-value", "organic_testers")

    assert headers["X-Okta-One-Client"] == "studio-api"
    assert headers["X-Okta-One-Traffic"] == "organic_testers"
