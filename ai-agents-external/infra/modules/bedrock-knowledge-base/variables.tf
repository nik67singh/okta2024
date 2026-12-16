# =============================================================================
# BEDROCK KNOWLEDGE BASE MODULE - VARIABLES
# =============================================================================

# -----------------------------------------------------------------------------
# General
# -----------------------------------------------------------------------------

variable "project_name" {
  description = "Project prefix for naming/tagging"
  type        = string
}

variable "environment" {
  description = "Environment name (dev, uat, prod)"
  type        = string
}

variable "common_tags" {
  description = "Common tags applied to all resources"
  type        = map(string)
  default     = {}
}

variable "create_knowledge_base" {
  description = "Whether to create the Bedrock Knowledge Base and OpenSearch Serverless collection"
  type        = bool
  default     = true
}

variable "knowledge_base_name" {
  description = "Logical name suffix for the knowledge base and related resources"
  type        = string
  default     = "ai-agents-kb"
}

variable "knowledge_base_description" {
  description = "Description for the Bedrock Knowledge Base"
  type        = string
  default     = "Knowledge base for AI agents managed by ai-agents-external"
}

variable "create_cosine_knowledge_base" {
  description = "Whether to create a second vector index (cosinesimil) and Bedrock KB alongside the existing L2 index. Both indices live in the same AOSS collection."
  type        = bool
  default     = false
}

# -----------------------------------------------------------------------------
# Embedding model
# -----------------------------------------------------------------------------

variable "embedding_model_id" {
  description = "Bedrock embedding model ID used for vectorization"
  type        = string
  default     = "amazon.titan-embed-text-v2:0"
}

variable "vector_dimensions" {
  description = "Embedding vector dimensions (must match the embedding model)"
  type        = number
  default     = 1024
}

# -----------------------------------------------------------------------------
# Vector index field mapping
# -----------------------------------------------------------------------------

variable "vector_index_name" {
  description = "Name of the vector index inside the AOSS collection"
  type        = string
  default     = "bedrock-knowledge-base-default-index"
}

variable "vector_field_name" {
  description = "Field name for the embedding vector in the AOSS index"
  type        = string
  default     = "bedrock-knowledge-base-default-vector"
}

variable "text_field_name" {
  description = "Field name for the text content in the AOSS index"
  type        = string
  default     = "AMAZON_BEDROCK_TEXT_CHUNK"
}

variable "metadata_field_name" {
  description = "Field name for document metadata in the AOSS index"
  type        = string
  default     = "AMAZON_BEDROCK_METADATA"
}

# -----------------------------------------------------------------------------
# Data sources - supports multiple S3 and/or Web data sources per KB
# -----------------------------------------------------------------------------

variable "data_sources" {
  description = "List of data source configurations. Each can be S3 or WEB type with independent settings."
  type = list(object({
    name        = string
    description = optional(string, "")
    type        = string # S3 or WEB

    # S3 configuration (used when type = S3)
    s3_bucket_arn       = optional(string, "")
    s3_inclusion_prefix = optional(string, "")

    # Web crawler configuration (used when type = WEB)
    web_seed_urls         = optional(list(string), [])
    web_crawler_scope     = optional(string, "HOST_ONLY")
    web_rate_limit        = optional(number, 300)
    web_inclusion_filters = optional(list(string), [])
    web_exclusion_filters = optional(list(string), [])

    # Chunking configuration (per data source)
    chunking_strategy              = optional(string, "FIXED_SIZE")
    hierarchical_parent_max_tokens = optional(number, 1500)
    hierarchical_child_max_tokens  = optional(number, 300)
    hierarchical_overlap_tokens    = optional(number, 60)
    fixed_size_max_tokens          = optional(number, 300)
    fixed_size_overlap_percentage  = optional(number, 20)

    # Lambda transformation hook (per data source)
    enable_lambda_transformation = optional(bool, false)
  }))
  default = []

  validation {
    condition     = alltrue([for ds in var.data_sources : contains(["S3", "WEB"], ds.type)])
    error_message = "Each data source type must be S3 or WEB."
  }

  validation {
    condition     = alltrue([for ds in var.data_sources : contains(["HIERARCHICAL", "FIXED_SIZE", "SEMANTIC", "NONE"], ds.chunking_strategy)])
    error_message = "Each data source chunking_strategy must be HIERARCHICAL, FIXED_SIZE, SEMANTIC, or NONE."
  }
}

# -----------------------------------------------------------------------------
# Legacy single data source variables (deprecated, kept for backward compat)
# -----------------------------------------------------------------------------

variable "data_source_type" {
  description = "DEPRECATED: Use data_sources list instead. Legacy single data source type: S3 or WEB"
  type        = string
  default     = ""
}

variable "web_crawler_seed_urls" {
  description = "DEPRECATED: Use data_sources list instead."
  type        = list(string)
  default     = []
}

variable "web_crawler_scope" {
  description = "DEPRECATED: Use data_sources list instead."
  type        = string
  default     = "HOST_ONLY"
}

