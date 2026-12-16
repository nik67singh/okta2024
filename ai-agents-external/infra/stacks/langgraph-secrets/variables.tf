# =============================================================================
# LANGRAPH SECRETS STACK - VARIABLES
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

variable "create_langgraph_api_secret" {
  description = "Whether to create the LangGraph API credentials secret"
  type        = bool
  default     = true
}

variable "langgraph_api_secret_name" {
  description = "Secret name for LangGraph API credentials"
  type        = string
  default     = "langgraph-api-credentials"
}

variable "langgraph_api_credentials_json" {
  description = "JSON payload for LangGraph API credentials"
  type        = string
  sensitive   = true
  default     = "{}"
}
