variable "project_name" {
  description = "Project prefix for naming/tagging"
  type        = string
  default     = "ai-agents-external"
}

# =============================================================================
# BEDROCK GUARDRAILS VARIABLES
# =============================================================================

variable "guardrail_name" {
  description = "Bedrock guardrail name. Defaults to <project_name>-guardrail-<environment>."
  type        = string
  default     = ""
}

# =============================================================================
# ELASTICACHE VARIABLES
# =============================================================================

variable "elasticache_node_type" {
  description = "ElastiCache node type for the app Valkey cluster"
  type        = string
  default     = "cache.t4g.small"
}

variable "elasticache_num_cache_nodes" {
  description = "Number of Valkey nodes (1 for dev, 2+ for prod HA)"
  type        = number
  default     = 1
}

# =============================================================================
# APP CONFIG SECRETS VARIABLES
# =============================================================================

variable "app_config_json" {
  description = "JSON payload for the app runtime config secret. Leave empty on first apply."
  type        = string
  sensitive   = true
  default     = "{}"
}

variable "openai_api_key" {
  description = "OpenAI API key written to the app config secret as OPENAI_API_KEY."
  type        = string
  sensitive   = true
  default     = ""
}

variable "grant_app_config_secret_access" {
  description = "Attach app-config GetSecretValue policy to backend and idgw roles. Set true after app-config-secrets stack has been applied once."
  type        = bool
  default     = false
}

variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "us-west-2"
}

variable "owner" {
  description = "Owner tag"
  type        = string
  default     = "tdi-architecture"
}

variable "common_tags" {
  description = "Additional common tags"
  type        = map(string)
  default     = {}
}

# LangGraph database
variable "langgraph_db_iam_auth_enabled" {
  description = "Enable IAM database authentication for LangGraph config DB"
  type        = bool
  default     = true
}

variable "ai_agents_iam_enabled" {
  description = "Create ai-agents IAM roles and pod identity associations (api + backend). Independent of DB IAM auth."
  type        = bool
  default     = true
}


variable "langgraph_db_instance_class" {
  description = "Aurora DB instance class. Use 'db.serverless' for Aurora Serverless v2."
  type        = string
  default     = "db.serverless"
}

variable "langgraph_db_serverless_min_capacity" {
  description = "Minimum ACUs for Aurora Serverless v2 LangGraph DB (dev: 0.5 allows scale-to-near-zero)"
  type        = number
  default     = 0.5
}

variable "langgraph_db_serverless_max_capacity" {
  description = "Maximum ACUs for Aurora Serverless v2 LangGraph DB"
  type        = number
  default     = 4
}

variable "langgraph_db_performance_insights_enabled" {
  description = "Enable Performance Insights for LangGraph DB"
  type        = bool
  default     = true
}

variable "langgraph_db_performance_insights_retention_period" {
  description = "Retention period in days for LangGraph DB Performance Insights data (7 or 731)."
  type        = number
  default     = 7
}

variable "langgraph_db_monitoring_interval" {
  description = "Enhanced Monitoring interval in seconds for LangGraph DB (0 disables). Valid values: 0, 1, 5, 10, 15, 30, 60."
  type        = number
  default     = 60
}

variable "langgraph_db_cloudwatch_logs_exports" {
  description = "List of log types to export to CloudWatch Logs for the LangGraph DB. Aurora PostgreSQL supports: postgresql"
  type        = list(string)
  default     = ["postgresql"]
}

variable "langgraph_db_reader_instance_count" {
  description = "Number of Aurora reader instances for the LangGraph config DB (0 = writer-only)."
  type        = number
  default     = 0
}

variable "langgraph_db_replica_instance_class" {
  description = "Instance class for LangGraph DB reader instances. Defaults to primary class."
  type        = string
  default     = null
}

variable "langgraph_db_create_proxy" {
  description = "Create an RDS Proxy for the LangGraph config DB"
  type        = bool
  default     = false
}

variable "langgraph_db_tooling_node_subnet_cidrs" {
  description = "CIDRs of the tooling VPC CNI pod subnets. Allows Argo Workflows CI pods (which get IPs from the CNI subnets) to run migrations against this DB over Transit Gateway. Set to [\"100.64.64.0/18\", \"100.64.128.0/18\", \"100.64.192.0/18\"] to enable."
  type        = list(string)
  default     = []
}

variable "langgraph_db_developer_vpn_cidrs" {
  description = "VPN CIDR ranges for developer read-only IDE access to Aurora (e.g. [\"172.24.0.0/16\"]). Creates SG rule, developer_readonly PostgreSQL role, and IAM policy. Leave empty to disable."
  type        = list(string)
  default     = []
}

