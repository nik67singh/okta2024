output "api_repository_url" {
  description = "ECR repository URL for ai-agents/api"
  value       = var.create_ecr_repositories ? aws_ecr_repository.api[0].repository_url : data.aws_ecr_repository.api[0].repository_url
}

output "backend_repository_url" {
  description = "ECR repository URL for ai-agents/backend"
  value       = var.create_ecr_repositories ? aws_ecr_repository.backend[0].repository_url : data.aws_ecr_repository.backend[0].repository_url
}

output "cache_repository_url" {
  description = "ECR repository URL for ai-agents/cache (Kaniko build cache)"
  value       = var.create_ecr_repositories ? aws_ecr_repository.cache[0].repository_url : data.aws_ecr_repository.cache[0].repository_url
}

output "migrations_repository_url" {
  description = "ECR repository URL for ai-agents/migrations (DB migration job image)"
  value       = var.create_ecr_repositories ? aws_ecr_repository.migrations[0].repository_url : data.aws_ecr_repository.migrations[0].repository_url
}

output "mcp_repository_url" {
  description = "ECR repository URL for ai-agents/mcp-server (MCP server image)"
  value       = var.create_ecr_repositories ? aws_ecr_repository.mcp[0].repository_url : data.aws_ecr_repository.mcp[0].repository_url
}

output "idgw_repository_url" {
  description = "ECR repository URL for ai-agents/idgw"
  value       = var.create_ecr_repositories ? aws_ecr_repository.idgw[0].repository_url : data.aws_ecr_repository.idgw[0].repository_url
}

output "registry_url" {
  description = "ECR registry base URL (account.dkr.ecr.region.amazonaws.com)"
  value       = "${data.aws_caller_identity.current.account_id}.dkr.ecr.${data.aws_region.current.region}.amazonaws.com"
}
