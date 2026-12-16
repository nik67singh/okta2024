# CloudFront Origin Access Control — keeps the S3 bucket private; CloudFront
# signs requests to S3 with sigv4 rather than relying on a public bucket ACL.
resource "aws_cloudfront_origin_access_control" "reports" {
  name                              = "${var.s3_report_bucket}.s3.${var.aws_region}.amazonaws.com"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

# Registers the public half of the RSA key pair create_distribution.sh
# generated (openssl) so CloudFront can verify report links signed with the
# matching private key. The private key itself is never passed to Terraform —
# only this PEM public key.
resource "aws_cloudfront_public_key" "reports" {
  name_prefix = "${var.s3_report_bucket}-signing-key-"
  comment     = "Signing key for ${var.s3_report_bucket} report links — created ${var.key_created_at}"
  encoded_key = var.public_key_pem

  # Every create_distribution.sh rerun generates a brand-new RSA pair and
  # deliberately drops the previous key from Terraform state first (see the
  # `terraform state rm` step in that script) rather than letting Terraform
  # destroy it — CloudFront rejects deleting a key still referenced by the key
  # group below (PublicKeyInUse), and the intent is to keep the old key alive
  # anyway. create_before_destroy/name_prefix are still set as a safety net in
  # case this resource is ever replaced within a single apply without that
  # state-rm step running first.
  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_cloudfront_key_group" "reports" {
  name    = "${var.s3_report_bucket}-key-group"
  comment = "Trusted key group for ${var.s3_report_bucket} report links"
  items   = [aws_cloudfront_public_key.reports.id]
}

resource "aws_cloudfront_distribution" "reports" {
  #checkov:skip=CKV_AWS_86:Access logging not required for internal test-report distribution
  #checkov:skip=CKV2_AWS_47:WAFv2 Log4j rule not required for internal test-report distribution
  enabled         = true
  is_ipv6_enabled = true
  comment         = var.comment
  price_class     = var.price_class

  origin {
    domain_name              = data.aws_s3_bucket.reports.bucket_regional_domain_name
    origin_id                = "s3-${var.s3_report_bucket}"
    origin_path              = var.s3_report_prefix != "" ? "/${var.s3_report_prefix}" : ""
    origin_access_control_id = aws_cloudfront_origin_access_control.reports.id
  }

  # Reports are fetched via CloudFront-signed URLs (a per-distribution secret
  # created by create_distribution.sh), not public/anonymous requests — the
  # key group above is what upload_report_to_s3's
  # generate_cloudfront_signed_url() signs against.
  default_cache_behavior {
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    target_origin_id       = "s3-${var.s3_report_bucket}"
    viewer_protocol_policy = "redirect-to-https"
    compress               = true
    cache_policy_id        = "658327ea-f89d-4fab-a63d-7e88639e58f6" # AWS managed: CachingOptimized

    trusted_key_groups = [aws_cloudfront_key_group.reports.id]
  }

  restrictions {
    geo_restriction { restriction_type = "none" }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }

  web_acl_id = var.web_acl_arn != "" ? var.web_acl_arn : null

  tags = { Name = "${var.s3_report_bucket}-reports" }
}

# Allow this distribution (and only this distribution) to read the bucket via
# the OAC above. NOTE: PutBucketPolicy replaces the bucket's entire policy —
# if s3_report_bucket already has an unrelated policy, applying this module
# overwrites it. create_distribution.sh warns and shows the existing policy
# before applying, precisely because of this.
resource "aws_s3_bucket_policy" "reports" {
  bucket = data.aws_s3_bucket.reports.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowCloudFrontReports"
        Effect    = "Allow"
        Principal = { Service = "cloudfront.amazonaws.com" }
        Action    = "s3:GetObject"
        Resource  = var.s3_report_prefix != "" ? "${data.aws_s3_bucket.reports.arn}/${var.s3_report_prefix}/*" : "${data.aws_s3_bucket.reports.arn}/*"
        Condition = {
          StringEquals = {
            "AWS:SourceArn" = aws_cloudfront_distribution.reports.arn
          }
        }
      }
    ]
  })
}
