# =============================================================================
# BEDROCK KNOWLEDGE BASE STACK - OUTPUTS
# =============================================================================

output "knowledge_base_id" {
  description = "Bedrock Knowledge Base ID"
  value       = module.bedrock_knowledge_base.knowledge_base_id
}

output "knowledge_base_arn" {
  description = "Bedrock Knowledge Base ARN"
  value       = module.bedrock_knowledge_base.knowledge_base_arn
}

output "collection_arn" {
  description = "OpenSearch Serverless collection ARN"
  value       = module.bedrock_knowledge_base.collection_arn
}

output "collection_endpoint" {
  description = "OpenSearch Serverless collection endpoint"
  value       = module.bedrock_knowledge_base.collection_endpoint
}

output "collection_id" {
  description = "OpenSearch Serverless collection ID"
  value       = module.bedrock_knowledge_base.collection_id
}

output "s3_bucket_name" {
  description = "S3 bucket name for knowledge base documents (null when data_source_type = WEB)"
  value       = module.bedrock_knowledge_base.s3_bucket_name
}

output "kb_role_arn" {
  description = "IAM role ARN for the Bedrock Knowledge Base"
  value       = module.bedrock_knowledge_base.kb_role_arn
}

output "data_source_ids" {
  description = "Map of data source name to ID"
  value       = module.bedrock_knowledge_base.data_source_ids
}

output "data_sources" {
  description = "Map of data source configurations"
  value       = module.bedrock_knowledge_base.data_sources
}

output "data_source_id" {
  description = "DEPRECATED: Use data_source_ids instead. Returns first data source ID for backward compatibility."
  value       = module.bedrock_knowledge_base.data_source_id
}

output "vector_index_name" {
  description = "Name of the vector index in the AOSS collection"
  value       = module.bedrock_knowledge_base.vector_index_name
}

output "log_group_name" {
  description = "CloudWatch log group name for KB ingestion logs"
  value       = module.bedrock_knowledge_base.log_group_name
}

output "intermediate_storage_bucket_name" {
  description = "App bucket name used for Lambda hook intermediate storage"
  value       = module.bedrock_knowledge_base.intermediate_storage_bucket_name
}

output "intermediate_storage_prefix" {
  description = "S3 prefix within app bucket for intermediate storage"
  value       = module.bedrock_knowledge_base.intermediate_storage_prefix
}

output "intermediate_storage_uri" {
  description = "s3:// URI passed to the Bedrock data source as intermediate storage"
  value       = module.bedrock_knowledge_base.intermediate_storage_uri
}

output "transformation_lambda_arn" {
  description = "Lambda ARN wired as the POST_CHUNKING transformation"
  value       = module.bedrock_knowledge_base.transformation_lambda_arn
}

# =============================================================================
# COSINE KB OUTPUTS
# =============================================================================

output "cosine_knowledge_base_id" {
  description = "Bedrock Knowledge Base ID (cosine similarity index)"
  value       = module.bedrock_knowledge_base.cosine_knowledge_base_id
}

output "cosine_knowledge_base_arn" {
  description = "Bedrock Knowledge Base ARN (cosine similarity index)"
  value       = module.bedrock_knowledge_base.cosine_knowledge_base_arn
}

output "cosine_vector_index_name" {
  description = "Name of the cosine vector index in the AOSS collection"
  value       = module.bedrock_knowledge_base.cosine_vector_index_name
}

output "cosine_data_source_ids" {
  description = "Map of data source name to ID for the cosine KB"
  value       = module.bedrock_knowledge_base.cosine_data_source_ids
}

output "cosine_log_group_name" {
  description = "CloudWatch log group name for cosine KB ingestion logs"
  value       = module.bedrock_knowledge_base.cosine_log_group_name
}

# =============================================================================
# LAMBDA TRANSFORMATION FUNCTION OUTPUTS
# =============================================================================

output "lambda_function_arn" {
  description = "ARN of the Lambda transformation function"
  value       = var.create_lambda_transformation ? module.bedrock_kb_lambda.lambda_function_arn : null
}

output "lambda_function_name" {
  description = "Name of the Lambda transformation function"
  value       = var.create_lambda_transformation ? module.bedrock_kb_lambda.lambda_function_name : null
}

output "lambda_role_arn" {
  description = "ARN of the Lambda execution role"
  value       = var.create_lambda_transformation ? module.bedrock_kb_lambda.lambda_role_arn : null
}
