module "distribution" {
  source = "../../modules/distribution"

  project_name = var.project_name
  environment  = var.environment
  common_tags  = var.common_tags

  # API Gateway origin — only active when nlb_arn is set (Phase 2+)
  # CloudFront ordered behaviors (api_path_patterns) proxy to the API GW stage invoke URL.
  # Origin path includes the stage name so API GW routes to the /{proxy+} resource.
  apigw_origin_domain = var.nlb_arn != "" ? "${aws_api_gateway_rest_api.api[0].id}.execute-api.${var.aws_region}.amazonaws.com" : ""
  apigw_origin_path   = var.nlb_arn != "" ? "/${var.environment}" : ""
  apigw_origin_secret = random_password.apigw_origin_secret.result
  api_path_patterns   = var.api_path_patterns

  # Custom domain + TLS — only active when acm_certificate_arn is set
  acm_certificate_arn = var.acm_certificate_arn
  base_domain_name    = var.customer_domain
  # DNS records for ai-agents.*.agents.okta.com are managed in litellm-infra-external,
  # not here. enable_hosted_zone=false prevents duplicate record creation.
  enable_hosted_zone       = false
  minimum_protocol_version = "TLSv1.2_2021"

  waf_corp_vpn_ip_set_arn = data.aws_wafv2_ip_set.corp_vpn.arn

  providers = {
    aws           = aws
    aws.us_east_1 = aws.us_east_1
  }
}
