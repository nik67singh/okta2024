"""
Integration tests — S3 upload, check, download, and cleanup via S3Helper.

Prerequisites:
  • config/.env has Region and AwsSSOProfileName
  • You are logged in via AWS SSO  (bash scripts/aws_login.sh)

BUCKET_NAME lives here, not in .env — each test suite owns its bucket.
These tests hit real AWS — no mocks.
"""

import logging
import os
import tempfile
import uuid

from tdi_ai_testing.aws.s3_helper import S3Helper

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger("S3Integration")

# ── Config ───────────────────────────────────────────────────────────────────
BUCKET_NAME = "tdi-ai-test-report-sample"

_RUN_ID = uuid.uuid4().hex[:8]
TEST_KEY = f"test-runs/{_RUN_ID}/sample-upload.txt"
TEST_CONTENT = f"Hello from S3Helper integration test — run {_RUN_ID}"


def test_upload_to_s3():
    """Scenario 1: Upload a local file to S3."""
    logger.info("--- TEST 1: UPLOAD TO S3 ---")

    helper = S3Helper()
    logger.info("Bucket  : %s", BUCKET_NAME)
    logger.info("Region  : %s", helper.region)
    logger.info("Profile : %s", helper.profile)
    logger.info("Key     : %s", TEST_KEY)

    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write(TEST_CONTENT)
        local_path = f.name

    try:
        success = helper.upload_file(
            bucket_name=BUCKET_NAME,
            object_key=TEST_KEY,
            file_path=local_path,
            metadata={"x-amz-meta-test-run": _RUN_ID},
        )
        if success:
            logger.info("✅ UPLOAD SUCCESS → s3://%s/%s", BUCKET_NAME, TEST_KEY)
        else:
            logger.error("❌ UPLOAD FAILED")
        assert success, "Upload to S3 failed"
    finally:
        os.unlink(local_path)


def test_check_file_exists_in_s3():
    """Scenario 2: Confirm the uploaded file exists."""
    logger.info("\n--- TEST 2: CHECK FILE EXISTS IN S3 ---")

    helper = S3Helper()
    exists = helper.check_file_exists(bucket_name=BUCKET_NAME, object_key=TEST_KEY)

    if exists:
        logger.info("✅ EXISTS: s3://%s/%s", BUCKET_NAME, TEST_KEY)
    else:
        logger.error("❌ NOT FOUND: s3://%s/%s", BUCKET_NAME, TEST_KEY)

    assert exists, "Uploaded file was not found in S3"


def test_fetch_from_s3():
    """Scenario 3: Download the file and verify its contents."""
    logger.info("\n--- TEST 3: FETCH FROM S3 ---")

    helper = S3Helper()

    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        download_path = f.name

    try:
        success = helper.download_file(
            bucket_name=BUCKET_NAME,
            object_key=TEST_KEY,
            destination_path=download_path,
        )
        if success:
            logger.info("✅ DOWNLOAD SUCCESS → %s", download_path)
        else:
            logger.error("❌ DOWNLOAD FAILED")
        assert success, "Download from S3 failed"

        with open(download_path, "r") as f:
            content = f.read()

        if content == TEST_CONTENT:
            logger.info("✅ CONTENT MATCHES: '%s'", content)
        else:
            logger.error("❌ CONTENT MISMATCH\n  expected: '%s'\n  got:      '%s'", TEST_CONTENT, content)

        assert content == TEST_CONTENT, "Downloaded content does not match uploaded content"
    finally:
        os.unlink(download_path)


def test_cleanup_s3():
    """Scenario 4: Delete the test object and confirm it's gone."""
    logger.info("\n--- TEST 4: CLEANUP ---")

    helper = S3Helper()
    deleted = helper.delete_file(bucket_name=BUCKET_NAME, object_key=TEST_KEY)

    if deleted:
        logger.info("✅ DELETED: s3://%s/%s", BUCKET_NAME, TEST_KEY)
    else:
        logger.error("❌ DELETE FAILED: %s", TEST_KEY)
    assert deleted, "Cleanup delete failed"

    still_exists = helper.check_file_exists(bucket_name=BUCKET_NAME, object_key=TEST_KEY)
    assert not still_exists, "Object still exists after delete"
    logger.info("✅ CONFIRMED: Object no longer exists after cleanup")


if __name__ == "__main__":
    test_upload_to_s3()
    test_check_file_exists_in_s3()
    test_fetch_from_s3()
    test_cleanup_s3()
