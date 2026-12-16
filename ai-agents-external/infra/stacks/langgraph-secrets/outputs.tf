# =============================================================================
# LANGRAPH SECRETS STACK - OUTPUTS
# =============================================================================

output "langgraph_api_secret_name" {
  description = "Secret name used by ExternalSecret for LangGraph API"
  value       = var.create_langgraph_api_secret ? aws_secretsmanager_secret.langgraph_api_credentials[0].name : null
}
