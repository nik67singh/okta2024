# =============================================================================
# MCP SECRETS STACK - OUTPUTS
# =============================================================================

output "salesforce_service_account_secret_name" {
  description = "Salesforce service account credentials secret name"
  value       = var.create_salesforce_service_account_secret ? aws_secretsmanager_secret.salesforce_service_account[0].name : null
}
