"""Pytest plugin to apply nest_asyncio before pytest-asyncio starts.

This ensures nested event loops work with Python 3.14's stricter asyncio handling.
"""
import nest_asyncio
import asyncio
import sys

# Apply nest_asyncio as early as possible
nest_asyncio.apply()


def pytest_configure(config):
    """Ensure nest_asyncio is applied when pytest starts."""
    nest_asyncio.apply()


def pytest_sessionstart(session):
    """Apply nest_asyncio at session start."""
    nest_asyncio.apply()


def pytest_runtest_setup(item):
    """Apply nest_asyncio before each test runs."""
    nest_asyncio.apply()


def pytest_fixture_setup(fixturedef, request):
    """Apply nest_asyncio before each fixture setup."""
    nest_asyncio.apply()
