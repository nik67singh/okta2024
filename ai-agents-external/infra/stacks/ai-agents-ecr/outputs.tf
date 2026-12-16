output "api_repository_url" {
  description = "ECR repository URL for ai-agents/api"
  value       = module.ai_agents_ecr.api_repository_url
}

output "backend_repository_url" {
  description = "ECR repository URL for ai-agents/backend"
  value       = module.ai_agents_ecr.backend_repository_url
}

output "cache_repository_url" {
  description = "ECR repository URL for ai-agents/cache"
  value       = module.ai_agents_ecr.cache_repository_url
}

output "migrations_repository_url" {
  description = "ECR repository URL for ai-agents/migrations"
  value       = module.ai_agents_ecr.migrations_repository_url
}

output "mcp_repository_url" {
  description = "ECR repository URL for ai-agents/mcp-server"
  value       = module.ai_agents_ecr.mcp_repository_url
}

output "registry_url" {
  description = "ECR registry base URL"
  value       = module.ai_agents_ecr.registry_url
}
