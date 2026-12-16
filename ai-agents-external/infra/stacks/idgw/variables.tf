# =============================================================================
# IDGW STACK - VARIABLES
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
  description = "Create IAM role, Pod Identity association, secrets, and SSM parameters. Set false until the EKS cluster is provisioned."
  type        = bool
  default     = true
}

# ---------------------------------------------------------------------------
# SSM
# ---------------------------------------------------------------------------
# Full SSM prefix passed in by the environment — no computation inside the module.
# Naming convention: PascalCase parameter names under the prefix path.
# Example full path: /CSExternal/Dev/Idgw/AuthDomain, /CSExternal/Prod/Idgw/ClientId

variable "ssm_prefix_idgw" {
  description = "Full SSM Parameter Store path prefix for idgw (e.g. \"/CSExternal/Dev/Idgw\"). All idgw parameters are created and read under this prefix."
  type        = string
}

# Non-sensitive SSM parameter values — environment-specific overrides
# passed via terraform.tfvars or environment variable defaults.
variable "ssm_auth_domain" {
  description = "OAuth/OIDC provider domain (e.g. dex-dev.us.auth0.com)"
  type        = string
  default     = ""
}

variable "ssm_client_id" {
  description = "OAuth client ID for the idgw application"
  type        = string
  default     = ""
}

variable "ssm_auth_audience" {
  description = "OAuth audience (e.g. https://langgraph-agent.example.com/)"
  type        = string
  default     = ""
}

variable "ssm_auth_issuer" {
  description = "OAuth token issuer URL. Leave empty to auto-derive from auth_domain."
  type        = string
  default     = ""
}

variable "ssm_auth_cookie_name" {
  description = "Name of the OAuth state cookie"
  type        = string
  default     = "state"
}

variable "ssm_session_cookie_name" {
  description = "Name of the session cookie"
  type        = string
  default     = "session-id"
}

variable "ssm_auth_cookie_max_age" {
  description = "State cookie TTL in seconds"
  type        = string
  default     = "600"
}

variable "ssm_session_cookie_max_age" {
  description = "Session cookie TTL in seconds"
  type        = string
  default     = "3600"
}

variable "grant_app_config_secret_access" {
  description = "Create the app-config GetSecretValue policy on the idgw role. Set true once the app-config-secrets stack has been applied."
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
