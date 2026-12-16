data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

data "aws_kms_alias" "platform" {
  name = "alias/litellm-external-${var.environment}"
}

# AI Agents app config secret — owned by ai-agents-external, referenced here
# so pod_service_role can be granted read access to it.
data "aws_secretsmanager_secret" "ai_agents_app_config" {
  name = "ai-agents-external-${var.environment}/app-config"
}

# Corp VPN IP set managed by the litellm-infra-external prefix-sync Lambda (hourly).
# CLOUDFRONT scope requires us-east-1. Named by convention across all environments.
data "aws_wafv2_ip_set" "corp_vpn" {
  provider = aws.us_east_1
  name     = "litellm-external-corp-vpn-ips-cloudfront-${var.environment}"
  scope    = "CLOUDFRONT"
}
