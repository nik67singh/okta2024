"""Mock AWS clients for local testing without AWS credentials."""

import uuid
import time
from typing import Dict, Any, List


class MockSSMClient:
    """Mock AWS SSM client."""

    def __init__(self):
        self._parameters = {
            "/test/KB/active_kb": "current"
        }

    def get_parameter(self, Name: str) -> Dict[str, Any]:
        """Mock get_parameter."""
        if Name not in self._parameters:
            raise Exception(f"ParameterNotFound: {Name}")

        return {
            "Parameter": {
                "Name": Name,
                "Value": self._parameters[Name],
                "Type": "String"
            }
        }

    def put_parameter(self, Name: str, Value: str, Type: str, Overwrite: bool = False) -> Dict[str, Any]:
        """Mock put_parameter."""
        self._parameters[Name] = Value
        return {"Version": 1}


class MockSQSClient:
    """Mock AWS SQS client."""

    def __init__(self):
        self._queue: List[Dict[str, Any]] = []
        self._message_id_counter = 0

    def send_message(self, QueueUrl: str, MessageBody: str) -> Dict[str, Any]:
        """Mock send_message."""
        self._message_id_counter += 1
        message_id = f"mock-msg-{self._message_id_counter}"

        self._queue.append({
            "MessageId": message_id,
            "ReceiptHandle": f"receipt-{message_id}",
            "Body": MessageBody
        })

        return {"MessageId": message_id}

    def receive_message(self, QueueUrl: str, MaxNumberOfMessages: int = 1, WaitTimeSeconds: int = 0) -> Dict[str, Any]:
        """Mock receive_message."""
        if not self._queue:
            return {}

        messages = self._queue[:MaxNumberOfMessages]
        return {"Messages": messages}

    def delete_message(self, QueueUrl: str, ReceiptHandle: str) -> Dict[str, Any]:
        """Mock delete_message."""
        self._queue = [msg for msg in self._queue if msg["ReceiptHandle"] != ReceiptHandle]
        return {}

    def get_queue_attributes(self, QueueUrl: str, AttributeNames: List[str]) -> Dict[str, Any]:
        """Mock get_queue_attributes."""
        return {
            "Attributes": {
                "ApproximateNumberOfMessages": str(len(self._queue)),
                "ApproximateNumberOfMessagesNotVisible": "0"
            }
        }


class MockBedrockAgentClient:
    """Mock AWS Bedrock Agent client."""

    def __init__(self):
        self._data_sources = {
            "KB-CURRENT": [
                {"dataSourceId": "DS1", "name": "okta-com"},
                {"dataSourceId": "DS2", "name": "help-okta"},
                {"dataSourceId": "DS3", "name": "support-okta"}
            ],
            "KB-BACKUP": [
                {"dataSourceId": "DS1", "name": "okta-com"},
                {"dataSourceId": "DS2", "name": "help-okta"},
                {"dataSourceId": "DS3", "name": "support-okta"}
            ]
        }
        self._ingestion_jobs: Dict[str, List[Dict[str, Any]]] = {}
        self._job_counter = 0

    def list_data_sources(self, knowledgeBaseId: str) -> Dict[str, Any]:
        """Mock list_data_sources."""
        summaries = self._data_sources.get(knowledgeBaseId, [])
        return {
            "dataSourceSummaries": [
                {
                    "dataSourceId": ds["dataSourceId"],
                    "name": ds["name"],
                    "status": "AVAILABLE"
                }
                for ds in summaries
            ]
        }

    def list_ingestion_jobs(self, knowledgeBaseId: str, dataSourceId: str, maxResults: int = 10) -> Dict[str, Any]:
        """Mock list_ingestion_jobs."""
        key = f"{knowledgeBaseId}:{dataSourceId}"
        jobs = self._ingestion_jobs.get(key, [])

        return {
            "ingestionJobSummaries": jobs[-maxResults:]  # Return most recent
        }

    def start_ingestion_job(self, knowledgeBaseId: str, dataSourceId: str) -> Dict[str, Any]:
        """Mock start_ingestion_job."""
        self._job_counter += 1
        job_id = f"JOB-{self._job_counter}"

        job = {
            "ingestionJobId": job_id,
            "dataSourceId": dataSourceId,
            "knowledgeBaseId": knowledgeBaseId,
            "status": "STARTING",
            "startedAt": time.time()
        }

        key = f"{knowledgeBaseId}:{dataSourceId}"
        if key not in self._ingestion_jobs:
            self._ingestion_jobs[key] = []
        self._ingestion_jobs[key].append(job)

        return {"ingestionJob": job}

    def get_ingestion_job(self, knowledgeBaseId: str, dataSourceId: str, ingestionJobId: str) -> Dict[str, Any]:
        """Mock get_ingestion_job."""
        key = f"{knowledgeBaseId}:{dataSourceId}"
        jobs = self._ingestion_jobs.get(key, [])

        for job in jobs:
            if job["ingestionJobId"] == ingestionJobId:
                # Simulate progression: STARTING → IN_PROGRESS
                if job["status"] == "STARTING":
                    job["status"] = "IN_PROGRESS"

                return {"ingestionJob": job}

        raise Exception(f"JobNotFound: {ingestionJobId}")

    def mark_job_complete(self, knowledgeBaseId: str, dataSourceId: str, ingestionJobId: str):
        """Helper for tests: Mark a job as complete."""
        key = f"{knowledgeBaseId}:{dataSourceId}"
        jobs = self._ingestion_jobs.get(key, [])

        for job in jobs:
            if job["ingestionJobId"] == ingestionJobId:
                job["status"] = "COMPLETE"
                break
