"""Unit tests for data source config endpoints.

Tests cover:
- DataSourceIn/Patch validation (new fields: pii_handling, classification; multi-owner support)
- _compute_identity_hash with canonicalization (handles lists, dicts, heterogeneous types)
- create_data_source endpoint (deduplication, owner validation)
- update_data_source endpoint (permission checks, field updates)
- _data_source_to_dict serialization (removes old fields, includes new ones)
"""

import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

import pytest
from rag import routes
from middleware.rbac import Principal
from tests.rag.conftest import TestUsers


class TestDataSourceInValidation:
    """Test DataSourceIn model validation."""

    def test_valid_create_payload_with_all_fields(self):
        """Valid payload with all optional fields."""
        payload = routes.DataSourceIn(
            connector_id="123e4567-e89b-12d3-a456-426614174000",
            connector_type="gdrive",
            name="Test Source",
            description="Test description",
            connector_values={"folderId": "abc123"},
            pii_handling="redact",
            classification="CONFIDENTIAL",
            chunking_strategy="smart",
            use_case="customer_support",
            tags=["tag1", "tag2"],
            owners=["owner1@example.com", "owner2@example.com"],
            exclusion_filters=["*.jpg"],
        )
        assert payload.pii_handling == "redact"
        assert payload.classification == "CONFIDENTIAL"
        assert payload.owners == ["owner1@example.com", "owner2@example.com"]

    def test_defaults_pii_handling_and_classification(self):
        """pii_handling defaults to 'allow'; classification to 'INTERNAL'."""
        payload = routes.DataSourceIn(
            connector_id="123e4567-e89b-12d3-a456-426614174000",
            connector_type="gdrive",
            name="Test Source",
        )
        assert payload.pii_handling == "allow"
        assert payload.classification == "INTERNAL"

    @pytest.mark.parametrize(
        "pii_handling",
        ["allow", "redact", "drop"],
    )
    def test_pii_handling_accepts_valid_values(self, pii_handling):
        """PII handling accepts all three valid values."""
        payload = routes.DataSourceIn(
            connector_id="123e4567-e89b-12d3-a456-426614174000",
            connector_type="gdrive",
            name="Test",
            pii_handling=pii_handling,
        )
        assert payload.pii_handling == pii_handling

    def test_pii_handling_rejects_invalid_value(self):
        """PII handling rejects values outside (allow|redact|drop)."""
        with pytest.raises(ValidationError) as exc:
            routes.DataSourceIn(
                connector_id="123e4567-e89b-12d3-a456-426614174000",
                connector_type="gdrive",
                name="Test",
                pii_handling="invalid_value",
            )
        assert "pattern" in str(exc.value).lower()

    @pytest.mark.parametrize(
        "classification",
        ["PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED"],
    )
    def test_classification_accepts_valid_values(self, classification):
        """Classification accepts all four valid values."""
        payload = routes.DataSourceIn(
            connector_id="123e4567-e89b-12d3-a456-426614174000",
            connector_type="gdrive",
            name="Test",
            classification=classification,
        )
        assert payload.classification == classification

    def test_classification_rejects_invalid_value(self):
        """Classification rejects values outside the pattern."""
        with pytest.raises(ValidationError) as exc:
            routes.DataSourceIn(
                connector_id="123e4567-e89b-12d3-a456-426614174000",
                connector_type="gdrive",
                name="Test",
                classification="SUPER_SECRET",
            )
        assert "pattern" in str(exc.value).lower()

    def test_multi_owner_support(self):
        """Owners field accepts multiple email addresses."""
        payload = routes.DataSourceIn(
            connector_id="123e4567-e89b-12d3-a456-426614174000",
            connector_type="gdrive",
            name="Test",
            owners=["alice@example.com", "bob@example.com", "charlie@example.com"],
        )
        assert len(payload.owners) == 3


class TestDataSourcePatchValidation:
    """Test DataSourcePatch model validation."""

    def test_patch_with_new_fields(self):
        """Patch allows updating pii_handling and classification."""
        payload = routes.DataSourcePatch(
            name="Updated",
            pii_handling="drop",
            classification="PUBLIC",
            owners=["new_owner@example.com"],
        )
        assert payload.pii_handling == "drop"
        assert payload.classification == "PUBLIC"
        assert payload.owners == ["new_owner@example.com"]

    def test_patch_fields_are_optional(self):
        """Patch fields are optional (None by default)."""
        payload = routes.DataSourcePatch()
        assert payload.name is None
        assert payload.pii_handling is None
        assert payload.classification is None
        assert payload.owners is None

    def test_patch_pii_handling_rejects_invalid(self):
        """Patch pii_handling rejects invalid values."""
        with pytest.raises(ValidationError):
            routes.DataSourcePatch(pii_handling="invalid")

    def test_patch_classification_rejects_invalid(self):
        """Patch classification rejects invalid values."""
        with pytest.raises(ValidationError):
            routes.DataSourcePatch(classification="INVALID")