variable "web_crawler_rate_limit" {
  description = "DEPRECATED: Use data_sources list instead."
  type        = number
  default     = 50
}

variable "web_crawler_inclusion_filters" {
  description = "DEPRECATED: Use data_sources list instead."
  type        = list(string)
  default     = []
}

variable "web_crawler_exclusion_filters" {
  description = "DEPRECATED: Use data_sources list instead."
  type        = list(string)
  default     = []
}

# -----------------------------------------------------------------------------
# Legacy chunking configuration (deprecated, moved to per-data-source config)
# -----------------------------------------------------------------------------

variable "chunking_strategy" {
  description = "DEPRECATED: Use data_sources[].chunking_strategy instead."
  type        = string
  default     = ""
}

variable "hierarchical_parent_max_tokens" {
  description = "DEPRECATED: Use data_sources[].hierarchical_parent_max_tokens instead."
  type        = number
  default     = 1500
}

variable "hierarchical_child_max_tokens" {
  description = "DEPRECATED: Use data_sources[].hierarchical_child_max_tokens instead."
  type        = number
  default     = 300
}

variable "hierarchical_overlap_tokens" {
  description = "DEPRECATED: Use data_sources[].hierarchical_overlap_tokens instead."
  type        = number
  default     = 60
}

variable "fixed_size_max_tokens" {
  description = "DEPRECATED: Use data_sources[].fixed_size_max_tokens instead."
  type        = number
  default     = 512
}

variable "fixed_size_overlap_percentage" {
  description = "DEPRECATED: Use data_sources[].fixed_size_overlap_percentage instead."
  type        = number
  default     = 20
}

# -----------------------------------------------------------------------------
# AOSS data access — additional principals
# -----------------------------------------------------------------------------

variable "aoss_additional_data_access_principals" {
  description = "Additional IAM principal ARNs granted data access to the AOSS collection (e.g., MCP server roles)"
  type        = list(string)
  default     = []
}

variable "vector_index_force_destroy" {
  description = "Allow Terraform to delete the vector index even when it contains data. Safe to enable in nonprod; keep false in prod to prevent accidental data loss during taints or config changes."
  type        = bool
  default     = false
}

# -----------------------------------------------------------------------------
# Logging
# -----------------------------------------------------------------------------

variable "log_retention_days" {
  description = "CloudWatch log retention in days for KB ingestion logs"
  type        = number
  default     = 30
}

# -----------------------------------------------------------------------------
# Custom transformation Lambda hook (optional, modeled after 050 reference KB)
# -----------------------------------------------------------------------------
# When enabled, Bedrock hands off POST_CHUNKING output to a Lambda via an
# intermediate S3 bucket. The Lambda reads the staged JSON, transforms/archives
# it, and writes the result back to the same bucket for Bedrock to re-ingest.
# Reference: account 050752611625, KB QFIKK7VSTW, data source Z1VUCQGIWZ.
# -----------------------------------------------------------------------------

variable "enable_lambda_transformation" {
  description = "Enable a POST_CHUNKING Lambda transformation hook on the data source"
  type        = bool
  default     = false
}

variable "transformation_lambda_arn" {
  description = "ARN of the Lambda function (optionally with a version/alias suffix, e.g. :live) invoked as the POST_CHUNKING transformation. Required when enable_lambda_transformation = true."
  type        = string
  default     = ""

  validation {
    condition = (
      !var.enable_lambda_transformation ||
      (
        length(trimspace(var.transformation_lambda_arn)) > 0 &&
        can(regex("^arn:(aws|aws-us-gov|aws-cn):lambda:[a-z0-9-]+:[0-9]{12}:function:[A-Za-z0-9-_]+(?::[A-Za-z0-9-_]+)?$", trimspace(var.transformation_lambda_arn)))
      )
    )
    error_message = "transformation_lambda_arn must be a non-empty Lambda function ARN (optionally including a version or alias suffix) when enable_lambda_transformation is true."
  }
}

variable "transformation_step" {
  description = "Ingestion step at which the Lambda hook fires. Bedrock currently supports POST_CHUNKING."
  type        = string
  default     = "POST_CHUNKING"

  validation {
    condition     = contains(["POST_CHUNKING"], var.transformation_step)
    error_message = "transformation_step must be POST_CHUNKING."
  }
}

variable "intermediate_storage_bucket_name" {
  description = "Name of existing S3 bucket to use for Lambda transformation intermediate storage. Should reference the environment app bucket (e.g., ai-agents-external-dev-us-west-2-{account_id}). Required when enable_lambda_transformation is true."
  type        = string
  default     = ""
}

variable "intermediate_storage_prefix" {
  description = "S3 key prefix within the app bucket for Lambda transformation intermediate storage (e.g., 'bedrock-kb-intermediate/'). Recommended to organize data within the shared app bucket."
  type        = string
  default     = "bedrock-kb-intermediate/"
}
