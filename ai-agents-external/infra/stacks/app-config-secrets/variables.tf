# =============================================================================
# APP CONFIG SECRETS STACK - VARIABLES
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

variable "create_app_config_secret" {
  description = "Whether to create the app config secret"
  type        = bool
  default     = true
}

variable "app_config_secret_name" {
  description = "Secrets Manager path for the runtime app config secret. Defaults to ai-agents-external-<environment>/app-config."
  type        = string
  default     = ""
}

variable "app_config_json" {
  description = "JSON payload for operator-supplied app config. Leave empty on first apply. Infrastructure values (Redis URLs) are merged on top."
  type        = string
  sensitive   = true
  default     = "{}"
}

variable "openai_api_key" {
  description = "OpenAI API key injected into the app config secret as OPENAI_API_KEY."
  type        = string
  sensitive   = true
  default     = ""
}

# Redis URLs injected by the environment main.tf from elasticache stack outputs.
# The stack merges these with app_config_json so the final secret is complete.

variable "redis_url" {
  description = "Single-token Redis URL (single-token mode). Set from module.elasticache.redis_url. Null when ACL is enabled."
  type        = string
  sensitive   = true
  default     = null
}

variable "acl_redis_urls" {
  description = "Per-service Redis URLs (ACL mode). Map of service name → URL. Set from module.elasticache.acl_service_urls. Empty when ACL is disabled."
  type        = map(string)
  sensitive   = true
  default     = {}
}
