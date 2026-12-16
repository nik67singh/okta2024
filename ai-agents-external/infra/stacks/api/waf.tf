# =============================================================================
# REGIONAL WAF — attached to the API GW stage
# =============================================================================
# The CloudFront distribution already has a CLOUDFRONT-scoped WAF (us-east-1)
# that covers all user traffic. This REGIONAL WAF adds defense-in-depth:
# the API GW invoke URL is publicly reachable; without a stage WAF, a caller
# who discovers it can bypass CloudFront entirely.
#
# Default action: ALLOW (user-facing API traffic flows through from CloudFront)
# Rules: require X-Origin-Verify header + rate limit + common security rule sets
# =============================================================================

resource "aws_wafv2_web_acl" "api_gw" {
  count = var.nlb_arn != "" ? 1 : 0

  name  = "${var.project_name}-api-gw-${var.environment}"
  scope = "REGIONAL"

  default_action {
    allow {}
  }

  # Priority 0: block any request that does NOT carry the correct X-Origin-Verify header.
  # CloudFront injects this header (apigw_origin_secret) on every request to the API GW origin.
  # Anyone hitting the API GW invoke URL directly never has the secret → blocked.
  rule {
    priority = 0
    name     = "RequireOriginVerifyHeader"
    action {
      block {}
    }
    statement {
      not_statement {
        statement {
          byte_match_statement {
            search_string         = random_password.apigw_origin_secret.result
            positional_constraint = "EXACTLY"
            field_to_match {
              single_header {
                name = "x-origin-verify"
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
      metric_name                = "RequireOriginVerifyHeader"
      cloudwatch_metrics_enabled = true
      sampled_requests_enabled   = true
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
        limit                 = var.waf_rate_limit_per_5min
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

  rule {
    priority = 3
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
    priority = 4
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

  visibility_config {
    metric_name                = "${var.project_name}-api-gw-waf-${var.environment}"
    cloudwatch_metrics_enabled = true
    sampled_requests_enabled   = true
  }

  tags = var.common_tags
}

resource "aws_wafv2_web_acl_association" "api_gw" {
  count = var.nlb_arn != "" ? 1 : 0

  resource_arn = aws_api_gateway_stage.api[0].arn
  web_acl_arn  = aws_wafv2_web_acl.api_gw[0].arn
}

resource "aws_cloudwatch_log_group" "waf_api_gw" {
  count = var.nlb_arn != "" ? 1 : 0

  name              = "aws-waf-logs-${var.project_name}-api-gw-${var.environment}"
  retention_in_days = 30

  tags = var.common_tags
}

resource "aws_wafv2_web_acl_logging_configuration" "api_gw" {
  count = var.nlb_arn != "" ? 1 : 0

  resource_arn            = aws_wafv2_web_acl.api_gw[0].arn
  log_destination_configs = [aws_cloudwatch_log_group.waf_api_gw[0].arn]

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
