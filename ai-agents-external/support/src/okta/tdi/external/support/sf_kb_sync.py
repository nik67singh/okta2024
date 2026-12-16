"""
Salesforce Knowledge Base synchronization script.

Fetches Knowledge Articles from Salesforce using SOQL, converts to Bedrock KB
format (JSONL), uploads to S3, and optionally triggers ingestion.

Usage:
    make local-ada  # Authenticate first
    PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.sf_kb_sync \
        --service-name salesforce-kb-retriever \
        --trigger-ingestion
"""

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Any, Optional, List

import boto3
from bs4 import BeautifulSoup
from botocore.exceptions import ClientError
from simple_salesforce import Salesforce

from okta.tdi.external.common.aws.bedrock import bedrock_agent
from okta.tdi.external.common.aws.secrets import get_secret
from okta.tdi.external.common.aws.ssm import ssm
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import logger

log = logger(__name__)


class SFKBConfig:
    """Configuration loaded from SSM Parameter Store."""

    def __init__(
        self,
        service_name: str,
        sf_account_creds: str,
        domain: str,
        sf_kb_query: str,
        s3_jsonl_key: str,
        s3_bucket_name: str,
        aws_region: str = "us-west-2",
        knowledge_base_id: Optional[str] = None,
        data_source_id: Optional[str] = None,
    ):
        self.service_name = service_name
        self.sf_account_creds = sf_account_creds
        self.domain = domain
        self.sf_kb_query = sf_kb_query
        self.s3_jsonl_key = s3_jsonl_key
        self.s3_bucket_name = s3_bucket_name
        self.aws_region = aws_region
        self.knowledge_base_id = knowledge_base_id
        self.data_source_id = data_source_id

    @staticmethod
    def from_ssm(service_name: str, environment: Optional[str] = None) -> "SFKBConfig":
        """
        Load configuration from SSM Parameter Store.

        Expects parameter at: /CSExternal/{environment}/KB/{service_name}/config
        Falls back to /{service_name}/config for backward compatibility.

        Args:
            service_name: Service name (default: salesforce-kb-retriever)
            environment: Environment (dev/uat/prod). Auto-detected from ENVIRONMENT env var if not provided.
        """
        # Auto-detect environment from ENVIRONMENT env var or default to 'dev'
        if not environment:
            environment = os.getenv("ENVIRONMENT", "dev")

        # Normalize to TitleCase to match Terraform convention (Dev/Uat/Prod)
        environment = environment.capitalize()

        # Try new SSM path convention first
        param_name = f"/CSExternal/{environment}/KB/{service_name}/config"

        try:
            response = ssm().get_parameter(Name=param_name, WithDecryption=True)
            config_json = json.loads(response["Parameter"]["Value"])

        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "")
            if error_code == "ParameterNotFound":
                # Fall back to legacy path
                param_name = f"/{service_name}/config"
                log.warning(f"New SSM path not found, trying legacy path: {param_name}")
                try:
                    response = ssm().get_parameter(Name=param_name, WithDecryption=True)
                    config_json = json.loads(response["Parameter"]["Value"])
                except ClientError as e2:
                    if e2.response.get("Error", {}).get("Code", "") == "ParameterNotFound":
                        raise ValueError(
                            f"SSM parameter not found at: /CSExternal/{environment}/KB/{service_name}/config "
                            f"or /{service_name}/config"
                        )
                    raise
            else:
                raise

        # Validate required fields
        required = ["sf_account_creds", "domain", "sf_kb_query", "s3_jsonl_key", "S3_BUCKET_NAME"]
        missing = [f for f in required if f not in config_json]
        if missing:
            raise ValueError(f"Missing required config fields: {missing}")

        return SFKBConfig(
            service_name=config_json.get("service_name", service_name),
            sf_account_creds=config_json["sf_account_creds"],
            domain=config_json["domain"],
            sf_kb_query=config_json["sf_kb_query"],
            s3_jsonl_key=config_json["s3_jsonl_key"],
            s3_bucket_name=config_json["S3_BUCKET_NAME"],
            aws_region=config_json.get("AWS_REGION", "us-west-2"),
            knowledge_base_id=config_json.get("knowledge_base_id"),
            data_source_id=config_json.get("data_source_id"),
        )

    def print(self):
        log.info("=== Salesforce KB Sync Configuration ===")
        log.info(f"  Service Name: {self.service_name}")
        log.info(f"  SF Domain: {self.domain}")
        log.info(f"  SF Credentials Secret: {self.sf_account_creds}")
        log.info(f"  S3 Bucket: {self.s3_bucket_name}")
        log.info(f"  S3 Key: {self.s3_jsonl_key}")
        log.info(f"  AWS Region: {self.aws_region}")
        log.info(f"  Query: {self.sf_kb_query[:80]}...")
        if self.knowledge_base_id:
            log.info(f"  Knowledge Base ID: {self.knowledge_base_id}")
        if self.data_source_id:
            log.info(f"  Data Source ID: {self.data_source_id}")
        log.info("=" * 40)


