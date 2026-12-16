"""
Document link conversion utilities.

Converts internal document URIs (S3, Salesforce case IDs) to user-facing
public links (Google Drive, Salesforce Lightning).

"""

import asyncio
import logging
import os
import re
import urllib.parse
from typing import Any, Dict, List

import boto3
from boto3.dynamodb.conditions import Key

logger = logging.getLogger(__name__)


class DocumentLinkConverter:
    """Convert document URIs to public links based on source type.

    Handles:
      - Salesforce case IDs (starting with '500') → Lightning URLs
      - S3 URIs (matching S3_BUCKET_URL) → Google Drive links via DynamoDB
      - All other URIs pass through unchanged
    """

    @staticmethod
    async def convert_uri_to_link(uri: str, title: str = "") -> str:
        """Convert a single document URI to its public-facing link.

        Args:
            uri: Raw document URI from Kendra.
            title: Document title (used only for logging).

        Returns:
            Converted public link, or the original URI on any error.
        """
        try:
            # Salesforce case URIs always start with '500'
            if uri.startswith("500"):
                sf_url = f"https://okta.lightning.force.com/lightning/r/Case/{uri}/view"
                logger.info(f"Converted Salesforce case URI → {sf_url}")
                return sf_url

            # ServiceNow KB article numbers (e.g. KB0013685)
            if re.match(r'^KB\d+$', uri):
                snow_url = f"https://okta.service-now.com/kb_view.do?sysparm_article={uri}"
                logger.info(f"Converted KB article number → {snow_url}")
                return snow_url

            # S3 URIs → Google Drive (via DynamoDB lookup)
            s3_bucket_url = os.environ.get("S3_BUCKET_URL",
                                          os.environ.get("S3_bucket_url", ""))
            if s3_bucket_url and s3_bucket_url in uri:
                drive_link = await DocumentLinkConverter._get_drive_link(uri)
                logger.info(f"Converted S3 URI to Google Drive for: {title}")
                return drive_link

            logger.debug(f"Using original URI for: {title}")
            return uri

        except Exception as e:
            logger.error(f"Error converting URI '{uri}': {e}. Using original URI.")
            return uri

    # ------------------------------------------------------------------
    # S3 → Google Drive (DynamoDB lookup)
    # ------------------------------------------------------------------

    @staticmethod
    async def _get_drive_link(link: str) -> str:
        """Resolve an S3 URI to its Google Drive public URL via DynamoDB.

        Process:
          1. URL-decode the S3 link
          2. Extract the filename (handle .xml wrapper → use parent dir)
          3. Scan DynamoDB for a matching ``file_name``
          4. Return the ``link`` field, or a fallback URL
        """
        try:
            decoded = urllib.parse.unquote(link)
            file_name = decoded.split("/")[-1]
            # XML wrapper files use the parent directory name
            if file_name.endswith(".xml"):
                file_name = decoded.split("/")[-2]

            table_name = os.environ.get("GOOGLE_DRIVE_DYNAMODB_TABLE",
                                        os.environ.get("Google_drive_dynamodb", ""))
            if not table_name:
                logger.warning("GOOGLE_DRIVE_DYNAMODB_TABLE not set; returning fallback")
                return "https://drive.google.com/"
            region = os.environ.get("AWS_REGION", "us-west-2")

            def _query():
                table = boto3.resource("dynamodb", region_name=region).Table(table_name)
                return table.query(
                    IndexName="file_name",
                    KeyConditionExpression=Key("file_name").eq(file_name),
                    Limit=1,  # stops after first matching item
                )

            response = await asyncio.to_thread(_query)
            items = response.get("Items", [])
            if items and "link" in items[0]:
                return items[0]["link"]

            logger.warning(f"No DynamoDB match for file_name={file_name}")
            return "https://drive.google.com/"

        except Exception as e:
            logger.error(f"Error resolving Google Drive link: {e}")
            return "https://drive.google.com/"

    # ------------------------------------------------------------------
    # Batch helper — convert URIs for a list of result documents
    # ------------------------------------------------------------------

    @staticmethod
    async def convert_document_uris(documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Convert ``uri`` fields in a list of result documents (in-place).

        Runs conversions concurrently via ``asyncio.gather`` for speed.

        Args:
            documents: Final result documents (each must have a ``uri`` key).

        Returns:
            The same list with ``uri`` values replaced by public links.
        """
        if not documents:
            return documents

        s3_bucket_url = os.environ.get("S3_BUCKET_URL",
                                      os.environ.get("S3_bucket_url", ""))
        # Quick check: if no S3 bucket configured, only Salesforce conversion
        # is possible.  Skip the batch entirely when nothing to convert.
        needs_conversion = any(
            d.get("uri", "").startswith("500")
            or re.match(r'^KB\d+$', d.get("uri", ""))
            or (s3_bucket_url and s3_bucket_url in d.get("uri", ""))
            for d in documents
        )
        if not needs_conversion:
            return documents

        async def _convert_one(doc: Dict[str, Any]) -> None:
            uri = doc.get("uri", "")
            title = doc.get("title", "")
            doc["uri"] = await DocumentLinkConverter.convert_uri_to_link(uri, title)

        await asyncio.gather(*[_convert_one(d) for d in documents])
        return documents