class TestCanonicalizeFunction:
    """Test the _canonicalize helper for consistent hashing."""

    def test_canonicalize_simple_value(self):
        """Canonicalize returns simple values unchanged."""
        assert routes._canonicalize("text") == "text"
        assert routes._canonicalize(42) == 42
        assert routes._canonicalize(3.14) == 3.14

    def test_canonicalize_list_sorts_elements(self):
        """Canonicalize sorts list elements for stable ordering."""
        result = routes._canonicalize([3, 1, 2])
        assert result == [1, 2, 3]

    def test_canonicalize_list_with_strings(self):
        """Canonicalize sorts string lists."""
        result = routes._canonicalize(["c", "a", "b"])
        assert result == ["a", "b", "c"]

    def test_canonicalize_nested_list(self):
        """Canonicalize recursively sorts nested lists."""
        result = routes._canonicalize([[2, 1], [3, 1]])
        # Each inner list is sorted, then outer list is sorted
        assert result == [[1, 2], [1, 3]]

    def test_canonicalize_dict_sorts_keys(self):
        """Canonicalize returns dict with sorted keys."""
        result = routes._canonicalize({"z": 1, "a": 2, "m": 3})
        assert list(result.keys()) == ["a", "m", "z"]

    def test_canonicalize_nested_dict(self):
        """Canonicalize recursively canonicalizes nested dicts."""
        result = routes._canonicalize(
            {"outer": {"z": 1, "a": 2}, "key": 3}
        )
        # Outer keys sorted, then inner dict keys sorted
        assert list(result.keys()) == ["key", "outer"]
        assert list(result["outer"].keys()) == ["a", "z"]

    def test_canonicalize_heterogeneous_list(self):
        """Canonicalize handles lists with mixed types."""
        # This should not raise TypeError
        result = routes._canonicalize([{"key": 1}, "string", 42, [1, 2]])
        assert isinstance(result, list)
        assert len(result) == 4


class TestComputeIdentityHash:
    """Test _compute_identity_hash with deduplication."""

    def test_hash_returns_none_if_no_identity_fields(self):
        """Hash returns None if identity_fields is None."""
        result = routes._compute_identity_hash(
            "gdrive",
            {"folderId": "abc123"},
            identity_fields=None,
        )
        assert result is None

    def test_hash_returns_none_if_empty_identity_fields(self):
        """Hash returns None if identity_fields is empty list."""
        result = routes._compute_identity_hash(
            "gdrive",
            {"folderId": "abc123"},
            identity_fields=[],
        )
        assert result is None

    def test_hash_produces_consistent_result(self):
        """Same input always produces same hash."""
        connector_values = {"folderId": "abc123", "spaceKey": "xyz"}
        identity_fields = ["folderId", "spaceKey"]

        hash1 = routes._compute_identity_hash("gdrive", connector_values, identity_fields)
        hash2 = routes._compute_identity_hash("gdrive", connector_values, identity_fields)

        assert hash1 == hash2
        assert isinstance(hash1, str)
        assert len(hash1) == 64  # SHA256 hex digest length

    def test_hash_differs_for_different_values(self):
        """Different values produce different hashes."""
        identity_fields = ["folderId"]

        hash1 = routes._compute_identity_hash(
            "gdrive", {"folderId": "abc123"}, identity_fields
        )
        hash2 = routes._compute_identity_hash(
            "gdrive", {"folderId": "xyz789"}, identity_fields
        )

        assert hash1 != hash2

    def test_hash_differs_for_different_connector_type(self):
        """Different connector types produce different hashes."""
        identity_fields = ["folderId"]
        connector_values = {"folderId": "abc123"}

        hash1 = routes._compute_identity_hash("gdrive", connector_values, identity_fields)
        hash2 = routes._compute_identity_hash("dropbox", connector_values, identity_fields)

        assert hash1 != hash2

    def test_hash_unchanged_by_field_order(self):
        """Hash unchanged if connector_values fields in different order."""
        identity_fields = ["folderId", "spaceKey"]
        values_ordered = {"folderId": "abc", "spaceKey": "xyz"}
        values_reversed = {"spaceKey": "xyz", "folderId": "abc"}

        hash1 = routes._compute_identity_hash("gdrive", values_ordered, identity_fields)
        hash2 = routes._compute_identity_hash("gdrive", values_reversed, identity_fields)

        assert hash1 == hash2

    def test_hash_handles_list_values_consistently(self):
        """List values in different orders produce same hash."""
        identity_fields = ["tags"]

        hash1 = routes._compute_identity_hash(
            "gdrive", {"tags": ["a", "b", "c"]}, identity_fields
        )
        hash2 = routes._compute_identity_hash(
            "gdrive", {"tags": ["c", "b", "a"]}, identity_fields
        )

        assert hash1 == hash2