def get_salesforce_credentials(secret_name: str) -> Dict[str, str]:
    """
    Retrieve Salesforce credentials from AWS Secrets Manager.

    Expected secret format:
    {
        "username": "user@domain.com",
        "password": "password",
        "client_id": "consumer_key",
        "client_secret": "consumer_secret",
        "security_token": "token"  (optional)
    }
    """
    try:
        secret_value = get_secret(secret_name)
        if not secret_value:
            raise ValueError(f"Secret {secret_name} not found or empty")

        creds = json.loads(secret_value)
        required = ["username", "password", "client_id", "client_secret"]
        missing = [f for f in required if f not in creds]
        if missing:
            raise ValueError(f"Missing credential fields: {missing}")

        log.info(f"✓ Retrieved Salesforce credentials from {secret_name}")
        return creds

    except Exception as e:
        log.error(f"Failed to retrieve SF credentials: {e}")
        raise


def connect_to_salesforce(secret_name: str, domain: str) -> Salesforce:
    """
    Establish connection to Salesforce using simple-salesforce.

    Args:
        secret_name: Name of secret in Secrets Manager
        domain: Salesforce domain (e.g., 'test', 'login')

    Returns:
        Salesforce client instance
    """
    try:
        secret = get_salesforce_credentials(secret_name)
        username = secret['username']
        password = secret['password']
        client_id = secret.get('client_id')
        client_secret = secret.get('client_secret')
        security_token = secret.get('security_token')

        # Build connection kwargs - always include consumer key/secret
        kwargs = {
            'username': username,
            'password': password,
            'domain': domain,
            'consumer_key': client_id,
            'consumer_secret': client_secret
        }

        # Add security token as separate parameter if present
        if security_token:
            kwargs['security_token'] = security_token

        sf = Salesforce(**kwargs)
        log.info(f"✓ Connected to Salesforce (domain: {domain})")
        return sf

    except Exception as e:
        log.error(f"Salesforce connection failed: {e}")
        raise


def clean_html_content(html_text: str) -> str:
    """Extract clean text from HTML content."""
    if not html_text:
        return ""
    return BeautifulSoup(html_text, "lxml").get_text(strip=True)


def build_article_content(record: Dict[str, Any]) -> str:
    """Build structured article content from Salesforce record."""
    sections = []

    if record.get("Overview__c"):
        sections.append(f"Overview:\n{clean_html_content(record['Overview__c'])}")

    if record.get("Resolution__c"):
        sections.append(f"Resolution:\n{clean_html_content(record['Resolution__c'])}")

    if record.get("Applies_To__c"):
        sections.append(f"Applies To:\n{clean_html_content(record['Applies_To__c'])}")

    if record.get("Documentation_Text__c"):
        sections.append(f"Documentation:\n{clean_html_content(record['Documentation_Text__c'])}")

    return "\n\n".join(sections)


def build_article_metadata(record: Dict[str, Any]) -> Dict[str, Any]:
    """Build structured metadata for Bedrock KB index."""
    return {
        "doc_id": record.get("Id", ""),
        "source_url": record.get("Public_URL_Okta_Documentation_only__c", "").strip(),
        "title": record.get("Title", ""),
    }


def fetch_knowledge_articles(sf: Salesforce, soql_query: str) -> List[Dict[str, Any]]:
    """
    Execute SOQL query to fetch Knowledge Articles from Salesforce.

    Returns:
        List of article records
    """
    log.info("Executing SOQL query...")
    start_time = time.time()

    try:
        result = sf.query_all(soql_query)
        elapsed = time.time() - start_time

        total_size = result.get("totalSize", 0)
        records = result.get("records", [])

        log.info(f"✓ Retrieved {total_size} articles in {elapsed:.2f}s")
        return records

    except Exception as e:
        log.error(f"SOQL query failed: {e}")
        raise


