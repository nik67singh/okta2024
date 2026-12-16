"""
Trigger Bedrock Knowledge Base data source ingestion jobs.

Usage:
    make local-ada  # Authenticate first
    PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.kb_ingestion \
        --knowledge-base-id YKUUUNGS30 \
        --data-source-id Z1VUCQGIWZ \
        --wait
"""

import argparse
import os
import sys
import time

from botocore.exceptions import ClientError

from okta.tdi.external.common.aws.bedrock import bedrock_agent
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import logger

log = logger(__name__)


class IngestionConfig:
    def __init__(
        self,
        knowledge_base_id: str,
        data_source_id: str,
        aws_region: str = "us-west-2",
        wait: bool = False,
        poll_interval: int = 30,
    ):
        self.knowledge_base_id = knowledge_base_id
        self.data_source_id = data_source_id
        self.aws_region = aws_region
        self.wait = wait
        self.poll_interval = poll_interval

    @staticmethod
    def from_args_and_env(args: argparse.Namespace) -> "IngestionConfig":
        knowledge_base_id = args.knowledge_base_id or os.getenv("KB_KNOWLEDGE_BASE_ID")
        data_source_id = args.data_source_id or os.getenv("KB_DATA_SOURCE_ID")

        if not knowledge_base_id:
            raise ValueError(
                "Knowledge base ID is required. "
                "Provide via --knowledge-base-id or KB_KNOWLEDGE_BASE_ID env var."
            )

        if not data_source_id:
            raise ValueError(
                "Data source ID is required. "
                "Provide via --data-source-id or KB_DATA_SOURCE_ID env var."
            )

        aws_region = args.region or os.getenv("KB_AWS_REGION") or os.getenv("AWS_REGION") or "us-west-2"

        return IngestionConfig(
            knowledge_base_id=knowledge_base_id,
            data_source_id=data_source_id,
            aws_region=aws_region,
            wait=args.wait,
            poll_interval=args.poll_interval,
        )

    def print(self):
        log.info("=== KB Ingestion Configuration ===")
        log.info(f"  Knowledge Base ID: {self.knowledge_base_id}")
        log.info(f"  Data Source ID: {self.data_source_id}")
        log.info(f"  AWS Region: {self.aws_region}")
        log.info(f"  Wait for completion: {self.wait}")
        if self.wait:
            log.info(f"  Poll interval: {self.poll_interval}s")
        log.info("=" * 35)


def start_ingestion_job(config: IngestionConfig) -> dict:
    log.info(f"Starting ingestion job for KB {config.knowledge_base_id}, data source {config.data_source_id}")

    client = bedrock_agent()

    try:
        response = client.start_ingestion_job(
            knowledgeBaseId=config.knowledge_base_id,
            dataSourceId=config.data_source_id,
        )

        ingestion_job = response.get("ingestionJob", {})
        job_id = ingestion_job.get("ingestionJobId")
        status = ingestion_job.get("status")

        log.info(f"✓ Ingestion job started successfully")
        log.info(f"  Job ID: {job_id}")
        log.info(f"  Status: {status}")

        if "statistics" in ingestion_job:
            stats = ingestion_job["statistics"]
            log.info(f"  Statistics: {stats}")

        return response

    except Exception as e:
        log.error(f"✗ Failed to start ingestion job: {e}")
        raise


