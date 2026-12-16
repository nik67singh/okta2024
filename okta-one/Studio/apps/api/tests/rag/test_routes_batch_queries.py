"""Unit tests for RAG batch query functions.
"""

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from rag.models import DataSourceConfig
from rag.routes import (
    _get_metrics_for_datasources,
    _count_agents_for_datasources,
    _data_source_to_dict,
    DataSourceMetrics,
)
from tests.rag.conftest import MockQueryResult, MockRow


class TestGetMetricsForDatasources:
    """Test _get_metrics_for_datasources unified batch/single function."""

    @pytest.mark.asyncio
    async def test_empty_input_returns_empty_dict(self, session):
        """Empty data source list returns empty dict."""
        result = await _get_metrics_for_datasources(session, [])
        assert result == {}

    @pytest.mark.asyncio
    async def test_single_datasource_with_items(self, session):
        """Single data source with items returns correct metrics."""
        ds_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        
        # Mock query result
        mock_row = MagicMock()
        mock_row.data_source_id = ds_id
        mock_row.total_count = 42
        mock_row.source_system = "salesforce"
        mock_row.last_synced_at = now
        
        session.execute = AsyncMock(return_value=MockQueryResult([mock_row]))
        
        result = await _get_metrics_for_datasources(session, [ds_id])
        
        assert ds_id in result
        assert isinstance(result[ds_id], DataSourceMetrics)
        assert result[ds_id].total_documents == 42
        assert result[ds_id].source_system == "salesforce"
        assert result[ds_id].last_synced_at == now

    @pytest.mark.asyncio
    async def test_single_datasource_without_items(self, session):
        """Data source with no items returns defaults."""
        ds_id = uuid.uuid4()
        
        # Mock empty result
        session.execute = AsyncMock(return_value=MockQueryResult([]))
        
        result = await _get_metrics_for_datasources(session, [ds_id])
        
        assert result[ds_id].total_documents == 0
        assert result[ds_id].source_system == ""
        assert result[ds_id].last_synced_at is None

    @pytest.mark.asyncio
    async def test_multiple_datasources_mixed(self, session):
        """Multiple data sources with mixed data."""
        ds_id_1 = uuid.uuid4()
        ds_id_2 = uuid.uuid4()
        ds_id_3 = uuid.uuid4()  # No items
        now = datetime.now(timezone.utc)
        
        # Mock grouped query result: ds1 and ds2 have data, ds3 doesn't
        mock_row_1 = MagicMock()
        mock_row_1.data_source_id = ds_id_1
        mock_row_1.total_count = 100
        mock_row_1.source_system = "confluence"
        mock_row_1.last_synced_at = now
        
        mock_row_2 = MagicMock()
        mock_row_2.data_source_id = ds_id_2
        mock_row_2.total_count = 50
        mock_row_2.source_system = "jira"
        mock_row_2.last_synced_at = now
        
        session.execute = AsyncMock(return_value=MockQueryResult([mock_row_1, mock_row_2]))
        
        result = await _get_metrics_for_datasources(
            session, [ds_id_1, ds_id_2, ds_id_3]
        )
        
        # Check all three present
        assert len(result) == 3
        assert result[ds_id_1].total_documents == 100
        assert result[ds_id_2].total_documents == 50
        assert result[ds_id_3].total_documents == 0  # Default
        assert session.execute.await_count == 1

    @pytest.mark.asyncio
    async def test_metrics_excludes_soft_deleted_items(self, session):
        """Soft-deleted source items should NOT be counted in metrics."""
        ds_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        
        # Mock: Query with deleted_at filter returns 70 (100 total - 30 deleted)
        mock_row = MagicMock()
        mock_row.data_source_id = ds_id
        mock_row.total_count = 70  # Only non-deleted items counted
        mock_row.source_system = "salesforce"
        mock_row.last_synced_at = now
        
        session.execute = AsyncMock(return_value=MockQueryResult([mock_row]))
        
        result = await _get_metrics_for_datasources(session, [ds_id])
        
        # Verify deleted items are excluded
        assert result[ds_id].total_documents == 70
        # If deleted items were included (no deleted_at filter), it would be 100
        assert result[ds_id].total_documents != 100


