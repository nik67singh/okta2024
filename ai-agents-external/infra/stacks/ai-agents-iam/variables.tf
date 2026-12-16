# =============================================================================
# AI AGENTS IAM STACK - VARIABLES
# =============================================================================

variable "project_name" {
  description = "Project prefix for naming/tagging"
  type        = string
}

variable "environment" {
  description = "Environment name (dev, uat, prod)"
  type        = string
}

variable "common_tags" {
  description = "Common tags applied to all resources"
  type        = map(string)
  default     = {}
}

variable "enabled" {
  description = "Create IAM roles and pod identity associations. Set false until the EKS cluster and langgraph-database are provisioned."
  type        = bool
  default     = true
}

variable "iam_resource_arn" {
  description = "IAM resource ARN for rds-db:connect (from langgraph-database stack output)"
  type        = string
}

# ---------------------------------------------------------------------------
# SSM prefixes — full paths passed in by the environment (no computation here)
# ---------------------------------------------------------------------------

variable "ssm_prefix_backend" {
  description = "Full SSM Parameter Store path prefix for the backend service (e.g. \"/CSExternal/Dev/Backend\"). All backend SSM parameters are read under this prefix."
  type        = string
}

variable "ssm_prefix_mcp" {
  description = "Full SSM Parameter Store path prefix for the mcp-server service (e.g. \"/CSExternal/Dev/McpServer\"). All mcp-server SSM parameters are read under this prefix."
  type        = string
}

variable "grant_app_config_secret_access" {
  description = "Create the app-config GetSecretValue policy on the backend role. Set true once the app-config-secrets stack has been applied."
  type        = bool
  default     = false
}

variable "app_config_secret_arn" {
  description = "ARN of the app-config Secrets Manager secret. Required when grant_app_config_secret_access = true."
  type        = string
  default     = ""

  validation {
    condition     = !var.grant_app_config_secret_access || trimspace(var.app_config_secret_arn) != ""
    error_message = "app_config_secret_arn must be set to a non-empty ARN when grant_app_config_secret_access = true."
  }
}

variable "app_config_kms_key_arn" {
  description = "ARN of the KMS key encrypting the app-config secret. Required when grant_app_config_secret_access = true."
  type        = string
  default     = ""

  validation {
    condition     = !var.grant_app_config_secret_access || trimspace(var.app_config_kms_key_arn) != ""
    error_message = "app_config_kms_key_arn must be set to a non-empty ARN when grant_app_config_secret_access = true."
  }
}

