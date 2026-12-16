# =============================================================================
# SHARED MODULE - VARIABLES
# =============================================================================

variable "aws_region" {
  description = "AWS region for the primary provider"
  type        = string
}

variable "environment" {
  description = "Environment name (dev, uat, prod)"
  type        = string
}

variable "project_name" {
  description = "Project name for resource naming and tags"
  type        = string
}

variable "owner" {
  description = "Owner tag value"
  type        = string
  default     = "tdi-architecture"
}

variable "tags" {
  description = "Additional tags to merge into common_tags"
  type        = map(string)
  default     = {}
}
