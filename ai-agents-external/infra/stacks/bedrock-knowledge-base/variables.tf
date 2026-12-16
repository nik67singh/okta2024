# =============================================================================
# BEDROCK KNOWLEDGE BASE STACK - VARIABLES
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

variable "create_cosine_knowledge_base" {
  description = "Whether to create a second vector index (cosinesimil) and Bedrock KB alongside the existing L2 index"
  type        = bool
  default     = false
}

variable "knowledge_base_description" {
  description = "Description for the Bedrock Knowledge Base"
  type        = string
  default     = "Knowledge base for AI agents managed by ai-agents-external"
}

# -----------------------------------------------------------------------------
# Embedding model
# -----------------------------------------------------------------------------

variable "embedding_model_id" {
  description = "Bedrock embedding model ID used for vectorization"
  type        = string
  default     = "cohere.embed-english-v3"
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
    type        = string

    s3_bucket_arn       = optional(string, "")
    s3_inclusion_prefix = optional(string, "")

    web_seed_urls         = optional(list(string), [])
    web_crawler_scope     = optional(string, "HOST_ONLY")
    web_rate_limit        = optional(number, 300)
    web_inclusion_filters = optional(list(string), [])
    web_exclusion_filters = optional(list(string), [])

    chunking_strategy              = optional(string, "FIXED_SIZE")
    hierarchical_parent_max_tokens = optional(number, 1500)
    hierarchical_child_max_tokens  = optional(number, 300)
    hierarchical_overlap_tokens    = optional(number, 60)
    fixed_size_max_tokens          = optional(number, 300)
    fixed_size_overlap_percentage  = optional(number, 20)

    enable_lambda_transformation = optional(bool, false)
  }))
  default = []
}

# -----------------------------------------------------------------------------
# Legacy single data source (deprecated, kept for backward compatibility)
# -----------------------------------------------------------------------------

variable "data_source_type" {
  description = "DEPRECATED: Use data_sources list instead."
  type        = string
  default     = ""
}

# -----------------------------------------------------------------------------
# Web crawler
# -----------------------------------------------------------------------------

variable "web_crawler_seed_urls" {
  description = "Seed URLs for the Bedrock web crawler"
  type        = list(string)
  default     = []
}

variable "web_crawler_scope" {
  description = "Crawler scope: HOST_ONLY, SUBDOMAINS, or DEFAULT"
  type        = string
  default     = "HOST_ONLY"
}

variable "web_crawler_rate_limit" {
  description = "Maximum pages per minute the crawler will fetch"
  type        = number
  default     = 50
}

variable "web_crawler_inclusion_filters" {
  description = "Regex patterns — only URLs matching at least one pattern are crawled"
  type        = list(string)
  default     = []
}

variable "web_crawler_exclusion_filters" {
  description = "Regex patterns — URLs matching any pattern are skipped"
  type        = list(string)
  default     = []
}

# -----------------------------------------------------------------------------
# Chunking
# -----------------------------------------------------------------------------

variable "chunking_strategy" {
  description = "Chunking strategy: HIERARCHICAL, FIXED_SIZE, SEMANTIC, or NONE"
  type        = string
  default     = "HIERARCHICAL"
}

variable "hierarchical_parent_max_tokens" {
  description = "Max tokens for parent chunks"
  type        = number
  default     = 1500
}

variable "hierarchical_child_max_tokens" {
  description = "Max tokens for child chunks"
  type        = number
  default     = 300
}

variable "hierarchical_overlap_tokens" {
  description = "Overlap tokens between chunks"
  type        = number
  default     = 60
}

variable "fixed_size_max_tokens" {
  description = "Max tokens per chunk (FIXED_SIZE strategy)"
  type        = number
  default     = 512
}

variable "fixed_size_overlap_percentage" {
  description = "Overlap percentage between chunks (FIXED_SIZE strategy)"
  type        = number
  default     = 20
}

variable "aoss_additional_data_access_principals" {
  description = "Additional IAM principal ARNs granted data access to the AOSS collection"
  type        = list(string)
  default     = []
}

variable "vector_index_force_destroy" {
  description = "Allow Terraform to delete the vector index even when it contains data. Keep false in prod."
  type        = bool
  default     = false
}

variable "log_retention_days" {
  description = "CloudWatch log retention in days for KB ingestion logs"
  type        = number
  default     = 30
}

# -----------------------------------------------------------------------------
# Lambda transformation hook (optional)
# -----------------------------------------------------------------------------

variable "enable_lambda_transformation" {
  description = "Enable a POST_CHUNKING Lambda transformation hook on the data source"
  type        = bool
  default     = false
}