def wait_for_ingestion_completion(
    config: IngestionConfig,
    job_id: str,
    poll_interval: int = 30,
    max_wait_seconds: int = 3600,
) -> dict:
    log.info(f"Waiting for ingestion job {job_id} to complete (max wait: {max_wait_seconds}s)")

    client = bedrock_agent()
    start_time = time.time()
    last_status = None

    while True:
        elapsed = time.time() - start_time

        if elapsed > max_wait_seconds:
            raise TimeoutError(
                f"Ingestion job {job_id} did not complete within {max_wait_seconds}s. "
                f"Last status: {last_status}"
            )

        try:
            response = client.get_ingestion_job(
                knowledgeBaseId=config.knowledge_base_id,
                dataSourceId=config.data_source_id,
                ingestionJobId=job_id,
            )

            ingestion_job = response.get("ingestionJob", {})
            status = ingestion_job.get("status")
            stats = ingestion_job.get("statistics", {})

            if status != last_status:
                log.info(f"  [{int(elapsed)}s] Status: {status}")
                if stats:
                    log.info(f"    Documents: scanned={stats.get('numberOfDocumentsScanned', 0)}, "
                             f"modified={stats.get('numberOfModifiedDocuments', 0)}, "
                             f"deleted={stats.get('numberOfDocumentsDeleted', 0)}, "
                             f"failed={stats.get('numberOfDocumentsFailed', 0)}")
                last_status = status

            if status == "COMPLETE":
                log.info(f"✓ Ingestion job {job_id} completed successfully in {int(elapsed)}s")
                log.info(f"  Final statistics: {stats}")
                return ingestion_job
            elif status == "FAILED":
                failure_reasons = ingestion_job.get("failureReasons", [])
                error_msg = f"Ingestion job {job_id} failed: {', '.join(failure_reasons)}"
                log.error(f"✗ {error_msg}")
                raise RuntimeError(error_msg)
            elif status in ["STOPPED", "STOPPING"]:
                log.warning(f"Ingestion job {job_id} was stopped")
                return ingestion_job

            time.sleep(poll_interval)

        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "")
            if error_code == "ResourceNotFoundException":
                log.warning(f"Ingestion job {job_id} not found, may have been deleted")
                raise
            log.warning(f"Error checking job status ({error_code}): {e}, retrying...")
            time.sleep(poll_interval)
        except Exception as e:
            log.warning(f"Unexpected error checking job status: {e}, retrying...")
            time.sleep(poll_interval)


def main():
    """Main entry point for KB ingestion script"""
    parser = argparse.ArgumentParser(
        description="Trigger Bedrock Knowledge Base data source ingestion job",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    parser.add_argument(
        "--knowledge-base-id",
        type=str,
        help="Bedrock Knowledge Base ID (or set KB_KNOWLEDGE_BASE_ID env var)",
    )
    parser.add_argument(
        "--data-source-id",
        type=str,
        help="Data source ID within the knowledge base (or set KB_DATA_SOURCE_ID env var)",
    )
    parser.add_argument(
        "--region",
        type=str,
        help="AWS region (default: us-west-2, or set KB_AWS_REGION/AWS_REGION env var)",
    )
    parser.add_argument(
        "--wait",
        action="store_true",
        help="Wait for ingestion job to complete before exiting",
    )
    parser.add_argument(
        "--poll-interval",
        type=int,
        default=30,
        help="Seconds between status checks when --wait is enabled (default: 30)",
    )
    parser.add_argument(
        "--max-wait",
        type=int,
        default=3600,
        help="Maximum seconds to wait for completion (default: 3600 = 1 hour)",
    )

    args = parser.parse_args()

    try:
        # Load configuration
        config = IngestionConfig.from_args_and_env(args)
        config.print()

        # Initialize Env singleton for common AWS client functions
        Env.set_current(dict_env={"aws_region": config.aws_region})

        # Start ingestion job
        response = start_ingestion_job(config)
        ingestion_job = response.get("ingestionJob", {})
        job_id = ingestion_job.get("ingestionJobId")

        # Wait for completion if requested
        if config.wait and job_id:
            wait_for_ingestion_completion(
                config=config,
                job_id=job_id,
                poll_interval=config.poll_interval,
                max_wait_seconds=args.max_wait,
            )

        log.info("Done.")
        sys.exit(0)

    except ValueError as e:
        log.error(f"Configuration error: {e}")
        parser.print_help()
        sys.exit(1)

    except Exception as e:
        log.error(f"Ingestion job failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
