# =============================================================================
# LANGRAPH SECRETS STACK - LangGraph API credentials
# =============================================================================

resource "aws_secretsmanager_secret" "langgraph_api_credentials" {
  count = var.create_langgraph_api_secret ? 1 : 0

  name        = var.langgraph_api_secret_name
  description = "LangGraph API credentials for AI agents (${var.environment})"
  tags = merge(local.common_tags, {
    Name = var.langgraph_api_secret_name
  })

  lifecycle {
    ignore_changes = [tags]
  }
}

resource "aws_secretsmanager_secret_version" "langgraph_api_credentials" {
  count = var.create_langgraph_api_secret && var.langgraph_api_credentials_json != "" && var.langgraph_api_credentials_json != "{}" ? 1 : 0

  secret_id     = aws_secretsmanager_secret.langgraph_api_credentials[0].id
  secret_string = var.langgraph_api_credentials_json
}
