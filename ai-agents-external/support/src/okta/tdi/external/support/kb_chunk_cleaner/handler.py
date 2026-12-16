"""
AWS Lambda handler for Bedrock Knowledge Base POST_CHUNKING transformation.

Input format from Bedrock (via S3):
{
    "s3Uri": "s3://bucket/prefix/input.json",
    "s3OutputUri": "s3://bucket/prefix/output/"
}

Input file contains:
{
    "bucketName": "...",
    "fileContents": [
        {
            "id": "chunk-123",
            "originalFileLocation": {"type": "S3", "uri": "s3://..."},
            "chunkContent": "text here..."
        }
    ]
}

Output format:
{
    "fileContents": [
        {
            "id": "chunk-123",
            "originalFileLocation": {...},
            "chunkContent": "cleaned text..."
        }
    ]
}
"""

import json
import os
import boto3
import logging
from datetime import datetime
from typing import Dict, Any

from bedrock_chunk_cleaner.cleaner import ChunkCleaner
from bedrock_chunk_cleaner.config import (
    load_blocklist, get_stop_words, get_config_for_domain
)

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client('s3')

# Our persistent S3 bucket for archiving input/output chunks
ARCHIVE_BUCKET = os.environ.get('ARCHIVE_BUCKET', '')


def download_from_s3(s3_uri: str) -> Dict[str, Any]:
    """Download and parse JSON from S3."""
    if not s3_uri.startswith('s3://'):
        raise ValueError(f"Invalid S3 URI: {s3_uri}")

    parts = s3_uri[5:].split('/', 1)
    bucket = parts[0]
    key = parts[1] if len(parts) > 1 else ''

    logger.info(f"Downloading from s3://{bucket}/{key}")

    response = s3.get_object(Bucket=bucket, Key=key)
    content = response['Body'].read().decode('utf-8')
    return json.loads(content)


def upload_to_s3(s3_output_uri: str, data: Dict[str, Any], original_filename: str) -> str:
    """Upload JSON to S3 output location."""
    if not s3_output_uri.endswith('/'):
        s3_output_uri += '/'

    output_key = f"{s3_output_uri}{original_filename}"

    if not output_key.startswith('s3://'):
        raise ValueError(f"Invalid S3 output URI: {output_key}")

    parts = output_key[5:].split('/', 1)
    bucket = parts[0]
    key = parts[1] if len(parts) > 1 else ''

    logger.info(f"Uploading to s3://{bucket}/{key}")

    s3.put_object(
        Bucket=bucket,
        Key=key,
        Body=json.dumps(data, ensure_ascii=False).encode('utf-8'),
        ContentType='application/json'
    )

    return f"s3://{bucket}/{key}"


def archive_to_s3(batch_key: str, data: Dict[str, Any], stage: str, ingestion_job_id: str) -> None:
    """
    Archive input or output batch data to our persistent S3 bucket.

    Args:
        batch_key: Original S3 key from Bedrock's intermediate bucket
        data: The batch data (input or cleaned output)
        stage: 'input' or 'output'
        ingestion_job_id: Bedrock ingestion job ID for organizing archives
    """
    if not ARCHIVE_BUCKET:
        return

    date_str = datetime.utcnow().strftime('%Y-%m-%d')
    batch_filename = batch_key.split('/')[-1]
    archive_key = f"kb-chunk-cleaner/{date_str}/{ingestion_job_id}/{stage}/{batch_filename}"

    try:
        s3.put_object(
            Bucket=ARCHIVE_BUCKET,
            Key=archive_key,
            Body=json.dumps(data, ensure_ascii=False).encode('utf-8'),
            ContentType='application/json'
        )
        logger.info(f"Archived {stage} to s3://{ARCHIVE_BUCKET}/{archive_key}")
    except Exception as e:
        logger.warning(f"Failed to archive {stage}: {e}")


