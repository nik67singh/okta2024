# =============================================================================
# MCP SECRETS STACK - Salesforce service account credentials
# =============================================================================

# Salesforce Service Account credentials
resource "aws_secretsmanager_secret" "salesforce_service_account" {
  count = var.create_salesforce_service_account_secret ? 1 : 0

  name        = var.salesforce_service_account_secret_name
  description = "Salesforce service account secret for Salesforce MCP (${var.environment})"
  tags = merge(local.common_tags, {
    Name = var.salesforce_service_account_secret_name
  })
}

resource "aws_secretsmanager_secret_version" "salesforce_service_account" {
  count = var.create_salesforce_service_account_secret && var.salesforce_service_account_secret != "" ? 1 : 0

  secret_id = aws_secretsmanager_secret.salesforce_service_account[0].id
  secret_string = jsonencode({
    salesforce_service_account_secret = var.salesforce_service_account_secret
  })
}
