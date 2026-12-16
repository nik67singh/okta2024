# =============================================================================
# CLOUDFRONT MODULE - VARIABLES
# =============================================================================

variable "project_name" {
  description = "Project name for resource naming"
  type        = string
}

variable "environment" {
  description = "Environment (dev, uat, prod)"
  type        = string
}

variable "base_domain_name" {
  description = "Parent domain for the CloudFront distribution (e.g., agents.okta.com). When sub_domain_name is empty this is used directly as the final FQDN alias; when sub_domain_name is set the final alias becomes '{sub_domain_name}.{base_domain_name}' (e.g., dev.agents.okta.com)."
  type        = string
}

variable "hosted_zone_name" {
  description = "Name of the existing Route53 hosted zone where the A/AAAA alias records will be created (e.g., dev.agents.okta.com). Required when enable_hosted_zone = true."
  type        = string
  default     = ""
}

variable "base_certificate_arn" {
  description = "ACM certificate ARN for the base domain. Used as fallback when enable_hosted_zone=true but acm_certificate_arn is not provided."
  type        = string
  default     = ""
}

variable "sub_domain_name" {
  description = "Sub-domain prefix for the distribution, if provided will be added to the base domain."
  type        = string
  default     = ""
}

variable "enable_hosted_zone" {
  description = "Whether to use Route53 hosted zone aliases in CloudFront distribution. Enabling this will create Route53 records in the base hosted zone and new zone and ACM certificate for non-prod or is sub domain is present."
  type        = bool
  default     = false
}

variable "minimum_tls_version" {
  description = "Min TLS version for CloudFront distribution (e.g. TLSv1.2_2021, TLSv1.2_2019, TLSv1.1_2016)"
  type        = string
  default     = "TLSv1.2_2021"
}

variable "origin_id" {
  description = "CloudFront origin ID for the S3 origin. Leave empty when using API-only mode (no S3 frontend)."
  type        = string
  default     = ""
}

variable "origin_domain_name" {
  description = "S3 origin domain name. Leave empty for API-only stacks where all traffic routes to the API GW origin."
  type        = string
  default     = ""
}

variable "origin_bucket_name" {
  description = "Bucket name for S3 origin"
  type        = string
  default     = ""
}

variable "origin_secret" {
  description = "Shared secret header value for origin verification"
  type        = string
  default     = ""
}

variable "ip_rate_per_minute" {
  description = "WAF rate limit per minute (used to compute 5-min window)"
  type        = number
  default     = 2000
}

variable "enabled" {
  description = "Whether the distribution is enabled"
  type        = bool
  default     = true
}

variable "price_class" {
  description = "CloudFront price class (PriceClass_All, PriceClass_200, PriceClass_100)"
  type        = string
  default     = "PriceClass_100"
}

variable "http_version" {
  description = "HTTP version (http1.1, http2, http2and3)"
  type        = string
  default     = "http2"
}

variable "is_ipv6_enabled" {
  description = "Enable IPv6 support"
  type        = bool
  default     = false
}

variable "default_root_object" {
  description = "Default root object (e.g., index.html)"
  type        = string
  default     = "index.html"
}

variable "geo_restriction_type" {
  description = "Geo restriction type (none, whitelist, blacklist)"
  type        = string
  default     = "none"
}

variable "geo_restriction_locations" {
  description = "ISO 3166-1-alpha-2 country codes for geo restrictions"
  type        = list(string)
  default     = []
}

variable "enable_logging" {
  description = "Enable CloudFront access logging"
  type        = bool
  default     = false
}

variable "logging_bucket" {
  description = "S3 bucket for CloudFront access logs"
  type        = string
  default     = ""
}

variable "logging_prefix" {
  description = "Prefix for CloudFront access log objects"
  type        = string
  default     = "cloudfront/"
}

variable "comment" {
  description = "Comment for the distribution"
  type        = string
  default     = ""
}

variable "common_tags" {
  description = "Common tags to apply to all resources"
  type        = map(string)
  default     = {}
}

# API Gateway origin (REST API → VPC Link → NLB)
variable "apigw_origin_domain" {
  description = "Execute-API domain for the API Gateway REST API origin (e.g., {api-id}.execute-api.{region}.amazonaws.com). Leave empty for S3-only distribution."
  type        = string
  default     = ""
}

variable "apigw_origin_path" {
  description = "CloudFront origin path for the API Gateway origin (e.g., /prod or /dev — the stage name). Leave empty for S3-only."
  type        = string
  default     = ""
}

variable "apigw_origin_secret" {
  description = "Secret value injected as X-Origin-Verify on the API GW origin. Distinct from origin_secret (S3). Validated by the API GW REGIONAL WAF."
  type        = string
  default     = ""
}

variable "api_path_patterns" {
  description = "URL path patterns routed to the API Gateway origin. Evaluated before the S3 default behavior."
  type        = list(string)
  default     = ["/api/*"]
}

# TLS / custom domain
variable "acm_certificate_arn" {
  description = "ACM certificate ARN (must be in us-east-1) for the CloudFront custom domain alias. Leave empty to use the default CloudFront certificate."
  type        = string
  default     = ""
}

variable "minimum_protocol_version" {
  description = "Minimum TLS protocol version when a custom ACM certificate is provided."
  type        = string
  default     = "TLSv1.2_2021"
}

variable "waf_corp_vpn_ip_set_arn" {
  description = "ARN of the existing CLOUDFRONT-scope WAF IP set for corp VPN IPs (managed by litellm-infra-external prefix-sync Lambda). Requests from these IPs bypass the /api/ block rule."
  type        = string
  default     = ""
}