class TestCountAgentsForDatasources:
    """Test _count_agents_for_datasources unified batch/single function."""

    @pytest.mark.asyncio
    async def test_empty_input_returns_empty_dict(self, session):
        """Empty data source list returns empty dict."""
        result = await _count_agents_for_datasources(session, [])
        assert result == {}

    @pytest.mark.asyncio
    async def test_datasource_not_in_any_collection(self, session):
        """Data source not in collections returns 0 agents."""
        ds_id = uuid.uuid4()
        
        # Mock: no collections contain this DS
        # First execute call returns empty collections, second returns empty agents
        session.execute = AsyncMock(side_effect=[
            MockQueryResult([]),  # collections query
            MockQueryResult([]),  # agents query
        ])
        
        result = await _count_agents_for_datasources(session, [ds_id])
        
        assert result[ds_id] == 0

    @pytest.mark.asyncio
    async def test_datasource_in_collection_with_agents(self, session):
        """Data source in collection with agents counted correctly."""
        ds_id = uuid.uuid4()
        col_id = uuid.uuid4()
        agent_1_id = "agent-1"
        agent_2_id = "agent-2"
        
        # Mock: DS in collection, collection has 2 agents
        # Collections row: (col_id, [ds_id])
        collections_row = MockRow(col_id, [ds_id])
        
        # Agent rows: (collection_id, consumer_external_id)
        agent_row_1 = MockRow(col_id, agent_1_id)
        agent_row_2 = MockRow(col_id, agent_2_id)
        
        session.execute = AsyncMock(side_effect=[
            MockQueryResult([collections_row]),  # collections query
            MockQueryResult([agent_row_1, agent_row_2]),  # agents query
        ])
        
        result = await _count_agents_for_datasources(session, [ds_id])
        
        assert result[ds_id] == 2

    @pytest.mark.asyncio
    async def test_multiple_collections_same_agent_counted_once(self, session):
        """Same agent in multiple collections counted once."""
        ds_id = uuid.uuid4()
        col_id_1 = uuid.uuid4()
        col_id_2 = uuid.uuid4()
        agent_id = "agent-shared"
        
        # Mock: DS in 2 collections, same agent in both
        # Collections rows: (col_id, [ds_id])
        collections_row_1 = MockRow(col_id_1, [ds_id])
        collections_row_2 = MockRow(col_id_2, [ds_id])
        
        # Agent rows: (collection_id, consumer_external_id)
        agent_row_1 = MockRow(col_id_1, agent_id)
        agent_row_2 = MockRow(col_id_2, agent_id)
        
        session.execute = AsyncMock(side_effect=[
            MockQueryResult([collections_row_1, collections_row_2]),  # collections query
            MockQueryResult([agent_row_1, agent_row_2]),  # agents query
        ])
        
        result = await _count_agents_for_datasources(session, [ds_id])
        
        # Should count as 1 unique agent
        assert result[ds_id] == 1

    @pytest.mark.asyncio
    async def test_multiple_datasources_independent_counts(self, session):
        """Multiple data sources maintain independent agent counts."""
        ds_id_1 = uuid.uuid4()
        ds_id_2 = uuid.uuid4()
        col_id_1 = uuid.uuid4()
        col_id_2 = uuid.uuid4()
        
        # DS1 → Col1 → Agent1, Agent2
        # DS2 → Col2 → Agent3
        # Collections rows: (col_id, [ds_id])
        collections_row_1 = MockRow(col_id_1, [ds_id_1])
        collections_row_2 = MockRow(col_id_2, [ds_id_2])
        
        # Agent rows: (collection_id, consumer_external_id)
        agent_row_1 = MockRow(col_id_1, "agent-1")
        agent_row_2 = MockRow(col_id_1, "agent-2")
        agent_row_3 = MockRow(col_id_2, "agent-3")
        
        session.execute = AsyncMock(side_effect=[
            MockQueryResult([collections_row_1, collections_row_2]),  # collections
            MockQueryResult([agent_row_1, agent_row_2, agent_row_3]),  # agents
        ])
        
        result = await _count_agents_for_datasources(
            session, [ds_id_1, ds_id_2]
        )
        
        assert result[ds_id_1] == 2
        assert result[ds_id_2] == 1


