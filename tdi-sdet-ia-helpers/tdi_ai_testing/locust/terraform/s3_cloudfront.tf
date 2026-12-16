# CloudFront Origin Access Control — keeps S3 bucket private
resource "aws_cloudfront_origin_access_control" "reports" {
  name                              = "tdi-locust-reports${local.slug_suffix}"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_distribution" "reports" {
  #checkov:skip=CKV_AWS_86:Access logging not required for internal test-report distribution
  #checkov:skip=CKV2_AWS_47:WAFv2 Log4j rule not required for internal test-report distribution
  enabled             = true
  is_ipv6_enabled     = true
  comment             = "Locust test reports${local.slug_suffix} (/${var.s3_report_prefix})"
  default_root_object = "index.html"

  origin {
    domain_name              = data.aws_s3_bucket.reports.bucket_regional_domain_name
    origin_id                = "s3-locust-reports${local.slug_suffix}"
    origin_path              = "/${var.s3_report_prefix}"
    origin_access_control_id = aws_cloudfront_origin_access_control.reports.id
  }

  default_cache_behavior {
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    target_origin_id       = "s3-locust-reports${local.slug_suffix}"
    viewer_protocol_policy = "redirect-to-https"
    compress               = true

    forwarded_values {
      query_string = false
      cookies { forward = "none" }
    }

    # Short TTL so fresh reports appear quickly after upload
    min_ttl     = 0
    default_ttl = 60
    max_ttl     = 300
  }

  restrictions {
    geo_restriction { restriction_type = "none" }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }

  tags = { Name = "tdi-locust-reports${local.slug_suffix}" }
}

# Allow CloudFront to read the locust-reports/ prefix in the S3 bucket
resource "aws_s3_bucket_policy" "reports" {
  bucket = data.aws_s3_bucket.reports.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "AllowCloudFrontLocustReports"
        Effect = "Allow"
        Principal = {
          Service = "cloudfront.amazonaws.com"
        }
        Action   = "s3:GetObject"
        Resource = "${data.aws_s3_bucket.reports.arn}/${var.s3_report_prefix}/*"
        Condition = {
          StringEquals = {
            "AWS:SourceArn" = aws_cloudfront_distribution.reports.arn
          }
        }
      }
    ]
  })
}