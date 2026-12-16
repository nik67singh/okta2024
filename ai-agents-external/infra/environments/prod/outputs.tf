# =============================================================================
# PROD ENVIRONMENT OUTPUTS
# =============================================================================

output "environment" {
  description = "Environment name"
  value       = module.shared.environment
}

output "project_name" {
  description = "Project name"
  value       = module.shared.project_name
}

output "aws_region" {
  description = "AWS region"
  value       = module.shared.aws_region
}

# Deferred outputs — uncomment when the corresponding modules are re-enabled:
#
# output "langgraph_cache_primary_endpoint" { value = module.langgraph_cache.primary_endpoint_address }
# output "langgraph_cache_auth_token_secret_name" { value = module.langgraph_cache.auth_token_secret_name }

output "langgraph_api_secret_name" {
  description = "Secret name for LangGraph API credentials"
  value       = module.langgraph_secrets.langgraph_api_secret_name
}

output "api_distribution_domain_name" {
  description = "CloudFront distribution domain name for the customer-facing API stack"
  value       = module.api.distribution_domain_name
}

output "api_pod_service_role_arn" {
  description = "IAM role ARN for API pods (EKS Pod Identity / IRSA)"
  value       = module.api.pod_service_role_arn
}

output "apigw_origin_secret_arn" {
  description = "Secrets Manager ARN of the API GW X-Origin-Verify secret (read by pods to validate requests)"
  value       = module.api.apigw_origin_secret_arn
}

output "api_cloudfront_test_url" {
  description = "Default CloudFront URL for external testing (before custom domain is configured)"
  value       = "https://${module.api.distribution_domain_name}"
}

output "langgraph_db_address" {
  description = "LangGraph config DB primary endpoint"
  value       = module.langgraph_database.db_address
}

output "langgraph_db_proxy_endpoint" {
  description = "LangGraph config DB proxy endpoint (empty if proxy not enabled)"
  value       = module.langgraph_database.proxy_endpoint
}

output "langgraph_db_credentials_secret_name" {
  description = "Secrets Manager name for LangGraph DB credentials"
  value       = module.langgraph_database.credentials_secret_name
}

output "langgraph_config_iam_resource_arn" {
  description = "IAM rds-db:connect ARN for LangGraph config DB"
  value       = module.langgraph_database.iam_resource_arn
}

# Cross-repo IAM contract: published to SSM /platform/ai-agents-external/<env>/extra-rds-iam-resources
# Consumed by litellm-infra-external app-infra to grant ai-agents-sa RDS IAM auth access.
output "cross_repo_iam_contract" {
  description = "Versioned IAM contract read by litellm-infra-external pipeline from SSM. Schema v1: extra_rds_iam_resources map of rds-db ARNs keyed by 'application|db_name'."
  value = {
    schema_version = 1
    extra_rds_iam_resources = {
      "ai-agents|main" = [module.langgraph_database.iam_resource_arn]
    }
  }
}

output "ai_agents_api_repository_url" {
  description = "ECR repository URL for ai-agents/api image"
  value       = module.ai_agents_ecr.api_repository_url
}

output "ai_agents_backend_repository_url" {
  description = "ECR repository URL for ai-agents/backend image"
  value       = module.ai_agents_ecr.backend_repository_url
}

# =============================================================================
# IDGW OUTPUTS
# =============================================================================

output "idgw_pod_service_role_arn" {
  description = "IAM role ARN for idgw pods (EKS Pod Identity)"
  value       = module.idgw.idgw_pod_service_role_arn
}

output "idgw_cookie_secret_arn" {
  description = "Secrets Manager ARN of the idgw cookie signing secret"
  value       = module.idgw.idgw_cookie_secret_arn
}

output "idgw_auth_credentials_secret_arn" {
  description = "Secrets Manager ARN of the idgw OAuth client credentials"
  value       = module.idgw.idgw_auth_credentials_secret_arn
}

# =============================================================================
# BEDROCK KNOWLEDGE BASE OUTPUTS
# =============================================================================

output "knowledge_base_id" {
  description = "Bedrock Knowledge Base ID"
  value       = module.bedrock_knowledge_base.knowledge_base_id
}

output "knowledge_base_arn" {
  description = "Bedrock Knowledge Base ARN"
  value       = module.bedrock_knowledge_base.knowledge_base_arn
}

output "collection_endpoint" {
  description = "OpenSearch Serverless collection endpoint"
  value       = module.bedrock_knowledge_base.collection_endpoint
}

output "data_source_id" {
  description = "Bedrock data source ID"
  value       = module.bedrock_knowledge_base.data_source_id
}

output "kb_log_group_name" {
  description = "CloudWatch log group for KB ingestion logs"
  value       = module.bedrock_knowledge_base.log_group_name
}
