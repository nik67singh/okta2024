# =============================================================================
# BEDROCK KNOWLEDGE BASE STACK
# =============================================================================
# Wraps the bedrock-knowledge-base module for per-environment provisioning.
# Supports both S3 and Web Crawler data source types.
# Optionally creates Lambda transformation function for POST_CHUNKING.
# =============================================================================

# =============================================================================
# Lambda Transformation Function (Optional)
# =============================================================================

module "bedrock_kb_lambda" {
  source = "../../modules/bedrock-kb-lambda"

  project_name = var.project_name
  environment  = var.environment
  common_tags  = var.common_tags

  create_lambda      = var.create_lambda_transformation
  function_name      = var.lambda_function_name
  lambda_handler     = var.lambda_handler
  lambda_runtime     = var.lambda_runtime
  lambda_timeout     = var.lambda_timeout
  lambda_memory_size = var.lambda_memory_size
  log_level          = var.lambda_log_level

  # Lambda source code path - Terraform handles packaging
  lambda_source_path = var.lambda_source_path

  # S3 transformation bucket
  transformation_bucket_arn = "arn:aws:s3:::${var.intermediate_storage_bucket_name}"

  # KB IDs for Lambda invoke permission (set after KB creation)
  knowledge_base_ids = var.create_knowledge_base && var.create_lambda_transformation ? [
    module.bedrock_knowledge_base.knowledge_base_id
  ] : []

  log_retention_days = var.log_retention_days
}

# =============================================================================
# Bedrock Knowledge Base
# =============================================================================

module "bedrock_knowledge_base" {
  source = "../../modules/bedrock-knowledge-base"

  project_name = var.project_name
  environment  = var.environment
  common_tags  = var.common_tags

  create_knowledge_base        = var.create_knowledge_base
  create_cosine_knowledge_base = var.create_cosine_knowledge_base
  knowledge_base_name          = var.knowledge_base_name
  knowledge_base_description   = var.knowledge_base_description
  embedding_model_id           = var.embedding_model_id
  vector_dimensions            = var.vector_dimensions

  # Vector index field mapping
  vector_index_name   = var.vector_index_name
  vector_field_name   = var.vector_field_name
  text_field_name     = var.text_field_name
  metadata_field_name = var.metadata_field_name

  # Data sources (new multi-source pattern or legacy single source)
  data_sources                   = var.data_sources
  data_source_type               = var.data_source_type
  web_crawler_seed_urls          = var.web_crawler_seed_urls
  web_crawler_scope              = var.web_crawler_scope
  web_crawler_rate_limit         = var.web_crawler_rate_limit
  web_crawler_inclusion_filters  = var.web_crawler_inclusion_filters
  web_crawler_exclusion_filters  = var.web_crawler_exclusion_filters
  chunking_strategy              = var.chunking_strategy
  hierarchical_parent_max_tokens = var.hierarchical_parent_max_tokens
  hierarchical_child_max_tokens  = var.hierarchical_child_max_tokens
  hierarchical_overlap_tokens    = var.hierarchical_overlap_tokens
  fixed_size_max_tokens          = var.fixed_size_max_tokens
  fixed_size_overlap_percentage  = var.fixed_size_overlap_percentage

  # AOSS access
  aoss_additional_data_access_principals = var.aoss_additional_data_access_principals
  vector_index_force_destroy             = var.vector_index_force_destroy

  # Logging
  log_retention_days = var.log_retention_days

  # Lambda transformation hook
  enable_lambda_transformation     = var.enable_lambda_transformation
  transformation_lambda_arn        = var.create_lambda_transformation ? module.bedrock_kb_lambda.lambda_function_arn : var.transformation_lambda_arn
  transformation_step              = var.transformation_step
  intermediate_storage_bucket_name = var.intermediate_storage_bucket_name
  intermediate_storage_prefix      = var.intermediate_storage_prefix
}