variable "transformation_lambda_arn" {
  description = "ARN of the Lambda wired as the POST_CHUNKING transformation (e.g. arn:aws:lambda:us-west-2:<acct>:function:<name>:live). Required when enable_lambda_transformation = true. Placeholder value is accepted for initial plans."
  type        = string
  default     = ""
}

variable "transformation_step" {
  description = "Ingestion step at which the Lambda hook fires. Bedrock currently supports POST_CHUNKING."
  type        = string
  default     = "POST_CHUNKING"
}

variable "intermediate_storage_bucket_name" {
  description = "Name of existing S3 app bucket for Lambda transformation intermediate storage. Required when enable_lambda_transformation is true."
  type        = string
  default     = ""
}

variable "intermediate_storage_prefix" {
  description = "S3 key prefix within the app bucket for intermediate storage (e.g., 'bedrock-kb-intermediate/')."
  type        = string
  default     = "bedrock-kb-intermediate/"
}

# -----------------------------------------------------------------------------
# Lambda Transformation Function (optional)
# -----------------------------------------------------------------------------

variable "create_lambda_transformation" {
  description = "Whether to create the Lambda transformation function via Terraform. If false, you must provide transformation_lambda_arn manually."
  type        = bool
  default     = false
}

variable "lambda_function_name" {
  description = "Lambda function name for chunk cleaning"
  type        = string
  default     = "bedrock-chunk-cleaner"
}

variable "lambda_handler" {
  description = "Lambda handler entrypoint"
  type        = string
  default     = "handler.lambda_handler"
}

variable "lambda_runtime" {
  description = "Lambda Python runtime version"
  type        = string
  default     = "python3.13"
}

variable "lambda_timeout" {
  description = "Lambda timeout in seconds"
  type        = number
  default     = 300
}

variable "lambda_memory_size" {
  description = "Lambda memory size in MB"
  type        = number
  default     = 512
}

variable "lambda_log_level" {
  description = "Lambda log level (DEBUG, INFO, WARNING, ERROR)"
  type        = string
  default     = "INFO"
}

variable "lambda_source_path" {
  description = "Path to Lambda source code directory (must contain handler.py and requirements.txt). Required when create_lambda_transformation = true."
  type        = string
  default     = ""
}

# -----------------------------------------------------------------------------
# SSM - Salesforce KB Sync Configuration
# -----------------------------------------------------------------------------

variable "ssm_prefix_kb" {
  description = "Full SSM Parameter Store path prefix for KB support scripts (e.g. \"/CSExternal/Dev/KB\"). All KB support script parameters are created under this prefix."
  type        = string
  default     = ""
}

variable "create_sf_kb_sync_config" {
  description = "Whether to create SSM configuration for Salesforce KB sync script"
  type        = bool
  default     = false
}

variable "create_sf_account_secret" {
  description = "Whether to create the Salesforce credentials secret in Secrets Manager (with placeholder values)"
  type        = bool
  default     = false
}

variable "sf_account_creds_secret_name" {
  description = "Secrets Manager secret name containing Salesforce credentials (username, password, client_id, client_secret). Must follow ai-agents-external-<env>/* pattern for CI access."
  type        = string
  default     = "ai-agents-external-prod/salesforce/credentials"
}

variable "sf_domain" {
  description = "Salesforce domain (okta.my for production, test for sandbox, login for legacy)"
  type        = string
  default     = "okta.my"
}

variable "sf_kb_query" {
  description = "SOQL query to fetch Knowledge Articles from Salesforce"
  type        = string
  default     = "SELECT Id, Title, Overview__c, Resolution__c, Applies_To__c, Documentation_Text__c, Public_URL_Okta_Documentation_only__c, Knowledge_Base__c, PublishStatus, Language, CreatedBy.Name, ArticleCreatedDate, LastModifiedDate FROM Knowledge_Article__kav WHERE PublishStatus='Online' AND Public_URL_Okta_Documentation_only__c LIKE 'https://support.okta.com%'"
}

variable "sf_s3_prefix" {
  description = "S3 prefix for Salesforce KB JSONL files within the app bucket"
  type        = string
  default     = "kb-documents/salesforce/"
}

variable "sf_data_source_name" {
  description = "Name of the Bedrock data source for Salesforce KB (used to lookup data_source_id from data_sources list)"
  type        = string
  default     = "salesforce-kb"
}

variable "sf_knowledge_base_id" {
  description = "Bedrock Knowledge Base ID for Salesforce sync (used when create_knowledge_base = false)"
  type        = string
  default     = ""
}

variable "sf_data_source_id" {
  description = "Bedrock Data Source ID for Salesforce sync (used when create_knowledge_base = false)"
  type        = string
  default     = ""
}
