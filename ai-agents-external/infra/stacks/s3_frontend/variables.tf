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

variable "base_domain_name" {
  description = "Base (parent) domain used for hosted zone aliases (e.g., agent.okta.com), it is also default prod domain, unless sub_domain_name is provided"
  type        = string
  default     = ""
}

variable "base_certificate_arn" {
  description = "ACM certificate ARN for the base domain. Required if enable_hosted_zone is true and sub domain is not used for prod environment. In all other cases will be ignored."
  type        = string
  default     = ""
}

variable "sub_domain_name" {
  description = "Sub-domain prefix for the distribution, if provided will be added to the base domain."
  type        = string
  default     = ""
}

variable "common_tags" {
  description = "Common tags applied to all resources"
  type        = map(string)
  default     = {}
}
