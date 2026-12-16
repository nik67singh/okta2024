# =============================================================================
# NOTE: This module requires the calling environment to configure a provider
# alias for us-east-1. Both the WAF WebACL (CloudFront scope) and any ACM
# certificates used as CloudFront aliases must reside in us-east-1.
# Add to the calling environment's providers.tf:
#   provider "aws" { alias = "us_east_1"; region = "us-east-1" }
# And pass it via the stack: providers = { aws.us_east_1 = aws.us_east_1 }
# =============================================================================

# Origin request policy for S3 origin — minimal passthrough (no cookies/headers, all QS)
resource "aws_cloudfront_origin_request_policy" "this" {
  name = "${var.project_name}-origin-request-policy-${var.environment}"
  cookies_config {
    cookie_behavior = "none"
  }
  headers_config {
    header_behavior = "none"
  }
  query_strings_config {
    query_string_behavior = "all"
  }
}

resource "aws_cloudfront_response_headers_policy" "this" {
  name = "${var.project_name}-response-headers-policy-${var.environment}"

  security_headers_config {
    content_type_options {
      override = true
    }
    content_security_policy {
      override                = true
      content_security_policy = "default-src 'self'; img-src 'self'; font-src 'self'; script-src 'self'; object-src 'none'; style-src 'self' 'unsafe-inline';"
    }
    frame_options {
      override     = true
      frame_option = "SAMEORIGIN"
    }
    referrer_policy {
      override        = false
      referrer_policy = "strict-origin-when-cross-origin"
    }
    strict_transport_security {
      override                   = true
      include_subdomains         = true
      preload                    = true
      access_control_max_age_sec = 47304000 # 1.5 years
    }
    xss_protection {
      override   = true
      mode_block = true
      protection = true
    }
  }
}

