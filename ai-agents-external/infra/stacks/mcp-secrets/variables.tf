# =============================================================================
# MCP SECRETS STACK - VARIABLES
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

variable "create_salesforce_service_account_secret" {
  description = "Create the Salesforce service account secret"
  type        = bool
  default     = true
}

variable "salesforce_service_account_secret_name" {
  description = "Secrets Manager key for Salesforce service account secret"
  type        = string
}

variable "salesforce_service_account_secret" {
  description = "Salesforce service account secret value"
  type        = string
  sensitive   = true
  default     = ""
}
