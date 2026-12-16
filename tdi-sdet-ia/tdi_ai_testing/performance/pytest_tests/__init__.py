"""
Pytest-Based Performance Tests

This package contains pytest-compatible performance test suites that can be run
using pytest fixtures and can be integrated into CI/CD pipelines.

Available tests:
- load_concurrent_endpoint.py - Concurrent load test for deployed endpoint using langgraph_sdk
- load_rampup_endpoint.py - Ramp-up load test with gradual scaling
- load_sequential_endpoint.py - Sequential load test for deployed endpoint
- load_sustained_endpoint.py - Sustained load test for deployed endpoint
- test_sustained_load.py - Pytest-based sustained load test (1-minute minimal)
- thread_conversation.py - Test thread creation and single question via langgraph_sdk
"""