# WAF WebACL — CloudFront scope requires us-east-1.
# The calling environment must configure the provider for us-east-1 (see note at top).
resource "aws_wafv2_web_acl" "this" {
  provider = aws.us_east_1
  scope    = "CLOUDFRONT"
  name     = "${var.project_name}-waf-${var.environment}"

  default_action {
    allow {}
  }

  visibility_config {
    metric_name                = "${var.project_name}-WAFMetric-${var.environment}"
    cloudwatch_metrics_enabled = true
    sampled_requests_enabled   = true
  }

  # see: https://docs.aws.amazon.com/waf/latest/developerguide/aws-managed-rule-groups-list.html

  # Priority 0: enforce the custom domain — block any request whose Host header is not
  # the expected alias. This prevents callers from reaching the API via the raw
  # *.cloudfront.net distribution URL (which CloudFront accepts regardless of aliases).
  # Only active when a custom domain (base_domain_name) is configured.
  dynamic "rule" {
    for_each = local.stage_domain_name != "" ? [local.stage_domain_name] : []
    content {
      priority = 0
      name     = "RequireCustomDomainHost"
      action {
        block {}
      }
      statement {
        not_statement {
          statement {
            byte_match_statement {
              search_string         = rule.value
              positional_constraint = "EXACTLY"
              field_to_match {
                single_header {
                  name = "host"
                }
              }
              text_transformation {
                priority = 0
                type     = "NONE"
              }
            }
          }
        }
      }
      visibility_config {
        metric_name                = "RequireCustomDomainHost"
        cloudwatch_metrics_enabled = true
        sampled_requests_enabled   = true
      }
    }
  }

  rule {
    priority = 1
    name     = "RateLimit"
    action {
      block {}
    }
    statement {
      rate_based_statement {
        limit                 = var.ip_rate_per_minute * 5
        aggregate_key_type    = "IP"
        evaluation_window_sec = 300
      }
    }
    visibility_config {
      metric_name                = "RateLimit"
      cloudwatch_metrics_enabled = true
      sampled_requests_enabled   = true
    }
  }

  rule {
    priority = 2
    name     = "IpReputation"
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesAmazonIpReputationList"
      }
    }
    visibility_config {
      metric_name                = "IpReputation"
      cloudwatch_metrics_enabled = true
      sampled_requests_enabled   = true
    }
  }

  # Priority 3: block /api/* requests from IPs not in the corp VPN IP set.
  # The corp VPN IP set is managed by the litellm-infra-external prefix-sync Lambda (hourly).
  # Only active when waf_corp_vpn_ip_set_arn is provided.
  dynamic "rule" {
    for_each = var.waf_corp_vpn_ip_set_arn != "" ? [1] : []
    content {
      priority = 3
      name     = "BlockApiFromNonCorpVPN"
      action {
        block {}
      }
      statement {
        and_statement {
          statement {
            byte_match_statement {
              search_string         = "/api/"
              positional_constraint = "STARTS_WITH"
              field_to_match {
                uri_path {}
              }
              text_transformation {
                priority = 0
                type     = "NONE"
              }
            }
          }
          statement {
            not_statement {
              statement {
                ip_set_reference_statement {
                  arn = var.waf_corp_vpn_ip_set_arn
                }
              }
            }
          }
        }
      }
      visibility_config {
        metric_name                = "BlockApiFromNonCorpVPN"
        cloudwatch_metrics_enabled = true
        sampled_requests_enabled   = true
      }
    }
  }

  rule {
    priority = 4
    name     = "BadInputs"
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesKnownBadInputsRuleSet"
      }
    }
    visibility_config {
      metric_name                = "BadInputs"
      cloudwatch_metrics_enabled = true
      sampled_requests_enabled   = true
    }
  }

  rule {
    priority = 5
    name     = "CommonRules"
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesCommonRuleSet"
        rule_action_override {
          name = "SizeRestrictions_BODY"
          action_to_use {
            allow {}
          }
        }
      }
    }
    visibility_config {
      metric_name                = "CommonRules"
      cloudwatch_metrics_enabled = true
      sampled_requests_enabled   = true
    }
  }

  rule {
    priority = 6
    name     = "LinuxRules"
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesLinuxRuleSet"
      }
    }
    visibility_config {
      metric_name                = "LinuxRules"
      cloudwatch_metrics_enabled = true
      sampled_requests_enabled   = true
    }
  }

}

# WAFv2 requires log group names to start with "aws-waf-logs-"
# CloudFront WAF is CLOUDFRONT scope and must be in us-east-1.
# No KMS key — us-east-1 KMS keys cannot be shared with the main us-west-2 key.
resource "aws_cloudwatch_log_group" "waf" {
  provider = aws.us_east_1

  name              = "aws-waf-logs-${var.project_name}-waf-${var.environment}"
  retention_in_days = 30

  tags = var.common_tags
}

resource "aws_wafv2_web_acl_logging_configuration" "this" {
  provider = aws.us_east_1

  resource_arn            = aws_wafv2_web_acl.this.arn
  log_destination_configs = [aws_cloudwatch_log_group.waf.arn]

  redacted_fields {
    single_header { name = "authorization" }
  }
  redacted_fields {
    single_header { name = "cookie" }
  }
  redacted_fields {
    single_header { name = "x-origin-verify" }
  }
}

data "aws_route53_zone" "base_domain_zone" {
  count = var.enable_hosted_zone ? 1 : 0
  name  = var.hosted_zone_name

  lifecycle {
    precondition {
      condition     = var.hosted_zone_name != ""
      error_message = "hosted_zone_name must be set when enable_hosted_zone = true"
    }
  }
}

resource "aws_route53_zone" "stage_domain_zone" {
  count = local.is_hosted_zone_required ? 1 : 0
  name  = local.stage_domain_name
}

