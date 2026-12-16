"""
Document utilities for link conversion and document formatting.

This module provides utilities for converting various document URIs
(S3, Salesforce, Google Drive) to their appropriate public URLs.
"""
import os
import logging
import urllib.parse
import asyncio
import boto3
from boto3.dynamodb.conditions import Attr

logger = logging.getLogger(__name__)


class DocumentLinkConverter:
    """
    Utility class for converting document URIs to public links.

    Handles conversion of:
    - S3 URIs to Google Drive links (via DynamoDB lookup)
    - Salesforce case IDs to Lightning URLs
    - Pass-through for other URI types
    """

    @staticmethod
    async def get_drive_link(link: str) -> str:
        """
        Converts S3 link to Google Drive public URL.

        Args:
            link: S3 URI (URL encoded) to convert

        Returns:
            str: Google Drive public URL or fallback URL

        Process:
            1. URL decode the S3 link
            2. Extract filename from the link
            3. Query DynamoDB for the file's Google Drive link
            4. Return Google Drive link or fallback
        """
        try:
            # URL decode the link
            link = urllib.parse.unquote(link)
            logger.debug(f"Decoded link: {link}")

            # Extract filename from the link
            file_name = link.split("/")[-1]
            if file_name.split(".")[-1] == "xml":
                file_name = link.split("/")[-2]

            logger.debug(f"Extracted filename: {file_name}")

            # Get DynamoDB table name from environment
            table_name = os.environ.get("Google_drive_dynamodb")
            if not table_name:
                logger.warning("Google_drive_dynamodb env var not set; returning default link")
                return "https://drive.google.com/"

            # Get region from environment or default to us-west-2
            region = os.environ.get('AWS_REGION', 'us-west-2')

            # Query DynamoDB for file_id (run in thread to avoid blocking)
            def _query_dynamodb():
                table = boto3.resource('dynamodb', region_name=region).Table(table_name)
                return table.scan(
                    FilterExpression=Attr('file_name').contains(file_name)
                )

            response = await asyncio.to_thread(_query_dynamodb)
            items = response.get('Items', [])
            if items and len(items) > 0 and 'link' in items[0]:
                drive_link = items[0]['link']
                logger.info(f"Successfully converted S3 link to Google Drive: {drive_link}")
                return drive_link
            else:
                logger.warning(
                    f"No matching file found in DynamoDB or link missing. "
                    f"File name: {file_name}"
                )
                return "https://drive.google.com/"

        except Exception as e:
            logger.error(f"Error converting S3 link to Google Drive: {e}")
            return "https://drive.google.com/"

    @staticmethod
    async def convert_uri_to_link(uri: str, title: str = "") -> str:
        """
        Converts document URI to appropriate public link based on source type.

        Args:
            uri: Document URI to convert
            title: Document title (optional, for logging)

        Returns:
            str: Converted public link or original URI

        Handles:
            - Salesforce case URIs (starting with '500') -> Lightning URLs
            - S3 URIs (containing S3_bucket_url) -> Google Drive links
            - Other URIs -> Pass-through unchanged
        """
        try:
            # Handle Salesforce case URIs
            if uri.startswith('500'):
                salesforce_url = f"https://okta.lightning.force.com/lightning/r/Case/{uri}/view"
                logger.info(f"Converted Salesforce case URI: {uri} -> {salesforce_url}")
                return salesforce_url

            # Handle S3 URIs (convert to Google Drive)
            s3_bucket_url = os.environ.get('S3_bucket_url')
            if s3_bucket_url and s3_bucket_url in uri:
                drive_link = await DocumentLinkConverter.get_drive_link(uri)
                logger.info(f"Converted S3 URI to Google Drive for: {title}")
                return drive_link

            # Pass through other URIs unchanged
            logger.debug(f"Using original URI for: {title}")
            return uri

        except Exception as e:
            logger.error(f"Error converting URI '{uri}': {e}. Using original URI.")
            return uri