def convert_to_bedrock_format(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Convert Salesforce records to Bedrock KB format with separate metadata.

    Returns:
        List of dicts with 'content' and 'metadata' keys (metadata will be in separate file)
    """
    log.info("Converting articles to Bedrock KB format...")
    article_data = []
    skipped_count = 0

    for record in records:
        public_url = record.get("Public_URL_Okta_Documentation_only__c", "").strip()

        # Filter: Only support.okta.com URLs
        if "https://support.okta.com" not in public_url:
            skipped_count += 1
            continue

        content = build_article_content(record)

        # Skip articles with no content
        if not content.strip():
            skipped_count += 1
            continue

        metadata = build_article_metadata(record)

        # Store content and metadata separately (will be written to separate files)
        article_data.append({
            "content": content,
            "metadata": metadata,
        })

    log.info(f"✓ Converted {len(article_data)} articles (skipped {skipped_count})")
    return article_data


def write_individual_jsonl_files(data: List[Dict[str, Any]], local_dir: str) -> List[str]:
    """
    Write individual JSONL files and separate metadata files (web crawler format).

    Creates TWO files per article:
    - {doc_id}.jsonl: content only (AMAZON_BEDROCK_TEXT_CHUNK)
    - {doc_id}.jsonl.metadata.json: custom metadata ({"metadataAttributes": {...}})

    Returns:
        List of ALL file paths created (both content and metadata files)
    """
    if not os.path.exists(local_dir):
        os.makedirs(local_dir)

    log.info(f"Writing {len(data)} articles as separate content + metadata files to {local_dir}")

    file_paths = []
    for article in data:
        doc_id = article["metadata"].get("doc_id", "unknown")

        # 1. Write content file (.jsonl) - content only, no metadata
        content_file = os.path.join(local_dir, f"{doc_id}.jsonl")
        with open(content_file, "w", encoding="utf-8") as f:
            content_data = {"AMAZON_BEDROCK_TEXT_CHUNK": article["content"]}
            f.write(json.dumps(content_data, ensure_ascii=False) + "\n")
        file_paths.append(content_file)

        # 2. Write metadata file (.jsonl.metadata.json) - web crawler format
        metadata_file = os.path.join(local_dir, f"{doc_id}.jsonl.metadata.json")
        with open(metadata_file, "w", encoding="utf-8") as f:
            # Use web crawler metadata format: {"metadataAttributes": {...}}
            metadata_wrapper = {"metadataAttributes": article["metadata"]}
            json.dump(metadata_wrapper, f, ensure_ascii=False, indent=2)
        file_paths.append(metadata_file)

    total_size_mb = sum(os.path.getsize(fp) for fp in file_paths) / (1024 * 1024)
    log.info(f"✓ Created {len(file_paths)} files ({len(data)} articles × 2): {total_size_mb:.2f} MB total")

    return file_paths


def upload_files_to_s3(file_paths: List[str], bucket: str, s3_prefix: str, region: str, max_workers: int = 50) -> None:
    """
    Upload multiple files to S3 in parallel.

    Args:
        file_paths: List of local file paths to upload
        bucket: S3 bucket name
        s3_prefix: S3 prefix/folder
        region: AWS region
        max_workers: Number of parallel upload threads (default: 50)
    """
    log.info(f"Uploading {len(file_paths)} files to s3://{bucket}/{s3_prefix} (parallel: {max_workers} workers)")

    start_time = time.time()
    uploaded = 0
    failed = 0

    def upload_single_file(file_path: str) -> tuple[bool, str]:
        """Upload a single file and return success status."""
        filename = os.path.basename(file_path)
        try:
            s3_client = boto3.client("s3", region_name=region)
            s3_key = f"{s3_prefix.rstrip('/')}/{filename}"

            # Set Content-Type based on file extension
            if filename.endswith(".metadata.json"):
                content_type = "application/json"
            else:
                content_type = "application/x-ndjson"

            s3_client.upload_file(
                file_path,
                bucket,
                s3_key,
                ExtraArgs={"ContentType": content_type},
            )
            return True, filename
        except Exception as e:
            return False, f"{filename}: {e}"

    try:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all upload tasks
            futures = {executor.submit(upload_single_file, fp): fp for fp in file_paths}

            # Process completed uploads
            for future in as_completed(futures):
                success, result = future.result()
                if success:
                    uploaded += 1
                else:
                    failed += 1
                    log.warning(f"Upload failed: {result}")

                # Progress update every 500 files
                if uploaded % 500 == 0:
                    elapsed = time.time() - start_time
                    rate = uploaded / elapsed if elapsed > 0 else 0
                    log.info(f"  Uploaded {uploaded}/{len(file_paths)} files ({rate:.1f} files/sec, {elapsed:.1f}s elapsed)")

        elapsed = time.time() - start_time
        rate = uploaded / elapsed if elapsed > 0 else 0

        if failed > 0:
            log.warning(f"✓ Uploaded {uploaded} files, {failed} failed in {elapsed:.1f}s ({rate:.1f} files/sec)")
        else:
            log.info(f"✓ Uploaded all {uploaded} files to S3 successfully in {elapsed:.1f}s ({rate:.1f} files/sec)")

    except Exception as e:
        log.error(f"S3 parallel upload failed: {e}")
        raise


def trigger_kb_ingestion(knowledge_base_id: str, data_source_id: str, region: str) -> None:
    """Trigger Bedrock Knowledge Base ingestion job."""
    log.info("Triggering KB ingestion job...")

    try:
        client = bedrock_agent()
        response = client.start_ingestion_job(
            knowledgeBaseId=knowledge_base_id,
            dataSourceId=data_source_id,
        )

        ingestion_job = response.get("ingestionJob", {})
        job_id = ingestion_job.get("ingestionJobId")
        status = ingestion_job.get("status")

        log.info(f"✓ Ingestion job started: {job_id} (status: {status})")

    except Exception as e:
        log.error(f"Failed to trigger ingestion: {e}")
        raise


def main():
    """Main entry point for Salesforce KB sync script."""
    parser = argparse.ArgumentParser(
        description="Sync Salesforce Knowledge Articles to Bedrock KB",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    parser.add_argument(
        "--service-name",
        type=str,
        default="salesforce-kb-retriever",
        help="Service name for SSM parameter lookup (default: salesforce-kb-retriever)",
    )
    parser.add_argument(
        "--environment",
        type=str,
        choices=["dev", "uat", "prod"],
        help="Environment (dev/uat/prod). Auto-detected from ENVIRONMENT env var if not provided.",
    )
    parser.add_argument(
        "--trigger-ingestion",
        action="store_true",
        help="Trigger KB ingestion job after upload",
    )
    parser.add_argument(
        "--local-output",
        type=str,
        default="/tmp/salesforce_kb_articles.jsonl",
        help="Local path for JSONL output (default: /tmp/salesforce_kb_articles.jsonl)",
    )
    parser.add_argument(
        "--domain",
        type=str,
        help="Override Salesforce domain (e.g., okta.my, test, login). Uses SSM config if not provided.",
    )
    parser.add_argument(
        "--sf-creds-secret",
        type=str,
        help="Override Salesforce credentials secret name. Uses SSM config if not provided.",
    )

    args = parser.parse_args()

    try:
        # Load configuration from SSM
        config = SFKBConfig.from_ssm(args.service_name, args.environment)

        # Override domain if provided via CLI
        if args.domain:
            config.domain = args.domain
            log.info(f"Overriding domain from CLI: {args.domain}")

        # Override SF credentials secret if provided via CLI
        if args.sf_creds_secret:
            config.sf_account_creds = args.sf_creds_secret
            log.info(f"Overriding SF credentials secret from CLI: {args.sf_creds_secret}")

        config.print()

        # Initialize Env singleton for AWS clients
        Env.set_current(dict_env={"aws_region": config.aws_region})

        # Connect to Salesforce
        sf = connect_to_salesforce(config.sf_account_creds, config.domain)

        # Fetch Knowledge Articles
        records = fetch_knowledge_articles(sf, config.sf_kb_query)

        # Convert to Bedrock format
        jsonl_data = convert_to_bedrock_format(records)

        if not jsonl_data:
            log.warning("No articles to upload. Exiting.")
            sys.exit(0)

        # Write individual JSONL files
        local_dir = os.path.dirname(args.local_output) or "/tmp"
        file_paths = write_individual_jsonl_files(jsonl_data, local_dir)

        # Upload all files to S3
        s3_prefix = os.path.dirname(config.s3_jsonl_key) or "sf-external-kb"
        upload_files_to_s3(
            file_paths,
            config.s3_bucket_name,
            s3_prefix,
            config.aws_region,
        )

        # Trigger ingestion if requested
        if args.trigger_ingestion:
            if not config.knowledge_base_id or not config.data_source_id:
                log.error(
                    "Cannot trigger ingestion: knowledge_base_id and data_source_id "
                    "must be set in SSM config"
                )
                sys.exit(1)

            trigger_kb_ingestion(
                config.knowledge_base_id,
                config.data_source_id,
                config.aws_region,
            )

        log.info("✅ Salesforce KB sync completed successfully")
        sys.exit(0)

    except ValueError as e:
        log.error(f"Configuration error: {e}")
        sys.exit(1)

    except Exception as e:
        log.error(f"Sync failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
