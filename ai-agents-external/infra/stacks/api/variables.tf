variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "us-west-2"
}

variable "project_name" {
  description = "Project prefix for naming/tagging"
  type        = string
}

variable "environment" {
  description = "Environment name (sandbox, dev, uat, prod)"
  type        = string
}

variable "common_tags" {
  description = "Common tags applied to all resources"
  type        = map(string)
  default     = {}
}


# NLB / API Gateway
variable "nlb_arn" {
  description = "ARN of the internal NLB for ai-agents API (REST API VPC Link target). Empty until Phase 2 deploy (NLB created by k8s LBC first)."
  type        = string
  default     = ""
}

variable "nlb_dns_name" {
  description = "Private DNS name of the ai-agents NLB. Used as the VPC Link integration target."
  type        = string
  default     = ""
}

variable "nlb_backend_domain" {
  description = "Domain used as TLS SNI for the API GW → NLB hop (e.g., ai-agents.agents.okta.com). NLB must have an ACM cert covering this domain. Leave empty to use nlb_dns_name."
  type        = string
  default     = ""
}

variable "api_path_patterns" {
  description = "URL path patterns routed to the API Gateway origin."
  type        = list(string)
  default     = ["/api/*"]
}

variable "waf_rate_limit_per_5min" {
  description = "Maximum requests per IP per 5-minute window for the API GW REGIONAL WAF rate-limit rule."
  type        = number
  default     = 10000
}

# TLS / custom domain
variable "acm_certificate_arn" {
  description = "ACM certificate ARN (us-east-1) for the CloudFront custom domain. Leave empty to use the default CloudFront certificate."
  type        = string
  default     = ""
}

variable "customer_domain" {
  description = "Customer-facing domain alias for the CloudFront distribution (e.g., chat.okta.com). Leave empty if not yet known."
  type        = string
  default     = ""
}

variable "manage_api_gateway_account" {
  description = "Whether to manage the aws_api_gateway_account resource. Set to false in environments that share an AWS account to avoid two Terraform states fighting over the account-level singleton."
  type        = bool
  default     = true
}

variable "ssm_prefix_api" {
  description = "Full SSM Parameter Store prefix for the api service (e.g. \"/CSExternal/Dev/Api\"). Grants the pod IAM role read access to this path and all parameters beneath it."
  type        = string
}


