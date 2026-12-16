# =============================================================================
# S3 APPLICATION BUCKET
# =============================================================================
# Env level S3 bucket for storing runtime artifacts produced or consumed by the app.
# =============================================================================

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

locals {
  bucket_name = lower("${var.project_name}-${var.environment}-${data.aws_region.current.region}-${data.aws_caller_identity.current.account_id}")
}

#checkov:skip=CKV2_AWS_62:Event notifications not required for an app bucket
#checkov:skip=CKV_AWS_144:Cross-region replication not required for this deployment
resource "aws_s3_bucket" "app_bucket" {
  bucket = local.bucket_name

  lifecycle {
    prevent_destroy = true
  }

  tags = merge(var.common_tags, {
    Name    = lower("${var.project_name}-${var.environment}")
    Purpose = "Env level S3 bucket for storing runtime artifacts produced or consumed by the app"
  })
}

resource "aws_s3_bucket_versioning" "this" {
  bucket = aws_s3_bucket.app_bucket.id

  versioning_configuration {
    status = "Enabled"
  }
}

#checkov:skip=CKV_AWS_145:No customer-managed KMS key in this repo; SSE-S3 provides encryption at rest
resource "aws_s3_bucket_server_side_encryption_configuration" "this" {
  bucket = aws_s3_bucket.app_bucket.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
    bucket_key_enabled = true
  }

  lifecycle {
    # AWS returns blocked_encryption_types=["NONE"] in the API response but the provider
    # serialises it as [] — causes perpetual diff on every plan. Ignore to suppress noise.
    ignore_changes = [rule]
  }
}

resource "aws_s3_bucket_public_access_block" "this" {
  bucket = aws_s3_bucket.app_bucket.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

data "aws_iam_policy_document" "this" {
  statement {
    sid    = "DenyNonTLSAccess"
    effect = "Deny"

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    actions = ["s3:*"]

    resources = [
      aws_s3_bucket.app_bucket.arn,
      "${aws_s3_bucket.app_bucket.arn}/*",
    ]

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "this" {
  bucket     = aws_s3_bucket.app_bucket.id
  depends_on = [aws_s3_bucket_public_access_block.this]
  policy     = data.aws_iam_policy_document.this.json
}
