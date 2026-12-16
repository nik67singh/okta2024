data "aws_cloudfront_cache_policy" "this" {
  name = "Managed-CachingDisabled"
}

# Forwards all viewer headers/cookies/query strings except the Host header.
# API GW uses its own domain, not the viewer's.
data "aws_cloudfront_origin_request_policy" "all_viewer_except_host_header" {
  name = "Managed-AllViewerExceptHostHeader"
}

# =============================================================================
# S3 bucket policy — grants CloudFront OAC read access to the origin bucket
# =============================================================================
data "aws_s3_bucket" "origin_bucket" {
  count  = var.origin_bucket_name != "" ? 1 : 0
  bucket = var.origin_bucket_name
}

data "aws_s3_bucket_policy" "current_origin_bucket_policy" {
  count  = var.origin_bucket_name != "" ? 1 : 0
  bucket = var.origin_bucket_name
}

data "aws_iam_policy_document" "updated_origin_policy_document" {
  count                   = var.origin_bucket_name != "" ? 1 : 0
  source_policy_documents = [data.aws_s3_bucket_policy.current_origin_bucket_policy[0].policy]
  statement {
    sid    = "CFOriginAccess"
    effect = "Allow"

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    actions = ["s3:GetObject"]

    resources = ["${data.aws_s3_bucket.origin_bucket[0].arn}/*"]

    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.this.arn]
    }
  }
}
