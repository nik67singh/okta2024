locals {
  is_managed_env    = contains(["dev", "uat", "prod"], lower(var.environment))
  distribution_name = "${var.project_name}-${var.environment}"

  # When sub_domain_name is provided, prepend it to form the stage FQDN
  # (e.g. sub_domain_name="dev" + base_domain_name="agents.okta.com" → "dev.agents.okta.com").
  # When sub_domain_name is empty, use base_domain_name directly (prod case).
  stage_domain_name = var.sub_domain_name != "" ? "${var.sub_domain_name}.${var.base_domain_name}" : var.base_domain_name

  # A separate hosted zone + ACM certificate is required when the stage domain
  # is a subdomain of (and differs from) the base hosted zone.
  is_hosted_zone_required = var.enable_hosted_zone && var.base_domain_name != local.stage_domain_name

  # CF aliases are set whenever a custom domain is configured, independent of who manages DNS.
  resolved_aliases = var.base_domain_name != "" ? [local.stage_domain_name] : []

  # When no S3 origin is configured (API-only mode), default behavior targets API GW.
  default_origin_id                = var.origin_domain_name != "" ? var.origin_id : "APIGWOrigin"
  default_origin_request_policy_id = var.origin_domain_name != "" ? aws_cloudfront_origin_request_policy.this.id : data.aws_cloudfront_origin_request_policy.all_viewer_except_host_header.id
}