resource "aws_route53_record" "stage_ns_record" {
  count   = local.is_hosted_zone_required ? 1 : 0
  zone_id = data.aws_route53_zone.base_domain_zone[0].id
  name    = local.stage_domain_name
  type    = "NS"
  ttl     = 300
  records = aws_route53_zone.stage_domain_zone[0].name_servers
}

resource "aws_route53_record" "stage_a_record" {
  count   = var.enable_hosted_zone ? 1 : 0
  zone_id = local.is_hosted_zone_required ? aws_route53_zone.stage_domain_zone[0].id : data.aws_route53_zone.base_domain_zone[0].id
  name    = local.stage_domain_name
  type    = "A"
  alias {
    name                   = aws_cloudfront_distribution.this.domain_name
    zone_id                = aws_cloudfront_distribution.this.hosted_zone_id
    evaluate_target_health = false
  }
}

resource "aws_route53_record" "stage_aaaa_record" {
  count   = var.enable_hosted_zone ? 1 : 0
  zone_id = local.is_hosted_zone_required ? aws_route53_zone.stage_domain_zone[0].id : data.aws_route53_zone.base_domain_zone[0].id
  name    = local.stage_domain_name
  type    = "AAAA"
  alias {
    name                   = aws_cloudfront_distribution.this.domain_name
    zone_id                = aws_cloudfront_distribution.this.hosted_zone_id
    evaluate_target_health = false
  }
}

resource "aws_acm_certificate" "stage_certificate" {
  count    = local.is_hosted_zone_required ? 1 : 0
  provider = aws.us_east_1 # ACM certificate for CLOUDFRONT must be in us-east-1

  domain_name       = local.stage_domain_name
  validation_method = "DNS"
  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_route53_record" "stage_certificate_cname_record" {
  for_each = local.is_hosted_zone_required ? {
    for dvo in aws_acm_certificate.stage_certificate[0].domain_validation_options : dvo.domain_name => {
      name   = dvo.resource_record_name
      type   = dvo.resource_record_type
      record = dvo.resource_record_value
    }
  } : {}

  zone_id = aws_route53_zone.stage_domain_zone[0].id
  name    = each.value.name
  type    = each.value.type
  records = [each.value.record]
  ttl     = 300
}

resource "aws_acm_certificate_validation" "this" {
  count    = local.is_hosted_zone_required ? 1 : 0
  provider = aws.us_east_1

  certificate_arn         = aws_acm_certificate.stage_certificate[0].arn
  validation_record_fqdns = [for record in aws_route53_record.stage_certificate_cname_record : record.fqdn]
}