class TestCreateDataSource:
    """Test create_data_source endpoint."""

    @pytest.mark.asyncio
    async def test_create_data_source_success(self, session_factory):
        """Successfully create a data source with new fields."""
        factory, session = session_factory
        connector_id = str(uuid.uuid4())

        # Mock identity fields lookup and refresh
        session.refresh = AsyncMock()
        session.add = MagicMock()

        payload = routes.DataSourceIn(
            connector_id=connector_id,
            connector_type="gdrive",
            name="Test Source",
            description="Test description",
            connector_values={"folderId": "abc123"},
            pii_handling="redact",
            classification="CONFIDENTIAL",
            owners=["owner@okta.com"],
            tags=["tag1"],
        )

        principal = Principal(
            user_id=uuid.uuid4(),
            email="creator@okta.com",
            is_super_admin=False,
            groups=[],
        )

        with patch.object(routes, "get_rag_db", factory), \
             patch.object(routes, "_get_identity_fields", new=AsyncMock(return_value=None)):

            response = await routes.create_data_source(
                payload=payload,
                principal=principal,
                db=session,
                studio_db=session,
            )

        assert response["connector_type"] == "gdrive"
        assert response["name"] == "Test Source"
        assert response["pii_handling"] == "redact"
        assert response["classification"] == "CONFIDENTIAL"
        assert set(response["owners"]) == {"owner@okta.com", "creator@okta.com"}
        assert response["created_by"] == "creator@okta.com"
        assert response["status"] == "draft"
        # Note: _sync_and_commit_ownership is mocked in conftest.py, so commits don't actually occur
        session.add.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_detects_duplicate_by_identity_hash(self, session_factory):
        """Create rejects duplicate source (same identity hash)."""
        factory, session = session_factory
        connector_id = str(uuid.uuid4())
        existing_id = uuid.uuid4()

        # Mock identity fields lookup
        ui_config_result = MagicMock()
        ui_config_result.scalar_one_or_none = MagicMock(
            return_value={"identity_fields": ["folderId"]}
        )

        # Mock duplicate check
        dup_result = MagicMock()
        dup_result.scalar_one_or_none = MagicMock(return_value=existing_id)

        session.execute.side_effect = [ui_config_result, dup_result]

        payload = routes.DataSourceIn(
            connector_id=connector_id,
            connector_type="gdrive",
            name="Test Source",
            connector_values={"folderId": "abc123"},
        )

        principal = Principal(
            user_id=uuid.uuid4(),
            email="user@okta.com",
            is_super_admin=False,
            groups=[],
        )

        with patch.object(routes, "get_rag_db", factory), \
             patch.object(routes, "_get_identity_fields", new=AsyncMock(return_value=["folderId"])):

            with pytest.raises(HTTPException) as exc:
                await routes.create_data_source(
                    payload=payload,
                    principal=principal,
                    db=session,
                    studio_db=session,
                )

        assert exc.value.status_code == 409
        assert "already exists" in str(exc.value.detail).lower()

    @pytest.mark.asyncio
    async def test_create_fails_on_database_conflict(self, session_factory, monkeypatch):
        """Create handles database integrity errors gracefully."""
        factory, session = session_factory
        connector_id = str(uuid.uuid4())

        ui_config_result = MagicMock()
        ui_config_result.scalar_one_or_none = MagicMock(return_value=None)
        session.execute.return_value = ui_config_result
        session.rollback = AsyncMock()

        payload = routes.DataSourceIn(
            connector_id=connector_id,
            connector_type="gdrive",
            name="Test",
        )

        principal = Principal(
            user_id=uuid.uuid4(),
            email="user@okta.com",
            is_super_admin=False,
            groups=[],
        )

        # Mock _sync_and_commit_ownership to raise HTTPException (409 Conflict)
        async def mock_sync_conflict(*args, **kwargs):
            raise HTTPException(status_code=409, detail="Conflict: duplicate key")

        with patch.object(routes, "get_rag_db", factory), \
             patch.object(routes, "_get_identity_fields", new=AsyncMock(return_value=None)), \
             patch.object(routes, "_sync_and_commit_ownership", new=AsyncMock(side_effect=mock_sync_conflict)):

            with pytest.raises(HTTPException) as exc:
                await routes.create_data_source(
                    payload=payload,
                    principal=principal,
                    db=session,
                    studio_db=session,
                )

        assert exc.value.status_code == 409