def handle_bedrock_event(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Handle Bedrock Knowledge Base event format.

    Event structure:
    {
        "version": "1.0",
        "bucketName": "...",
        "knowledgeBaseId": "...",
        "dataSourceId": "...",
        "ingestionJobId": "...",
        "priorTask": "CHUNKING",
        "inputFiles": [
            {
                "fileMetadata": {},
                "contentBatches": [{"key": "s3-key-to-chunks.JSON"}],
                "originalFileLocation": {"type": "WEB", "web_location": {"url": "..."}}
            }
        ]
    }
    """
    bucket_name = event['bucketName']
    input_files = event['inputFiles']
    ingestion_job_id = event.get('ingestionJobId', 'unknown')

    blocklist = load_blocklist()
    stop_words = get_stop_words()

    output_files = []

    for input_file in input_files:
        original_location = input_file.get('originalFileLocation', {})
        source_url = ""
        if original_location.get('type') == 'WEB':
            source_url = original_location.get('web_location', {}).get('url', '')

        config = get_config_for_domain(source_url)

        domain_key = "developer.okta.com" if "developer.okta.com" in source_url else \
                     "help.okta.com" if "help.okta.com" in source_url else \
                     "other"

        logger.info(f"Processing file from {domain_key}: {source_url[:100] if source_url else 'no URL'}")

        processed_batches = []

        for content_batch in input_file['contentBatches']:
            batch_key = content_batch['key']

            logger.info(f"Processing batch: {batch_key}")
            response = s3.get_object(Bucket=bucket_name, Key=batch_key)
            batch_data = json.loads(response['Body'].read().decode('utf-8'))

            # Archive raw input to our persistent S3 bucket
            archive_to_s3(batch_key, batch_data, "input", ingestion_job_id)

            file_contents = batch_data.get('fileContents', [])
            cleaned_chunks = []
            stats = {
                "total_chunks": len(file_contents),
                "chunks_kept": 0,
                "chunks_dropped": 0,
                "sentences_dropped": 0,
            }

            cleaner = ChunkCleaner(blocklist, stop_words, config)

            for chunk in file_contents:
                chunk_id = chunk.get('id')
                chunk_text = chunk.get('contentBody', '')

                result = cleaner.clean_chunk(chunk_text)

                if result is None:
                    stats["chunks_dropped"] += 1
                    logger.debug(f"Dropped chunk {chunk_id}: too small after cleaning")
                else:
                    stats["chunks_kept"] += 1
                    stats["sentences_dropped"] += result["sentences_dropped"]

                    cleaned_chunks.append({
                        "id": chunk_id,
                        "originalFileLocation": original_location,
                        "contentBody": result["cleaned_text"]
                    })

            output_data = {
                "fileContents": cleaned_chunks
            }

            s3.put_object(
                Bucket=bucket_name,
                Key=batch_key,
                Body=json.dumps(output_data, ensure_ascii=False).encode('utf-8'),
                ContentType='application/json'
            )

            # Archive cleaned output to our persistent S3 bucket
            archive_to_s3(batch_key, output_data, "output", ingestion_job_id)

            logger.info(f"Processing complete: {stats}")
            logger.info(f"Drop rate: {stats['chunks_dropped']}/{stats['total_chunks']} ({stats['chunks_dropped']/max(stats['total_chunks'],1)*100:.1f}%)")
            logger.info(f"Domain: {domain_key}")

            processed_batches.append({"key": batch_key})

        output_files.append({
            "fileMetadata": input_file.get('fileMetadata', {}),
            "contentBatches": processed_batches,
            "originalFileLocation": input_file['originalFileLocation']
        })

    return {
        "version": "1.0",
        "outputFiles": output_files
    }


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Lambda handler for Bedrock POST_CHUNKING transformation.

    Supports two event formats:
    1. Test/Direct: {"s3Uri": "...", "s3OutputUri": "..."}
    2. Bedrock: {"version": "1.0", "bucketName": "...", "inputFiles": [...]}
    """
    try:
        logger.info(f"Received event: {json.dumps(event)[:500]}...")

        if 'inputFiles' in event:
            return handle_bedrock_event(event, context)

        input_uri = event.get('s3Uri')
        output_uri = event.get('s3OutputUri')

        if not input_uri or not output_uri:
            raise ValueError("Missing s3Uri or s3OutputUri in event")

        input_data = download_from_s3(input_uri)
        input_filename = input_uri.split('/')[-1]

        blocklist = load_blocklist()
        stop_words = get_stop_words()

        file_contents = input_data.get('fileContents', [])
        cleaned_chunks = []

        stats = {
            "total_chunks": len(file_contents),
            "chunks_kept": 0,
            "chunks_dropped": 0,
            "sentences_dropped": 0,
            "domains_processed": {},
        }

        for chunk in file_contents:
            chunk_id = chunk.get('id')
            chunk_text = chunk.get('chunkContent', '')
            original_location = chunk.get('originalFileLocation', {})

            source_url = ""
            if original_location.get('type') == 'WEB':
                source_url = original_location.get('web_location', {}).get('url', '')

            config = get_config_for_domain(source_url)

            domain_key = "developer.okta.com" if "developer.okta.com" in source_url else \
                         "help.okta.com" if "help.okta.com" in source_url else \
                         "other"
            stats["domains_processed"][domain_key] = stats["domains_processed"].get(domain_key, 0) + 1

            cleaner = ChunkCleaner(blocklist, stop_words, config)
            result = cleaner.clean_chunk(chunk_text)

            if result is None:
                stats["chunks_dropped"] += 1
                logger.info(f"Dropped chunk {chunk_id} from {domain_key}: too small after cleaning")
            else:
                stats["chunks_kept"] += 1
                stats["sentences_dropped"] += result["sentences_dropped"]

                cleaned_chunks.append({
                    "id": chunk_id,
                    "originalFileLocation": original_location,
                    "chunkContent": result["cleaned_text"]
                })

        output_data = {
            "fileContents": cleaned_chunks
        }

        output_s3_uri = upload_to_s3(output_uri, output_data, input_filename)

        logger.info(f"Processing complete: {stats}")
        logger.info(f"Output written to: {output_s3_uri}")

        return {
            "statusCode": 200,
            "body": json.dumps({
                "message": "Chunks cleaned successfully",
                "stats": stats,
                "outputUri": output_s3_uri
            })
        }

    except Exception as e:
        logger.error(f"Error processing chunks: {e}", exc_info=True)
        return {
            "statusCode": 500,
            "body": json.dumps({
                "error": str(e)
            })
        }