# OAC for S3 origin — only created when an S3 origin is configured
resource "aws_cloudfront_origin_access_control" "this" {
  count = var.origin_domain_name != "" ? 1 : 0

  name                              = "${var.project_name}-oac-${var.environment}"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_distribution" "this" {
  enabled             = var.enabled
  price_class         = var.price_class
  http_version        = var.http_version
  is_ipv6_enabled     = var.is_ipv6_enabled
  aliases             = local.resolved_aliases
  default_root_object = var.default_root_object
  web_acl_id          = aws_wafv2_web_acl.this.arn
  comment             = var.comment != "" ? var.comment : "CloudFront distribution for ${local.distribution_name}"

  # S3 origin — only present when origin_domain_name is configured (not used for API-only stacks)
  dynamic "origin" {
    for_each = var.origin_domain_name != "" ? [1] : []
    content {
      origin_id                = var.origin_id
      domain_name              = var.origin_domain_name
      origin_access_control_id = aws_cloudfront_origin_access_control.this[0].id

      custom_header {
        name  = "X-Origin-Verify"
        value = var.origin_secret
      }
    }
  }

  # API Gateway origin — only present when apigw_origin_domain is provided (Phase 2+)
  # CloudFront sends requests to the execute-api domain with the stage as origin path.
  # API GW receives the full path (e.g., /api/v1/chat), which matches /{proxy+}.
  # X-Origin-Verify is injected so the API GW WAF can block direct (non-CloudFront) callers.
  dynamic "origin" {
    for_each = var.apigw_origin_domain != "" ? [1] : []
    content {
      origin_id   = "APIGWOrigin"
      domain_name = var.apigw_origin_domain
      origin_path = var.apigw_origin_path

      custom_origin_config {
        http_port              = 80
        https_port             = 443
        origin_protocol_policy = "https-only"
        origin_ssl_protocols   = ["TLSv1.2"]
      }

      custom_header {
        name  = "X-Origin-Verify"
        value = var.apigw_origin_secret
      }
    }
  }

  restrictions {
    geo_restriction {
      restriction_type = var.geo_restriction_type
      locations        = var.geo_restriction_locations
    }
  }

  # ==========================================================================
  # Ordered cache behaviors — API GW paths evaluated before the S3 default.
  # One behavior per path pattern (CloudFront requires individual path blocks).
  # ==========================================================================
  dynamic "ordered_cache_behavior" {
    for_each = var.apigw_origin_domain != "" ? toset(var.api_path_patterns) : toset([])
    content {
      path_pattern               = ordered_cache_behavior.key
      target_origin_id           = "APIGWOrigin"
      viewer_protocol_policy     = "https-only"
      allowed_methods            = ["HEAD", "DELETE", "POST", "GET", "OPTIONS", "PUT", "PATCH"]
      cached_methods             = ["GET", "HEAD"]
      cache_policy_id            = data.aws_cloudfront_cache_policy.this.id
      origin_request_policy_id   = data.aws_cloudfront_origin_request_policy.all_viewer_except_host_header.id
      response_headers_policy_id = aws_cloudfront_response_headers_policy.this.id
    }
  }

  # Default behavior — routes to S3 when origin_domain_name is set, otherwise to API GW
  default_cache_behavior {
    target_origin_id           = local.default_origin_id
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = ["HEAD", "DELETE", "POST", "GET", "OPTIONS", "PUT", "PATCH"]
    cached_methods             = ["HEAD", "GET", "OPTIONS"]
    cache_policy_id            = data.aws_cloudfront_cache_policy.this.id
    origin_request_policy_id   = local.default_origin_request_policy_id
    response_headers_policy_id = aws_cloudfront_response_headers_policy.this.id
  }

  # Use custom ACM certificate when a domain alias is configured;
  # fall back to the default CloudFront certificate for plain *.cloudfront.net access.
  dynamic "viewer_certificate" {
    for_each = var.acm_certificate_arn != "" ? [1] : []
    content {
      acm_certificate_arn      = var.acm_certificate_arn
      ssl_support_method       = "sni-only"
      minimum_protocol_version = var.minimum_protocol_version
    }
  }

  dynamic "viewer_certificate" {
    for_each = var.enable_hosted_zone && !local.is_hosted_zone_required && var.acm_certificate_arn == "" ? [1] : []
    content {
      ssl_support_method       = "sni-only"
      acm_certificate_arn      = var.base_certificate_arn
      minimum_protocol_version = var.minimum_tls_version
    }
  }

  dynamic "viewer_certificate" {
    for_each = !var.enable_hosted_zone && var.acm_certificate_arn == "" ? [1] : []
    content {
      cloudfront_default_certificate = true
    }
  }

  dynamic "logging_config" {
    for_each = var.enable_logging ? [1] : []
    content {
      include_cookies = false
      bucket          = var.logging_bucket
      prefix          = var.logging_prefix
    }
  }

  tags = var.common_tags

  # it looks it does race sometimes and can't fetch the managed policy at the time of distribution creation
  depends_on = [data.aws_cloudfront_cache_policy.this]
}

resource "aws_s3_bucket_policy" "updated_origin_bucket_policy" {
  count  = var.origin_bucket_name != "" ? 1 : 0
  bucket = var.origin_bucket_name
  policy = data.aws_iam_policy_document.updated_origin_policy_document[0].json
}
