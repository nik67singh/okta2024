# =============================================================================
# BEDROCK KNOWLEDGE BASE MODULE - OUTPUTS
# =============================================================================

output "knowledge_base_id" {
  description = "Bedrock Knowledge Base ID"
  value       = var.create_knowledge_base ? aws_bedrockagent_knowledge_base.main[0].id : null
}

output "knowledge_base_arn" {
  description = "Bedrock Knowledge Base ARN"
  value       = var.create_knowledge_base ? aws_bedrockagent_knowledge_base.main[0].arn : null
}

output "collection_arn" {
  description = "OpenSearch Serverless collection ARN"
  value       = var.create_knowledge_base ? aws_opensearchserverless_collection.main[0].arn : null
}

output "collection_endpoint" {
  description = "OpenSearch Serverless collection endpoint"
  value       = var.create_knowledge_base ? aws_opensearchserverless_collection.main[0].collection_endpoint : null
}

output "collection_id" {
  description = "OpenSearch Serverless collection ID"
  value       = var.create_knowledge_base ? aws_opensearchserverless_collection.main[0].id : null
}

output "s3_bucket_name" {
  description = "S3 bucket name for knowledge base documents (null when using external bucket or no S3 data sources)"
  value       = var.create_knowledge_base && local.needs_kb_documents_bucket ? aws_s3_bucket.kb_documents[0].id : null
}

output "s3_bucket_arn" {
  description = "S3 bucket ARN for knowledge base documents (null when using external bucket or no S3 data sources)"
  value       = var.create_knowledge_base && local.needs_kb_documents_bucket ? aws_s3_bucket.kb_documents[0].arn : null
}

output "kb_role_arn" {
  description = "IAM role ARN for the Bedrock Knowledge Base"
  value       = var.create_knowledge_base ? aws_iam_role.bedrock_kb[0].arn : null
}

output "data_source_ids" {
  description = "Map of data source name to ID"
  value       = var.create_knowledge_base ? { for k, v in aws_bedrockagent_data_source.main : k => v.data_source_id } : {}
}

output "data_source_id" {
  description = "DEPRECATED: Use data_source_ids instead. Returns first data source ID for backward compatibility."
  value = var.create_knowledge_base && length(aws_bedrockagent_data_source.main) > 0 ? (
    values(aws_bedrockagent_data_source.main)[0].data_source_id
  ) : null
}

output "data_sources" {
  description = "Map of data source configurations"
  value = var.create_knowledge_base ? { for k, v in aws_bedrockagent_data_source.main : k => {
    id          = v.data_source_id
    name        = v.name
    type        = local.data_sources_list[index([for ds in local.data_sources_list : ds.name], k)].type
    description = v.description
  } } : {}
}

output "vector_index_name" {
  description = "Name of the vector index in the AOSS collection"
  value       = var.vector_index_name
}

output "log_group_name" {
  description = "CloudWatch log group name for KB ingestion logs"
  value       = var.create_knowledge_base ? aws_cloudwatch_log_group.kb_ingestion[0].name : null
}

output "intermediate_storage_bucket_name" {
  description = "S3 bucket staging POST_CHUNKING payloads for the Lambda hook (references existing app bucket)"
  value       = var.create_knowledge_base && local.has_lambda_hooks ? var.intermediate_storage_bucket_name : null
}

output "intermediate_storage_prefix" {
  description = "S3 prefix within app bucket for intermediate storage"
  value       = var.create_knowledge_base && local.has_lambda_hooks ? var.intermediate_storage_prefix : null
}

output "intermediate_storage_uri" {
  description = "s3:// URI passed to the Bedrock data source as intermediate storage (null when hook disabled)"
  value       = local.has_lambda_hooks ? local.intermediate_storage_uri : null
}

output "transformation_lambda_arn" {
  description = "Lambda ARN wired as the POST_CHUNKING transformation (null when hook disabled)"
  value       = local.has_lambda_hooks ? var.transformation_lambda_arn : null
}

# =============================================================================
# BACKUP KNOWLEDGE BASE OUTPUTS (COSINE SIMILARITY)
# =============================================================================

output "cosine_knowledge_base_id" {
  description = "Backup Knowledge Base ID (cosine similarity index)"
  value       = local.create_backup_cosine ? aws_bedrockagent_knowledge_base.backup[0].id : null
}

output "cosine_knowledge_base_arn" {
  description = "Backup Knowledge Base ARN (cosine similarity index)"
  value       = local.create_backup_cosine ? aws_bedrockagent_knowledge_base.backup[0].arn : null
}

output "cosine_vector_index_name" {
  description = "Name of the backup cosine vector index in the AOSS collection"
  value       = local.create_backup_cosine ? local.cosine_vector_index_name : null
}

output "cosine_data_source_ids" {
  description = "Map of data source name to ID for the backup KB"
  value       = local.create_backup_cosine ? { for k, v in aws_bedrockagent_data_source.backup : k => v.data_source_id } : {}
}

output "cosine_log_group_name" {
  description = "CloudWatch log group name for backup KB ingestion logs"
  value       = local.create_backup_cosine ? aws_cloudwatch_log_group.kb_ingestion_backup[0].name : null
}
