output "websearch_mcp_repository_url" {
  description = "ECR repository URL for websearch-mcp"
  value       = aws_ecr_repository.websearch_mcp.repository_url
}

output "registry_url" {
  description = "ECR registry base URL (account.dkr.ecr.region.amazonaws.com)"
  value       = "${data.aws_caller_identity.current.account_id}.dkr.ecr.${data.aws_region.current.region}.amazonaws.com"
}
