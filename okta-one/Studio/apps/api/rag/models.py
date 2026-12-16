"""SQLAlchemy models for the RAG database (dev_rag_poc / RAG RDS).
"""

from sqlalchemy import Column, Text, Boolean, ForeignKey, Integer, DateTime
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import declarative_base
from sqlalchemy.sql import func

Base = declarative_base()


class ConnectorConfig(Base):
    
    __tablename__ = "connector_configs"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True)
    source_type = Column(Text, nullable=False)
    name = Column(Text, nullable=False)
    secrets_map = Column(JSONB, nullable=False, default=dict)
    pii_default_policy = Column(Text, nullable=False, default="redact")
    last_run_at = Column(DateTime(timezone=True))
    status = Column(Text, nullable=False, default="active")
    consecutive_failures = Column(Integer, nullable=False, default=0)
    ui_config_ = Column("ui_config", JSONB)
    sync_cursor = Column(JSONB)
    version = Column(Integer, nullable=False, default=1)
    created_by = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(Text)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class DataSourceConfig(Base):

    __tablename__ = "data_source_configs"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True)
    connector_id = Column(UUID(as_uuid=True), ForeignKey("connector_configs.id", ondelete="CASCADE"), nullable=False)
    connector_type = Column(Text, nullable=False)
    name = Column(Text, nullable=False)
    description = Column(Text)
    scope = Column(JSONB, nullable=False, default=dict)
    # TODO: drop the legacy `connector_values` column once rag-infra ships the
    # ALTER TABLE DROP COLUMN. Until then it's NOT NULL in the DB, so we keep
    # the mapping (with default={}) to satisfy INSERTs.
    connector_values = Column(JSONB, nullable=False, default=dict)
    exclusion_filters = Column(ARRAY(Text), nullable=False, default=list)
    pii_handling = Column(Text, nullable=False, default="allow")
    chunking_strategy = Column(Text, nullable=False, default="smart")
    classification = Column(Text, nullable=False, default="INTERNAL")
    use_case = Column(Text)
    tags = Column(ARRAY(Text), nullable=False, default=list)
    owners = Column(ARRAY(Text), nullable=False, default=list)
    status = Column(Text, nullable=False, default="draft")
    identity_hash = Column(Text)
    created_by = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(Text)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    approved_by = Column(Text)
    approved_at = Column(DateTime(timezone=True))
    status_note = Column(JSONB, nullable=True)


class DataCollectionConfig(Base):

    __tablename__ = "data_collection_configs"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True)
    name = Column(Text, nullable=False)
    description = Column(Text, nullable=False)
    version = Column(Integer, nullable=False)
    internal_id = Column(UUID(as_uuid=True), nullable=False)
    parent_id = Column(UUID(as_uuid=True), ForeignKey("data_collection_configs.id"))
    status = Column(Text, nullable=False, default="draft")
    config = Column(JSONB, nullable=False)
    data_source_ids = Column(ARRAY(UUID(as_uuid=True)), nullable=False, default=list)
    tags = Column(ARRAY(Text), nullable=False, default=list)
    owners = Column(ARRAY(Text), nullable=False, default=list)
    activated_at = Column(DateTime(timezone=True))
    last_run_at = Column(DateTime(timezone=True))
    next_run_at = Column(DateTime(timezone=True))
    created_by = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(Text)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    approved_by = Column(Text)
    approved_at = Column(DateTime(timezone=True))
    status_note = Column(JSONB, nullable=True)


class SourceItem(Base):

    __tablename__ = "source_items"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True)
    source_system = Column(Text, nullable=False)
    connector_id = Column(UUID(as_uuid=True))
    data_source_ids = Column(ARRAY(UUID(as_uuid=True)), nullable=False, default=list)
    item_type = Column(Text)
    parent_item_id = Column(UUID(as_uuid=True))
    external_id = Column(Text, nullable=False)
    title = Column(Text)
    content_url = Column(Text)
    s3_key = Column(Text)
    fga_object_id = Column(Text)
    fga_sync_status = Column(Text)
    has_explicit_acl = Column(Boolean)
    pii_action_taken = Column(Text)
    sensitivity_tier = Column(Text)
    space_key = Column(Text)
    source_modified_at = Column(DateTime(timezone=True))
    source_created_at = Column(DateTime(timezone=True))
    last_synced_at = Column(DateTime(timezone=True))
    first_indexed_at = Column(DateTime(timezone=True))
    deleted_at = Column(DateTime(timezone=True))
    metadata_ = Column("metadata", JSONB)


class DocumentPipelineState(Base):

    __tablename__ = "document_pipeline_state"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True)
    source_item_id = Column(UUID(as_uuid=True), ForeignKey("source_items.id"), nullable=False)
    source_system = Column(Text, nullable=False)
    external_id = Column(Text, nullable=False)
    status = Column(Text, nullable=False, default="raw")
    mime_type = Column(Text)
    silver_s3_key = Column(Text)
    last_ingested_at = Column(DateTime(timezone=True))
    last_classified_at = Column(DateTime(timezone=True))
    last_markdown_at = Column(DateTime(timezone=True))
    last_chunked_at = Column(DateTime(timezone=True))
    last_embedded_at = Column(DateTime(timezone=True))
    last_indexed_at = Column(DateTime(timezone=True))
    last_kg_extracted_at = Column(DateTime(timezone=True))
    retry_count = Column(Integer, nullable=False, default=0)
    error_summary = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class FgaTupleChange(Base):

    __tablename__ = "fga_tuple_changes"
    __table_args__ = {"extend_existing": True}

    change_id = Column(Integer, primary_key=True)
    event_id = Column(Integer)
    user_or_group = Column(Text, nullable=False)
    relation = Column(Text, nullable=False)
    object = Column(Text, nullable=False)
    action = Column(Text, nullable=False)
    applied_at = Column(DateTime(timezone=True))
    fga_status = Column(Integer)


class ConsumerCollectionBinding(Base):
    
    __tablename__ = "consumer_collection_bindings"
    __table_args__ = {"extend_existing": True}

    consumer_kind = Column(Text, primary_key=True)
    consumer_external_id = Column(Text, primary_key=True)
    consumer_name = Column(Text, nullable=False)
    collection_id = Column(UUID(as_uuid=True), ForeignKey("data_collection_configs.id", ondelete="RESTRICT"), nullable=False)
    created_by = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
