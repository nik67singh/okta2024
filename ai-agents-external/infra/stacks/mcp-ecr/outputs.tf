output "websearch_mcp_repository_url" {
  description = "ECR repository URL for websearch-mcp"
  value       = module.mcp_ecr.websearch_mcp_repository_url
}

output "registry_url" {
  description = "ECR registry base URL"
  value       = module.mcp_ecr.registry_url
}
