"""Fixtures and test utilities for `rag` module tests."""

import uuid
from typing import Any, Dict
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.exc import MultipleResultsFound, NoResultFound


@pytest.fixture(autouse=True)
def mock_sync_ownership(monkeypatch):
    """Mock _sync_and_commit_ownership to succeed by default in tests.

    Automatically applied to all tests so ownership sync doesn't fail during testing.
    """
    async def mock_sync(*args, **kwargs):
        return True

    monkeypatch.setattr("rag.routes._sync_and_commit_ownership", AsyncMock(side_effect=mock_sync))
    return mock_sync


class MockQueryResult:
    """Mock result object from SQLAlchemy query execution."""
    
    def __init__(self, rows: list):
        self.rows = rows
    
    def all(self):
        return self.rows
    
    def scalar_one_or_none(self):
        """Return one row or None, mirroring SQLAlchemy's scalar_one_or_none."""
        if not self.rows:
            return None
        if len(self.rows) > 1:
            raise MultipleResultsFound("Multiple rows were found when one or none was required")
        row = self.rows[0]
        if isinstance(row, (tuple, list)):
            return row[0]
        return row

    def scalar_one(self):
        """Return exactly one scalar value, mirroring SQLAlchemy's scalar_one."""
        if len(self.rows) == 0:
            raise NoResultFound("No row was found when one was required")
        if len(self.rows) > 1:
            raise MultipleResultsFound("Multiple rows were found when exactly one was required")
        row = self.rows[0]
        if isinstance(row, (tuple, list)):
            return row[0]
        return row
    
    def scalars(self):
        """Return self to support .scalars().all() pattern."""
        return self


class MockRow:
    """Mock database row that supports both tuple unpacking and attribute access."""
    
    def __init__(self, *values, **attrs):
        self._values = values
        self._attrs = attrs
    
    def __iter__(self):
        """Support tuple unpacking for rows like (col_id, ds_array)."""
        return iter(self._values)
    
    def __getattr__(self, name):
        """Support attribute access for rows like row.collection_id."""
        if name.startswith('_'):
            return super().__getattribute__(name)
        return self._attrs.get(name)


class TestUsers:
    """Test user constants."""
    ALICE = "alice@example.com"
    BOB = "bob@example.com"
    CHARLIE = "charlie@example.com"
    ADMIN = "admin@example.com"
    
    ALL = [ALICE, BOB, CHARLIE]


class TestData:
    """Test data factories."""
    
    @staticmethod
    def data_source(**overrides) -> Dict[str, Any]:
        """Factory for valid data source payload.

        Note: owners in the request body sets co-owners at create time (creator is always
        included regardless). Later ownership changes go through /api/rbac grants or PATCH.
        """
        defaults = {
            "name": "Sales CRM",
            "description": "Sales customer records",
            "connector_id": "salesforce-prod",
            "connector_type": "salesforce",
            "connector_values": {"instance_url": "https://example.salesforce.com"},
            "pii_handling": "redact",
            "classification": "CONFIDENTIAL",
            "chunking_strategy": "sentence",
            "use_case": "sales_insights",
            "tags": ["sales", "crm"],
        }
        return {**defaults, **overrides}

    @staticmethod
    def collection(**overrides) -> Dict[str, Any]:
        """Factory for valid collection payload.

        Note: owners in the request body sets co-owners at create time (creator is always
        included regardless). Later ownership changes go through /api/rbac grants or PATCH.
        """
        defaults = {
            "name": "Q3 Sales Insights",
            "description": "Q3 sales analysis",
            "data_source_ids": [str(uuid.uuid4())],
            "tags": ["q3", "sales"],
        }
        return {**defaults, **overrides}


async def create_test_data_source(
    session_obj: Any = None,
    owner: str = TestUsers.ALICE,
    status: str = "draft",
    **kwargs: Any
) -> str:
    """Return test data source ID."""
    return str(uuid.uuid4())


async def create_test_collection(
    session_obj: Any = None,
    owner: str = TestUsers.ALICE,
    status: str = "draft",
    **kwargs: Any
) -> str:
    """Return test collection ID."""
    return str(uuid.uuid4())


# ─────────────────────────────────────────────────────────────────────────────
# RBAC Test Helpers
# ─────────────────────────────────────────────────────────────────────────────


def rbac_claims(sub: str = "00uBUILDER", email: str = None) -> dict:
    """Helper to create JWT claims for RBAC principal resolution."""
    if email is None:
        email = f"builder_{sub[-6:]}@okta.com"
    return {"sub": sub, "email": email}


def rbac_clear_cache():
    """Clear RBAC user cache between tests."""
    import middleware.rbac as rbac
    rbac._user_cache.clear()


