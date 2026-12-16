"""
S3 Helper — Reusable wrapper around common S3 operations.

Provides upload, download (fetch), existence-check, and delete operations
against any S3 bucket.

Credential resolution:
  1. ``load_dotenv(config/.env)`` is called to read environment variables.
  2. Region and AwsSSOProfileName are read from env vars.
  3. Code-level ``overrides`` dict can override any setting.
  4. Falls back to the default credential chain for CI/CD / EKS Pod Identity.

IMPORTANT: ``bucket_name`` is a **required parameter** on every method so
different jobs / tests never accidentally share the same bucket.

Usage:
    from framework.aws import S3Helper

    helper = S3Helper()
    helper.upload_file("my-bucket", "path/key.csv", "/local/file.csv")
"""

import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

import boto3
from boto3.exceptions import S3UploadFailedError
from botocore.exceptions import ClientError
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Resolve config/.env relative to the repo root (two levels up from this file)
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DOT_ENV_PATH = _REPO_ROOT / "config" / ".env"


class S3Helper:
    """Thin, reusable wrapper around common S3 operations."""

    def __init__(self, overrides: Optional[Dict[str, str]] = None):
        """
        Initialise the helper.

        Parameters
        ----------
        overrides : dict | None
            Optional key/value overrides.  Recognised keys:
            ``Region``, ``AwsSSOProfileName``.
        """
        # 1. Load config/.env → environment variables
        load_dotenv(dotenv_path=_DOT_ENV_PATH, override=False)

        # 2. Capture settings (Env Vars > Defaults)
        self.region: str = os.getenv("Region", os.getenv("AWS_REGION", "us-west-2"))
        self.profile: Optional[str] = os.getenv(
            "AwsSSOProfileName", os.getenv("AWS_PROFILE")
        )

        # 3. Apply code-level overrides
        self.overrides = overrides or {}
        if "Region" in self.overrides:
            self.region = self.overrides["Region"]
        if "AwsSSOProfileName" in self.overrides:
            self.profile = self.overrides["AwsSSOProfileName"]

        # 4. Build client
        self._client = self._build_client()

    # ------------------------------------------------------------------
    # Client factory
    # ------------------------------------------------------------------
    def _build_client(self):
        """Create a boto3 S3 client using profile (local) or default chain (CI/CD)."""
        if self._is_valid_profile(self.profile):
            logger.info("S3 client → Region: %s  Profile: %s", self.region, self.profile)
            session = boto3.Session(profile_name=self.profile, region_name=self.region)
        else:
            logger.info("S3 client → Region: %s  (default credentials)", self.region)
            session = boto3.Session(region_name=self.region)
        return session.client("s3")

    # ------------------------------------------------------------------
    # Upload
    # ------------------------------------------------------------------
    def upload_file(
        self,
        bucket_name: str,
        object_key: str,
        file_path: str,
        metadata: Optional[Dict[str, str]] = None,
        extra_args: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        Upload a local file to an S3 bucket.

        Returns
        -------
        bool
            *True* on success, *False* on failure.
        """
        try:
            upload_args = dict(extra_args or {})
            if metadata:
                upload_args["Metadata"] = metadata

            self._client.upload_file(
                Filename=file_path,
                Bucket=bucket_name,
                Key=object_key,
                ExtraArgs=upload_args if upload_args else None,
            )
            logger.info("Uploaded '%s' → s3://%s/%s", file_path, bucket_name, object_key)
            return True

        except (ClientError, S3UploadFailedError) as e:
            # boto3's high-level Client.upload_file() goes through S3Transfer, which wraps
            # API errors (NoSuchBucket, AccessDenied, etc.) in S3UploadFailedError — a plain
            # Exception subclass, NOT a ClientError. Catching only ClientError let every real
            # upload failure escape uncaught here and get mislabeled by callers upstream
            # (report_publisher.upload_file_to_s3 logs it as "credentials/profile unavailable"
            # regardless of the actual cause).
            logger.error("Upload failed: %s", e)
            return False

    # ------------------------------------------------------------------
    # Download (fetch)
    # ------------------------------------------------------------------
    def download_file(
        self,
        bucket_name: str,
        object_key: str,
        destination_path: str,
    ) -> bool:
        """
        Download an object from S3 to a local file.

        Returns
        -------
        bool
            *True* on success, *False* on failure.
        """
        try:
            self._client.download_file(
                Bucket=bucket_name,
                Key=object_key,
                Filename=destination_path,
            )
            logger.info("Downloaded s3://%s/%s → '%s'", bucket_name, object_key, destination_path)
            return True

        except ClientError as e:
            logger.error("Download failed: %s", e)
            return False

    # ------------------------------------------------------------------
    # Existence check
    # ------------------------------------------------------------------
    def check_file_exists(self, bucket_name: str, object_key: str) -> bool:
        """
        Check whether an object key exists in the bucket.

        Returns *True* if the object exists, *False* for 404.
        Raises on unexpected errors.
        """
        try:
            self._client.head_object(Bucket=bucket_name, Key=object_key)
            logger.info("Object exists: s3://%s/%s", bucket_name, object_key)
            return True

        except ClientError as e:
            error_code = int(e.response["Error"]["Code"])
            if error_code == 404:
                logger.info("Object does not exist: s3://%s/%s", bucket_name, object_key)
                return False
            raise

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------
    def delete_file(self, bucket_name: str, object_key: str) -> bool:
        """
        Delete an object from the bucket.

        Returns
        -------
        bool
            *True* on success, *False* on failure.
        """
        try:
            self._client.delete_object(Bucket=bucket_name, Key=object_key)
            logger.info("Deleted s3://%s/%s", bucket_name, object_key)
            return True

        except ClientError as e:
            logger.error("Delete failed: %s", e)
            return False

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _is_valid_profile(profile: Optional[str]) -> bool:
        """Return True if the profile string looks like a real SSO profile."""
        if not profile:
            return False
        if "${" in profile:
            return False
        if "jenkins" in profile.lower():
            return False
        return True
