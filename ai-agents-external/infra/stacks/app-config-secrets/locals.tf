locals {
  name_prefix = "${var.project_name}-${var.environment}"
  secret_name = var.app_config_secret_name != "" ? var.app_config_secret_name : "ai-agents-external-${var.environment}/app-config"
  common_tags = merge(var.common_tags, {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "OpenTofu"
    Repository  = "ai-agents-external"
  })
}