# ─────────────────────────────────────────────────────────────────────────────
# Core Session Fixtures for Integration Tests
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def session():
    """Mock async database session."""
    session = MagicMock()
    session.execute = AsyncMock(return_value=MockQueryResult([]))
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.refresh = AsyncMock()
    session.flush = AsyncMock()
    return session


@pytest.fixture
def session_factory(session):
    """Session factory for async with statements."""
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=session)
    cm.__aexit__ = AsyncMock(return_value=False)
    factory = MagicMock(return_value=cm)
    return factory, session


# ─────────────────────────────────────────────────────────────────────────────
# FastAPI TestClient Fixtures for Routes Testing
# ─────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def mock_db_session():
    """Mock AsyncSession for route tests.
    
    Fresh instance for each test - allows configuring mock responses.
    Uses MagicMock with AsyncMock for async methods to properly
    work with TestClient and FastAPI dependency injection.
    """
    session = MagicMock()
    # Make session methods async-compatible
    session.execute = AsyncMock(return_value=MockQueryResult([]))
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.refresh = AsyncMock()
    session.flush = AsyncMock()
    session.delete = MagicMock()
    return session


@pytest.fixture
def auth_header():
    """Valid Authorization header (Bearer token)."""
    return f"Bearer test-token-{uuid.uuid4()}"


@pytest.fixture
def admin_auth_header():
    """Auth header for admin-group user."""
    return f"Bearer admin-token-{uuid.uuid4()}"


@pytest.fixture
def user_auth_header():
    """Auth header for non-admin user."""
    return f"Bearer user-token-{uuid.uuid4()}"


@pytest.fixture
def app(mock_db_session):
    """Create FastAPI test app with proper dependency overrides.

    Patches environment-dependent config values to ensure deterministic
    test behavior regardless of local/CI environment settings:
    - Patches _RAG_DB_AVAILABLE=True so routes don't return 503 if DB misconfigured
    - Exercises the unconditionally enforced Studio RBAC policy

    Uses dependency_overrides to inject mock database session.
    RBAC enforcement uses studio_role_assignment model, not Okta groups.
    Critical: patches must be active BEFORE routes are evaluated during dependency resolution.
    """
    # Patch environment-dependent config values BEFORE importing routes
    # _RAG_DB_AVAILABLE: Force True to prevent 503 errors if RAG_DATABASE_URL misconfigured
    # Without these patches, tests behave differently in CI/local with different env configs.
    # Must patch all locations: where it's defined AND where it's imported
    patcher_db_available = patch("rag.database._RAG_DB_AVAILABLE", True)
    patcher_db_available_routes = patch("rag.routes._RAG_DB_AVAILABLE", True)
    patcher_db_available_bindings = patch("rag.bindings._RAG_DB_AVAILABLE", True)

    patcher_db_available.start()
    patcher_db_available_routes.start()
    patcher_db_available_bindings.start()
    try:
        # Import routes AFTER patches are active
        from fastapi import FastAPI
        from rag.routes import router as rag_router, get_rag_db, _auth_dep
        from database import get_db
        from middleware.rbac import Principal

        test_app = FastAPI(title="Test RAG API")
        test_app.include_router(rag_router)

        # Override get_db and get_rag_db to return mock sessions
        async def _get_test_db():
            return mock_db_session

        async def _get_test_rag_db():
            return mock_db_session

        # Override _auth_dep to return a mock Principal for tests (strict=True requires valid Principal)
        async def _mock_auth_dep():
            return Principal(
                user_id=uuid.uuid4(),
                email="test@okta.com",
                is_super_admin=False,
                groups=[],
            )

        test_app.dependency_overrides[get_db] = _get_test_db
        test_app.dependency_overrides[get_rag_db] = _get_test_rag_db
        test_app.dependency_overrides[_auth_dep] = _mock_auth_dep

        yield test_app

    finally:
        # Cleanup overrides first
        try:
            test_app.dependency_overrides.clear()
        except Exception:
            pass

        # Cleanup patches last
        patcher_db_available.stop()
        patcher_db_available_routes.stop()
        patcher_db_available_bindings.stop()


@pytest.fixture
def client(app, mock_db_session):
    """TestClient for making HTTP requests to test app.

    Attaches mock_db_session so tests can configure expected database behavior.
    Note: _sync_and_commit_ownership is auto-mocked globally via the mock_sync_ownership fixture.
    """
    from fastapi.testclient import TestClient

    test_client = TestClient(app)
    test_client.mock_db = mock_db_session
    return test_client




# ─────────────────────────────────────────────────────────────────────────────
# Test Markers
# ─────────────────────────────────────────────────────────────────────────────

def pytest_configure(config):
    """Register custom test markers."""
    config.addinivalue_line(
        "markers", 
        "unit: Unit tests (single component, no DB)"
    )
    config.addinivalue_line(
        "markers", 
        "security: Security-related tests (permissions, access control)"
    )