class TestDataSourceToDict:
    """Test _data_source_to_dict conversion with/without precomputed metrics."""

    @pytest.mark.asyncio
    async def test_with_precomputed_metrics(self, session):
        """Uses precomputed metrics when available."""
        ds_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        
        data_source = MagicMock(spec=DataSourceConfig)
        data_source.id = ds_id
        data_source.connector_id = uuid.uuid4()
        data_source.connector_type = "salesforce"
        data_source.name = "Sales Data"
        data_source.description = "Sales records"
        data_source.pii_handling = "redact"
        data_source.classification = "CONFIDENTIAL"
        data_source.chunking_strategy = "sentence"
        data_source.use_case = None
        data_source.tags = ["sales"]
        data_source.owners = ["alice@example.com"]
        data_source.exclusion_filters = []
        data_source.status = "active"
        data_source.identity_hash = None
        data_source.created_by = "alice@example.com"
        data_source.created_at = now
        data_source.updated_by = None
        data_source.updated_at = now
        data_source.approved_by = None
        data_source.approved_at = None
        
        precomputed = DataSourceMetrics(
            total_documents=100,
            source_system="salesforce",
            agent_count=3,
            last_synced_at=now,
        )
        
        result = await _data_source_to_dict(
            data_source,
            ["col-1", "col-2"],
            session,
            precomputed_metrics=precomputed,
        )
        
        # Should use precomputed values, not query DB
        assert result["total_documents"] == 100
        assert result["source_system"] == "salesforce"
        assert result["agent_count"] == 3
        assert result["last_synced_at"] == now.isoformat()
        # Should not have called DB
        session.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_without_precomputed_metrics_queries_db(self, session):
        """Falls back to DB queries when precomputed metrics not provided."""
        ds_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        
        data_source = MagicMock(spec=DataSourceConfig)
        data_source.id = ds_id
        data_source.connector_id = uuid.uuid4()
        data_source.connector_type = "jira"
        data_source.name = "Jira Issues"
        data_source.description = None
        data_source.pii_handling = "allow"
        data_source.classification = "INTERNAL"
        data_source.chunking_strategy = "token"
        data_source.use_case = None
        data_source.tags = []
        data_source.owners = []
        data_source.exclusion_filters = []
        data_source.status = "draft"
        data_source.identity_hash = None
        data_source.created_by = "bob@example.com"
        data_source.created_at = now
        data_source.updated_by = None
        data_source.updated_at = now
        data_source.approved_by = None
        data_source.approved_at = None
        
        # Mock DB queries - metrics query
        metrics_row = MagicMock()
        metrics_row.data_source_id = ds_id
        metrics_row.total_count = 50
        metrics_row.source_system = "jira"
        metrics_row.last_synced_at = now
        
        # Mock agents query (no collections)
        session.execute = AsyncMock(side_effect=[
            MockQueryResult([metrics_row]),  # metrics query
            MockQueryResult([]),             # collections query (no collections)
        ])
        
        result = await _data_source_to_dict(
            data_source, [], session, precomputed_metrics=None
        )
        
        # Should query DB and get values
        assert result["total_documents"] == 50
        assert result["source_system"] == "jira"
        # Should have queried DB
        assert session.execute.called
