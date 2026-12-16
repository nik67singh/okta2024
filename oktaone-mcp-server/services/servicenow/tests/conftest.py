"""
Prevent load_dotenv() from loading the project .env file during tests.
Without this, env vars set by monkeypatch can be silently overridden by
the .env file that load_config() reads at the start of every call.
"""
import pytest
from unittest.mock import patch


@pytest.fixture(autouse=True)
def no_dotenv():
    with patch("app.utils.config.load_dotenv"):
        yield
