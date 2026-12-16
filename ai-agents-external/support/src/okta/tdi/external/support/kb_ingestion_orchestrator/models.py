"""Data models for KB ingestion orchestrator."""

from dataclasses import dataclass
from typing import Optional, Dict, Any


@dataclass
class SQSMessage:
    """Represents an SQS message containing datasource ingestion task."""
    kb_id: str
    data_source_id: str
    receipt_handle: Optional[str] = None

    def to_dict(self) -> Dict[str, str]:
        """Convert to dictionary for SQS message body."""
        return {
            "kb_id": self.kb_id,
            "data_source_id": self.data_source_id
        }

    @classmethod
    def from_dict(cls, data: Dict[str, str], receipt_handle: Optional[str] = None) -> "SQSMessage":
        """Create from SQS message body."""
        return cls(
            kb_id=data["kb_id"],
            data_source_id=data["data_source_id"],
            receipt_handle=receipt_handle
        )


@dataclass
class IngestionJob:
    """Represents a Bedrock ingestion job."""
    ingestion_job_id: str
    data_source_id: str
    kb_id: str
    status: str
    started_at: Optional[str] = None

    @classmethod
    def from_bedrock_response(cls, response: Dict[str, Any]) -> "IngestionJob":
        """Create from Bedrock API response."""
        job = response.get("ingestionJob", {})
        return cls(
            ingestion_job_id=job.get("ingestionJobId", ""),
            data_source_id=job.get("dataSourceId", ""),
            kb_id=job.get("knowledgeBaseId", ""),
            status=job.get("status", "UNKNOWN"),
            started_at=job.get("startedAt")
        )


@dataclass
class IngestionError:
    """Represents an error during ingestion."""
    error_code: str
    message: str
    kb_id: Optional[str] = None
    data_source_id: Optional[str] = None