variable "langgraph_db_engine_version" {
  description = "Aurora PostgreSQL engine version for LangGraph config DB"
  type        = string
  default     = "17.9"
}

variable "langgraph_db_allow_major_version_upgrade" {
  description = "Allow major engine version upgrades for the LangGraph config DB. Enable only during planned upgrade runs."
  type        = bool
  default     = false
}

variable "langgraph_db_apply_immediately" {
  description = "Apply LangGraph DB changes immediately instead of waiting for the next maintenance window."
  type        = bool
  default     = false
}

# LangGraph secrets
variable "create_langgraph_api_secret" {
  description = "Create the LangGraph API credentials secret"
  type        = bool
  default     = true
}

variable "langgraph_api_credentials_json" {
  description = "JSON payload for LangGraph API credentials"
  type        = string
  sensitive   = true
  default     = "{}"
}

# Bedrock Knowledge Base
variable "create_knowledge_base" {
  description = "Whether to create the Bedrock Knowledge Base and OpenSearch Serverless collection"
  type        = bool
  default     = true
}

variable "create_cosine_knowledge_base" {
  description = "Whether to create a backup cosine KB (disabled in dev, enabled in uat/prod for redundancy)"
  type        = bool
  default     = false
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

# Data source
variable "data_source_type" {
  description = "Data source type: S3 or WEB"
  type        = string
  default     = "WEB"
}

# Web crawler
variable "web_crawler_seed_urls" {
  description = "Seed URLs for the Bedrock web crawler"
  type        = list(string)
  default = [
    "https://www.okta.com/",
    "https://help.okta.com/en-us/content/index.htm",
    "https://support.okta.com",
  ]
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
  default = [
    ".*www\\.okta\\.com/blog/.*",
    ".*www\\.okta\\.com/products/.*",
    ".*www\\.okta\\.com/resources/.*",
    ".*www\\.okta\\.com/customer-identity/.*",
    ".*www\\.okta\\.com/workforce-identity/.*",
    ".*help\\.okta\\.com/en-us/content/.*",
    ".*support\\.okta\\.com/.*",
  ]
}

variable "web_crawler_exclusion_filters" {
  description = "Regex patterns — URLs matching any pattern are skipped"
  type        = list(string)
  default = [
    ".*\\.jpeg$",
    ".*\\.jpg$",
    ".*\\.png$",
    ".*\\.gif$",
    ".*\\.svg$",
    ".*\\.css$",
    ".*\\.js$",
    ".*\\.otf$",
    ".*\\.woff2?$",
    ".*\\.ico$",
    ".*\\.pdf$",
    ".*\\/netlify\\/.*",
    ".*\\/tests\\/.*",
    ".*\\/Resources\\/.*",
    ".*\\/i18n-util\\/.*",
    ".*\\/careers\\/.*",
    ".*\\/press-room\\/.*",
    ".*\\/legal\\/.*",
    ".*\\/privacy-policy\\/.*",
    ".*\\/terms-of-service\\/.*",
    ".*\\/investor-relations\\/.*",
    ".*\\/partners\\/.*",
    ".*\\?.*",
    ".*#.*",
  ]
}

# Chunking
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

variable "aoss_additional_data_access_principals" {
  description = "Additional IAM principal ARNs granted data access to the AOSS collection"
  type        = list(string)
  default     = []
}

variable "log_retention_days" {
  description = "CloudWatch log retention in days for KB ingestion logs"
  type        = number
  default     = 30
}

# =============================================================================
# API STACK VARIABLES
# =============================================================================


variable "api_nlb_name" {
  description = "Name of the internal NLB for ai-agents API (created by k8s AWS LBC). Empty until Phase 1 deploy creates the NLB."
  type        = string
  default     = ""
}

variable "nlb_backend_domain" {
  description = "Domain used as TLS SNI for the API GW → NLB hop. NLB must have an ACM cert covering this domain. Leave empty to use NLB private DNS name."
  type        = string
  default     = ""
}

variable "api_path_patterns" {
  description = "URL path patterns routed to the API Gateway origin."
  type        = list(string)
  default     = ["/api/*"]
}

variable "api_acm_certificate_arn" {
  description = "ACM certificate ARN (must be in us-east-1) for the CloudFront custom domain alias. Leave empty to use the default CloudFront certificate."
  type        = string
  default     = ""
}

variable "api_customer_domain" {
  description = "Customer-facing domain alias for the CloudFront distribution (e.g., chat.agents.okta.com). Leave empty until domain is confirmed."
  type        = string
  default     = ""
}

# =============================================================================
# IDGW STACK VARIABLES
# =============================================================================

variable "idgw_enabled" {
  description = "Create idgw IAM role, Pod Identity, secrets, and SSM parameters. Set false until the EKS cluster is provisioned."
  type        = bool
  default     = true
}

variable "idgw_ssm_auth_domain" {
  description = "OAuth/OIDC provider domain for idgw (e.g. dex-dev.us.auth0.com)"
  type        = string
  default     = ""
}

variable "idgw_ssm_client_id" {
  description = "OAuth client ID for idgw"
  type        = string
  default     = ""
}

variable "idgw_ssm_auth_audience" {
  description = "OAuth audience for idgw"
  type        = string
  default     = ""
}

variable "idgw_ssm_auth_issuer" {
  description = "OAuth token issuer URL for idgw. Leave empty to auto-derive from auth_domain."
  type        = string
  default     = ""
}

variable "idgw_ssm_auth_cookie_name" {
  description = "Name of the OAuth state cookie"
  type        = string
  default     = "state"
}

variable "idgw_ssm_session_cookie_name" {
  description = "Name of the session cookie"
  type        = string
  default     = "session-id"
}

# =============================================================================
# BEDROCK KB - SALESFORCE SYNC CONFIGURATION
# =============================================================================

variable "kb_create_sf_sync_config" {
  description = "Whether to create SSM configuration for Salesforce KB sync script"
  type        = bool
  default     = false
}

variable "kb_sf_account_creds_secret_name" {
  description = "Secrets Manager secret name containing Salesforce credentials"
  type        = string
  default     = "ai-agents-external-dev/salesforce/credentials"
}

variable "kb_sf_domain" {
  description = "Salesforce domain (test for sandbox, login for production)"
  type        = string
  default     = "test"
}

variable "kb_sf_kb_query" {
  description = "SOQL query to fetch Knowledge Articles from Salesforce"
  type        = string
  default     = "SELECT Id, Title, Overview__c, Resolution__c, Applies_To__c, Documentation_Text__c, Public_URL_Okta_Documentation_only__c, Knowledge_Base__c, PublishStatus, Language, CreatedBy.Name, ArticleCreatedDate, LastModifiedDate FROM Knowledge_Article__kav WHERE PublishStatus='Online' AND Public_URL_Okta_Documentation_only__c LIKE 'https://support.okta.com%'"
}

variable "kb_sf_s3_prefix" {
  description = "S3 prefix for Salesforce KB JSONL files within the app bucket"
  type        = string
  default     = "kb-documents/salesforce/"
}

variable "kb_sf_data_source_name" {
  description = "Name of the Bedrock data source for Salesforce KB (for lookup in data_sources list)"
  type        = string
  default     = "salesforce-kb"
}

# =============================================================================
# KB INGESTION ORCHESTRATION STACK VARIABLES
# =============================================================================

variable "kb_ingestion_enabled" {
  description = "Enable KB ingestion orchestration infrastructure"
  type        = bool
  default     = true
}

variable "kb_ingestion_timeout" {
  description = "Lambda timeout in seconds for KB ingestion orchestrator"
  type        = number
  default     = 900
}

variable "kb_ingestion_memory_size" {
  description = "Lambda memory size in MB for KB ingestion orchestrator"
  type        = number
  default     = 512
}

variable "kb_ingestion_log_level" {
  description = "Lambda log level for KB ingestion orchestrator (DEBUG, INFO, WARN, ERROR)"
  type        = string
  default     = "INFO"
}

variable "kb_ingestion_log_retention_days" {
  description = "CloudWatch Logs retention in days for KB ingestion orchestrator"
  type        = number
  default     = 90
}

variable "kb_ingestion_enable_alarms" {
  description = "Enable CloudWatch alarms for KB ingestion monitoring"
  type        = bool
  default     = true
}

variable "kb_ingestion_sns_topic_arn" {
  description = "SNS topic ARN for KB ingestion CloudWatch alarm notifications (optional)"
  type        = string
  default     = ""
}

# =============================================================================
# MCP STACK VARIABLES
# =============================================================================

variable "create_salesforce_service_account_secret" {
  description = "Create the Salesforce service account secret"
  type        = bool
  default     = true
}

variable "salesforce_service_account_secret_name" {
  description = "Override for Salesforce service account secret name in Secrets Manager"
  type        = string
  default     = "ai-agents-external-dev/mcp-server/salesforce-service-account-secret"
}

variable "salesforce_service_account_secret" {
  description = "Salesforce service account secret value"
  type        = string
  sensitive   = true
  default     = ""
}