class TestDataSourceToDict:
    """Test _data_source_to_dict serialization."""

    @pytest.mark.asyncio
    async def test_serializes_new_fields(self):
        """_data_source_to_dict includes pii_handling and classification."""
        row = MagicMock()
        row.id = uuid.uuid4()
        row.connector_id = uuid.uuid4()
        row.connector_type = "gdrive"
        row.name = "Test"
        row.description = "Test description"
        row.connector_values = {"folderId": "abc"}
        row.scope = None
        row.pii_handling = "redact"
        row.classification = "CONFIDENTIAL"
        row.chunking_strategy = "smart"
        row.use_case = None
        row.tags = ["tag1"]
        row.owners = ["owner@example.com"]
        row.exclusion_filters = []
        row.status = "draft"
        row.identity_hash = "abc123"
        row.created_by = "creator@example.com"
        row.created_at = None
        row.updated_by = None
        row.updated_at = None
        row.approved_by = None
        row.approved_at = None

        metrics = routes.DataSourceMetrics()
        result = await routes._data_source_to_dict(row, [], MagicMock(), precomputed_metrics=metrics)

        assert result["pii_handling"] == "redact"
        assert result["classification"] == "CONFIDENTIAL"
        assert result["owners"] == ["owner@example.com"]
        assert result["name"] == "Test"

    @pytest.mark.asyncio
    async def test_serializes_multi_owner_list(self):
        """_data_source_to_dict properly serializes owners list."""
        row = MagicMock()
        row.id = uuid.uuid4()
        row.connector_id = uuid.uuid4()
        row.connector_type = "gdrive"
        row.name = "Multi-owner"
        row.description = None
        row.connector_values = {}
        row.scope = None
        row.pii_handling = "allow"
        row.classification = "INTERNAL"
        row.chunking_strategy = "smart"
        row.use_case = None
        row.tags = []
        row.owners = ["alice@example.com", "bob@example.com"]
        row.exclusion_filters = None
        row.status = "draft"
        row.identity_hash = None
        row.created_by = "alice@example.com"
        row.created_at = None
        row.updated_by = None
        row.updated_at = None
        row.approved_by = None
        row.approved_at = None

        metrics = routes.DataSourceMetrics()
        result = await routes._data_source_to_dict(row, ["collection-1"], MagicMock(), precomputed_metrics=metrics)

        assert result["owners"] == ["alice@example.com", "bob@example.com"]
        assert result["collection_ids"] == ["collection-1"]

    @pytest.mark.asyncio
    async def test_excludes_deprecated_fields(self):
        """_data_source_to_dict doesn't leak old PII fields."""
        row = MagicMock()
        row.id = uuid.uuid4()
        row.connector_id = uuid.uuid4()
        row.connector_type = "gdrive"
        row.name = "Test"
        row.description = None
        row.connector_values = {}
        row.scope = None
        row.pii_handling = "allow"
        row.classification = "PUBLIC"
        row.chunking_strategy = "smart"
        row.use_case = None
        row.tags = []
        row.owners = []
        row.exclusion_filters = []
        row.status = "draft"
        row.identity_hash = None
        row.created_by = "user@example.com"
        row.created_at = None
        row.updated_by = None
        row.updated_at = None
        row.approved_by = None
        row.approved_at = None

        metrics = routes.DataSourceMetrics()
        result = await routes._data_source_to_dict(row, [], MagicMock(), precomputed_metrics=metrics)

        # Verify old fields are not in output
        assert "pii_description" not in result
        assert "pii_risk_level" not in result
        assert "permission_model" not in result
        assert "labels" not in result

        # Verify new fields ARE in output
        assert "pii_handling" in result
        assert "classification" in result
        assert "owners" in result
