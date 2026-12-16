#!/usr/bin/env python3
"""
Manual report upload command for CI/CD and local workflows.

Every upload is placed under a fixed key structure so reports can be
discovered by a centralized dashboard::

    PROJECT_NAME/TEST_ENV/TEST_CATEGORY/TIMESTAMP/<file(s)>

--project-name/--test-env/--test-category are each normalized to a single
underscore-only path segment (any run of non-alphanumeric characters, e.g.
whitespace, '/', '\\', '-', collapses to '_') so a value can never smuggle
in extra path nesting. --test-category defaults to "default_tests" when
omitted.

Example::

    python -m tdi_ai_testing.tools.upload_report_to_s3 \
        --directory reports \
        --bucket my-s3-bucket \
        --project-name okta_one \
        --test-env uat \
        --test-category smoke_test \
        --timestamp 2026-03-09T13:30:19.061Z \
        --main-report SmokeTest_ExpenseBot_UAT_2026-03-09T13:30:19.061Z.html \
        --cloudfront-secret-name Test_Automation_Cloudfront
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
from pathlib import Path
import sys
from typing import Any, Dict, List

import boto3
from botocore.signers import CloudFrontSigner
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from tdi_ai_testing.utils.report_publisher import upload_file_to_s3_with_result


def _utc_timestamp_millis() -> str:
    now = dt.datetime.now(dt.timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S") + f".{int(now.microsecond/1000):03d}Z"


def _clean_path_part(value: str | None) -> str:
    if not value:
        return ""
    return value.strip().strip("/")


def _join_s3_prefix(*parts: str) -> str:
    return "/".join(part for part in (_clean_path_part(p) for p in parts) if part)


def _normalize_path_segment(value: str) -> str:
    """Coerce to str and force a single, underscore-only path segment.

    Used as an argparse ``type=`` for --project-name/--test-env/--test-category so
    a value can never smuggle in extra '/' nesting (e.g. "okta-one/workday/batch_1")
    or other special characters — anything that isn't alphanumeric collapses to a
    single '_' instead of being rejected.
    """
    text = re.sub(r"[^a-zA-Z0-9]+", "_", str(value).strip()).strip("_")
    if not text:
        raise argparse.ArgumentTypeError(f"invalid path segment: {value!r}")
    return text


_SKIP_FILENAMES = {".gitkeep", ".gitignore", ".DS_Store"}


def _iter_files(directory: Path) -> List[Path]:
    return sorted(
        path for path in directory.rglob("*")
        if path.is_file() and path.name not in _SKIP_FILENAMES
    )


def _load_cloudfront_config_from_secret(secret_name: str, region: str) -> Dict[str, Any]:
    client = boto3.client("secretsmanager", region_name=region)
    response = client.get_secret_value(SecretId=secret_name)
    secret_string = response.get("SecretString")
    if not secret_string:
        raise ValueError(f"Secret '{secret_name}' does not contain SecretString")
    data = json.loads(secret_string)

    required = [
        "cloudfront-private-key",
        "cloudfront-public-key-id",
        "distribution-domain-name",
    ]
    missing = [k for k in required if not data.get(k)]
    if missing:
        raise ValueError(f"Secret '{secret_name}' missing required keys: {', '.join(missing)}")

    expire_days = int(data.get("expire-after-days", 30))
    return {
        "private_key_pem": str(data["cloudfront-private-key"]).replace("\\n", "\n"),
        "public_key_id": str(data["cloudfront-public-key-id"]).strip(),
        "distribution_domain": str(data["distribution-domain-name"]).strip().strip("/"),
        "expire_days": expire_days,
    }


def _cloudfront_rsa_signer_from_pem(private_key_pem: str):
    private_key = serialization.load_pem_private_key(private_key_pem.encode("utf-8"), password=None)

    def _rsa_signer(message: bytes) -> bytes:
        return private_key.sign(message, padding.PKCS1v15(), hashes.SHA1())

    return _rsa_signer


def generate_cloudfront_signed_url(
    object_key: str,
    secret_name: str,
    region: str,
) -> Dict[str, Any]:
    cfg = _load_cloudfront_config_from_secret(secret_name=secret_name, region=region)
    cf_signer = CloudFrontSigner(cfg["public_key_id"], _cloudfront_rsa_signer_from_pem(cfg["private_key_pem"]))

    url = f"https://{cfg['distribution_domain']}/{object_key.lstrip('/')}"
    expires_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=int(cfg["expire_days"]))
    signed_url = cf_signer.generate_presigned_url(url=url, date_less_than=expires_at)

    return {
        "cloudfront_domain": cfg["distribution_domain"],
        "expires_at_utc": expires_at.isoformat(),
        "signed_url": signed_url,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Upload report artifact(s) to S3 and optionally generate CloudFront signed URL")
    parser.add_argument("--file", help="Single local report path to upload")
    parser.add_argument("--directory", help="Directory to upload recursively (all artifacts)")
    parser.add_argument("--bucket", required=True, help="Destination S3 bucket")

    parser.add_argument(
        "--project-name",
        required=True,
        type=_normalize_path_segment,
        help="Project path segment, e.g. okta_one, external_cs",
    )
    parser.add_argument(
        "--test-env",
        required=True,
        type=_normalize_path_segment,
        help="Environment path segment, e.g. uat",
    )
    parser.add_argument(
        "--test-category",
        default="default_tests",
        type=_normalize_path_segment,
        help="Test category path segment, e.g. smoke_test (default: default_tests)",
    )
    parser.add_argument("--timestamp", help="Run timestamp path segment; auto-generated if omitted")
    parser.add_argument("--report-name", help="Base report name used when --main-report not provided")
    parser.add_argument("--main-report", help="Main HTML report filename under directory, used for CloudFront link")

    parser.add_argument("--cloudfront-secret-name", help="Secrets Manager secret containing CloudFront signing config")
    parser.add_argument("--region", default=os.getenv("AWS_REGION", "us-west-2"), help="AWS region for Secrets Manager")
    parser.add_argument("--output-json", help="Write result JSON to this file path")
    parser.add_argument("--dry-run", action="store_true", help="Print planned operations only, no upload/signing")
    return parser


def main() -> int:
    args = build_parser().parse_args()

    if not args.file and not args.directory:
        raise SystemExit("Either --file or --directory is required")

    if args.file and args.directory:
        raise SystemExit("Use either --file or --directory, not both")

    test_timestamp = args.timestamp or _utc_timestamp_millis()
    run_prefix = _join_s3_prefix(args.project_name, args.test_env, args.test_category, test_timestamp)

    result: Dict[str, Any] = {
        "mode": "directory" if args.directory else "file",
        "success": False,
        "bucket": args.bucket,
    }

    if args.file:
        object_key = _join_s3_prefix(run_prefix, Path(args.file).name)

        if args.dry_run:
            result.update(
                {
                    "success": True,
                    "planned": True,
                    "file": args.file,
                    "object_key": object_key,
                }
            )
        else:
            upload_result = upload_file_to_s3_with_result(
                file_path=args.file,
                category=args.test_category,
                bucket_name=args.bucket,
                object_key=object_key,
            )
            result.update(upload_result)

            uploaded_key = upload_result.get("object_key")
            if uploaded_key and args.cloudfront_secret_name and upload_result.get("success"):
                try:
                    cf = generate_cloudfront_signed_url(
                        object_key=uploaded_key,
                        secret_name=args.cloudfront_secret_name,
                        region=args.region,
                    )
                    result["cloudfront_signed_url"] = cf.get("signed_url")
                    result["cloudfront"] = cf
                except Exception as exc:
                    result["cloudfront"] = {"error": str(exc)}

    else:
        reports_dir = Path(args.directory).resolve()
        if not reports_dir.exists() or not reports_dir.is_dir():
            raise SystemExit(f"Directory not found: {reports_dir}")

        files = _iter_files(reports_dir)
        uploads: List[Dict[str, Any]] = []
        success_count = 0

        for file_path in files:
            rel = file_path.relative_to(reports_dir).as_posix()
            object_key = _join_s3_prefix(run_prefix, rel)

            if args.dry_run:
                uploads.append(
                    {
                        "local_path": str(file_path),
                        "object_key": object_key,
                        "success": True,
                        "planned": True,
                    }
                )
                success_count += 1
            else:
                upload_result = upload_file_to_s3_with_result(
                    file_path=str(file_path),
                    category=args.test_category,
                    bucket_name=args.bucket,
                    object_key=object_key,
                )
                uploads.append(upload_result)
                if upload_result.get("success"):
                    success_count += 1

        main_report = args.main_report or (f"{args.report_name}.html" if args.report_name else None)
        main_object_key = _join_s3_prefix(run_prefix, main_report) if main_report else None

        cloudfront = None
        if main_object_key and args.cloudfront_secret_name and not args.dry_run:
            try:
                cloudfront = generate_cloudfront_signed_url(
                    object_key=main_object_key,
                    secret_name=args.cloudfront_secret_name,
                    region=args.region,
                )
            except Exception as exc:
                cloudfront = {"error": str(exc)}

        result.update(
            {
                "success": success_count == len(files),
                "reports_directory": str(reports_dir),
                "uploaded_count": success_count,
                "total_count": len(files),
                "run_prefix": run_prefix,
                "test_timestamp": test_timestamp,
                "main_report": main_report,
                "main_object_key": main_object_key,
                "uploads": uploads,
                "cloudfront_signed_url": (cloudfront or {}).get("signed_url") if cloudfront else None,
                "cloudfront": cloudfront,
            }
        )

    if args.output_json:
        out_path = Path(args.output_json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    print(json.dumps(result, indent=2))
    return 0 if result.get("success") else 1


if __name__ == "__main__":
    sys.exit(main())
