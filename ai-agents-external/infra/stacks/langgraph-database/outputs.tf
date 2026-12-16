# =============================================================================
# LANGRAPH DATABASE STACK - OUTPUTS
# =============================================================================

output "db_address" {
  description = "RDS instance address"
  value       = module.langgraph_database.db_address
}

output "credentials_secret_name" {
  description = "Secrets Manager name for DB credentials"
  value       = module.langgraph_database.credentials_secret_name
}

output "credentials_secret_arn" {
  description = "Secrets Manager ARN for DB credentials"
  value       = module.langgraph_database.credentials_secret_arn
}

output "iam_resource_arn" {
  description = "IAM resource ARN for rds-db:connect (grant to ai-agents-sa via app-infra)"
  value       = module.langgraph_database.iam_resource_arn
}

output "proxy_endpoint" {
  description = "RDS Proxy endpoint (empty string if proxy not enabled)"
  value       = module.langgraph_database.proxy_endpoint
}

output "replica_address" {
  description = "Read replica endpoint address (empty string if replica not enabled)"
  value       = module.langgraph_database.replica_address
}

output "master_password_secret_arn" {
  description = "Secrets Manager ARN for DB master password (postgres superuser)"
  value       = module.langgraph_database.master_password_secret_arn
}

output "master_password_secret_name" {
  description = "Secrets Manager name for DB master password"
  value       = module.langgraph_database.master_password_secret_name
}

output "developer_readonly_secret_arn" {
  description = "Secrets Manager ARN for developer_readonly credentials"
  value       = module.langgraph_database.developer_readonly_secret_arn
}

output "developer_readonly_secret_name" {
  description = "Secrets Manager name for developer_readonly credentials"
  value       = module.langgraph_database.developer_readonly_secret_name
}

output "developer_readonly_policy_arn" {
  description = "IAM managed policy ARN to attach to the developer IAM group/role"
  value       = module.langgraph_database.developer_readonly_policy_arn
}

output "developer_db_access_role_arn" {
  description = "ARN of the assumable IAM role developers use to generate RDS IAM auth tokens"
  value       = module.langgraph_database.developer_db_access_role_arn
}

output "developer_proxy_endpoint" {
  description = "Developer readonly RDS Proxy endpoint (empty string if not enabled)"
  value       = module.langgraph_database.developer_proxy_endpoint
}

output "developer_iam_connect_arn" {
  description = "Full rds-db:connect resource ARN for developer_readonly via the proxy"
  value       = module.langgraph_database.developer_iam_connect_arn
}
