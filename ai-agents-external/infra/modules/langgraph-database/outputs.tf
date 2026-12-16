# =============================================================================
# LANGRAPH DATABASE MODULE - OUTPUTS
# =============================================================================

output "db_address" {
  description = "Aurora cluster writer endpoint"
  value       = aws_rds_cluster.db.endpoint
}

output "db_reader_address" {
  description = "Aurora cluster reader endpoint (load-balanced across all reader instances)"
  value       = aws_rds_cluster.db.reader_endpoint
}

output "db_port" {
  description = "Aurora cluster port"
  value       = aws_rds_cluster.db.port
}

output "db_name" {
  description = "Database name"
  value       = aws_rds_cluster.db.database_name
}

output "credentials_secret_arn" {
  description = "Secrets Manager ARN for DB credentials"
  value       = aws_secretsmanager_secret.credentials.arn
}

output "credentials_secret_name" {
  description = "Secrets Manager name for DB credentials"
  value       = aws_secretsmanager_secret.credentials.name
}

output "master_password_secret_arn" {
  description = "Secrets Manager ARN for DB master password (postgres superuser)"
  value       = aws_secretsmanager_secret.master_password.arn
}

output "master_password_secret_name" {
  description = "Secrets Manager name for DB master password"
  value       = aws_secretsmanager_secret.master_password.name
}

output "iam_resource_arn" {
  description = "IAM resource ARN for rds-db:connect (used by app-infra to grant ai-agents-sa access)"
  value       = "arn:aws:rds-db:${data.aws_region.db.region}:${data.aws_caller_identity.db.account_id}:dbuser:${aws_rds_cluster.db.cluster_resource_id}/${local.app_username}"
}

output "proxy_endpoint" {
  description = "RDS Proxy endpoint (empty string if proxy not created)"
  value       = length(aws_db_proxy.db) > 0 ? aws_db_proxy.db[0].endpoint : ""
}

output "replica_address" {
  description = "Aurora cluster reader endpoint (empty string when no reader instance is created)"
  value       = var.reader_instance_count > 0 ? aws_rds_cluster.db.reader_endpoint : ""
}

output "developer_readonly_secret_arn" {
  description = "Secrets Manager ARN for developer_readonly credentials (empty string when developer_vpn_cidrs not set)"
  value       = length(aws_secretsmanager_secret.developer_readonly_credentials) > 0 ? aws_secretsmanager_secret.developer_readonly_credentials[0].arn : ""
}

output "developer_readonly_secret_name" {
  description = "Secrets Manager name for developer_readonly credentials (empty string when developer_vpn_cidrs not set)"
  value       = length(aws_secretsmanager_secret.developer_readonly_credentials) > 0 ? aws_secretsmanager_secret.developer_readonly_credentials[0].name : ""
}

output "developer_readonly_policy_arn" {
  description = "IAM managed policy ARN to attach to the developer IAM group/role (empty string when developer_vpn_cidrs not set)"
  value       = length(aws_iam_policy.developer_db_readonly) > 0 ? aws_iam_policy.developer_db_readonly[0].arn : ""
}

output "developer_db_access_role_arn" {
  description = "ARN of the assumable IAM role developers use to generate RDS IAM auth tokens (empty string when developer_vpn_cidrs not set)"
  value       = length(aws_iam_role.developer_db_access) > 0 ? aws_iam_role.developer_db_access[0].arn : ""
}

output "developer_proxy_endpoint" {
  description = "RDS Proxy endpoint for developer readonly access — connect via corporate VPN using an IAM-generated auth token (same proxy as the app; empty string when proxy not created)"
  value       = length(aws_db_proxy.db) > 0 ? aws_db_proxy.db[0].endpoint : ""
}

output "developer_iam_connect_arn" {
  description = "Full rds-db:connect resource ARN for developer_readonly via the proxy — use this in any additional IAM policies (empty string when proxy not created)"
  value       = length(aws_db_proxy.db) > 0 ? "arn:aws:rds-db:${data.aws_region.db.region}:${data.aws_caller_identity.db.account_id}:dbuser:${element(split(":", aws_db_proxy.db[0].arn), 6)}/developer_readonly" : ""
}
