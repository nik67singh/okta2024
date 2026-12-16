# =============================================================================
# DEV ENVIRONMENT - MAIN
# =============================================================================
# Orchestrates AI agent + MCP infrastructure stacks for the development environment.
# LangSmith is handled by litellm-infra-external.
# =============================================================================

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = merge(
      {
        Environment = local.environment
        ManagedBy   = "OpenTofu"
        Project     = var.project_name
        Owner       = var.owner
      },
      var.common_tags
    )
  }
}

# WAF (CloudFront scope) and ACM certificates for CloudFront aliases must be in us-east-1.
provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"

  default_tags {
    tags = merge(
      {
        Environment = local.environment
        ManagedBy   = "OpenTofu"
        Project     = var.project_name
        Owner       = var.owner
      },
      var.common_tags
    )
  }
}

# The opensearch provider creates the vector index inside the AOSS collection.
# It connects to the AOSS endpoint using SigV4 authentication (same AWS creds).
#
# Two-phase deploy required on initial rollout (provider url must be concrete at init):
#   Phase 1: tofu apply -target=module.bedrock_knowledge_base
#            (creates the AOSS collection; produces a concrete endpoint URL)
#   Phase 2: tofu apply
#            (creates the vector index and remaining KB resources)
#
# When create_knowledge_base = false the endpoint output is null; coalesce
# substitutes a placeholder URL so the provider block remains valid.
provider "opensearch" {
  url               = coalesce(module.bedrock_knowledge_base.collection_endpoint, "https://placeholder.aoss.us-west-2.amazonaws.com")
  aws_region        = var.aws_region
  sign_aws_requests = true
  healthcheck       = false
}

# =============================================================================
# LANGRAPH DATABASE STACK
# =============================================================================

module "langgraph_database" {
  source = "../../stacks/langgraph-database"

  project_name = var.project_name
  environment  = local.environment
  common_tags  = local.common_tags

  iam_database_authentication_enabled = var.langgraph_db_iam_auth_enabled

  instance_class                        = var.langgraph_db_instance_class
  serverless_min_capacity               = var.langgraph_db_serverless_min_capacity
  serverless_max_capacity               = var.langgraph_db_serverless_max_capacity
  performance_insights_enabled          = var.langgraph_db_performance_insights_enabled
  performance_insights_retention_period = var.langgraph_db_performance_insights_retention_period
  monitoring_interval                   = var.langgraph_db_monitoring_interval
  enabled_cloudwatch_logs_exports       = var.langgraph_db_cloudwatch_logs_exports

  deletion_protection         = true
  reader_instance_count       = var.langgraph_db_reader_instance_count
  replica_instance_class      = var.langgraph_db_replica_instance_class
  create_db_proxy             = var.langgraph_db_create_proxy
  tooling_node_subnet_cidrs   = var.langgraph_db_tooling_node_subnet_cidrs
  developer_vpn_cidrs         = var.langgraph_db_developer_vpn_cidrs
  engine_version              = var.langgraph_db_engine_version
  allow_major_version_upgrade = var.langgraph_db_allow_major_version_upgrade
  apply_immediately           = var.langgraph_db_apply_immediately
}

# =============================================================================
# ELASTICACHE STACK — Dedicated Valkey cluster
# =============================================================================

module "elasticache" {
  source = "../../stacks/elasticache"

  project_name = var.project_name
  environment  = local.environment
  common_tags  = local.common_tags

  node_type         = var.elasticache_node_type
  num_cache_nodes   = var.elasticache_num_cache_nodes
  apply_immediately = true # dev: apply immediately
}

# =============================================================================
# APP CONFIG SECRETS STACK
# =============================================================================

module "app_config_secrets" {
  source = "../../stacks/app-config-secrets"

  project_name = var.project_name
  environment  = local.environment
  common_tags  = local.common_tags

  app_config_json = var.app_config_json
  openai_api_key  = var.openai_api_key

  # Wire Redis URLs from elasticache stack — merged into the final secret JSON
  redis_url      = module.elasticache.acl_enabled ? null : module.elasticache.redis_url
  acl_redis_urls = module.elasticache.acl_enabled ? module.elasticache.acl_service_urls : {}
}

# =============================================================================
# AI AGENTS IAM STACK
# =============================================================================

module "ai_agents_iam" {
  source = "../../stacks/ai-agents-iam"

  project_name = var.project_name
  environment  = local.environment
  common_tags  = local.common_tags

  enabled          = var.ai_agents_iam_enabled
  iam_resource_arn = module.langgraph_database.iam_resource_arn

  ssm_prefix_backend             = "/CSExternal/Dev/Backend"
  ssm_prefix_mcp                 = "/CSExternal/Dev/McpServer"
  grant_app_config_secret_access = var.grant_app_config_secret_access
  app_config_secret_arn          = module.app_config_secrets.app_config_secret_arn
  app_config_kms_key_arn         = module.app_config_secrets.app_config_kms_key_arn
}


# =============================================================================
# LANGRAPH SECRETS STACK
# =============================================================================

module "langgraph_secrets" {
  source = "../../stacks/langgraph-secrets"

  project_name = var.project_name
  environment  = local.environment
  common_tags  = local.common_tags

  create_langgraph_api_secret    = var.create_langgraph_api_secret
  langgraph_api_secret_name      = "ai-agents-external/langgraph-api-credentials-dev"
  langgraph_api_credentials_json = var.langgraph_api_credentials_json
}

# =============================================================================
# AI AGENTS ECR STACK
# =============================================================================

module "ai_agents_ecr" {
  source = "../../stacks/ai-agents-ecr"

  project_name                    = var.project_name
  environment                     = local.environment
  common_tags                     = local.common_tags
  create_sandbox_ecr_repositories = true
}

# =============================================================================
# MCP SECRETS STACK   (deferred — uncomment when ready to provision)
# =============================================================================

module "mcp_secrets" {
  source = "../../stacks/mcp-secrets"

  project_name = var.project_name
  environment  = local.environment
  common_tags  = local.common_tags

  create_salesforce_service_account_secret = var.create_salesforce_service_account_secret
  salesforce_service_account_secret_name   = var.salesforce_service_account_secret_name
  salesforce_service_account_secret        = var.salesforce_service_account_secret
}

# =============================================================================
# BEDROCK KNOWLEDGE BASE STACK
# =============================================================================

module "bedrock_knowledge_base" {
  source = "../../stacks/bedrock-knowledge-base"

  project_name = var.project_name
  environment  = local.environment
  common_tags  = local.common_tags

  # KB configuration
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

  # Multi-datasource configuration (4 sources: 3 web + 1 S3)
  data_sources = local.kb_data_sources

  # Access and logging
  aoss_additional_data_access_principals = var.aoss_additional_data_access_principals
  log_retention_days                     = var.log_retention_days

  # SSM configuration for Salesforce KB sync
  ssm_prefix_kb                = "/CSExternal/Dev/KB"
  create_sf_kb_sync_config     = true
  create_sf_account_secret     = true
  sf_account_creds_secret_name = var.kb_sf_account_creds_secret_name
  sf_domain                    = var.kb_sf_domain
  sf_kb_query                  = var.kb_sf_kb_query
  sf_s3_prefix                 = var.kb_sf_s3_prefix
  sf_data_source_name          = "salesforce-kb"

  # Lambda transformation configuration
  create_lambda_transformation     = true
  lambda_source_path               = "${path.root}/../../../support/src/okta/tdi/external/support/kb/lambda"
  lambda_function_name             = "bedrock-chunk-cleaner"
  intermediate_storage_bucket_name = module.s3_app_bucket.bucket_id
  intermediate_storage_prefix      = "bedrock-kb-intermediate/"
}

# =============================================================================
# KB INGESTION ORCHESTRATION STACK
# =============================================================================
# Orchestrates daily Bedrock Knowledge Base ingestion
# flip-flop strategy between current and backup KB instances.
# =============================================================================

module "kb_ingestion_orchestration" {
  source = "../../stacks/kb-ingestion-orchestration"

  project_name = var.project_name
  environment  = local.environment
  common_tags  = local.common_tags

  enabled            = var.kb_ingestion_enabled
  lambda_source_path = "${path.root}/../../../support/src/okta/tdi/external/support/kb_ingestion_orchestrator"
  lambda_timeout     = var.kb_ingestion_timeout
  lambda_memory_size = var.kb_ingestion_memory_size
  lambda_log_level   = var.kb_ingestion_log_level
  log_retention_days = var.kb_ingestion_log_retention_days

  parameter_store_path = "/CSExternal/Dev/KB"
  kb_current_id        = module.bedrock_knowledge_base.knowledge_base_id
  kb_backup_id         = module.bedrock_knowledge_base.cosine_knowledge_base_id

  enable_cloudwatch_alarms = var.kb_ingestion_enable_alarms
  sns_topic_arn            = var.kb_ingestion_sns_topic_arn
}

# =============================================================================
# API STACK (CloudFront + WAF → API Gateway REST API → VPC Link → internal NLB)
# Default behavior: React SPA from S3.
# Ordered behaviors (/api/*): proxied through REST API VPC Link to internal NLB.
#
# Two-phase deploy:
#   Phase 1: k8s NLB Service applied → NLB provisioned by AWS LBC.
#   Phase 2: api_nlb_name set in tfvars → NLB found → VPC Link + API GW created.
# =============================================================================

# =============================================================================
# BEDROCK GUARDRAILS STACK
# =============================================================================
# Creates a versioned Bedrock guardrail and publishes its ID + version to SSM
# so the backend reads them at startup instead of from hardcoded env vars.
# =============================================================================

module "bedrock_guardrails" {
  source = "../../stacks/bedrock-guardrails"

  project_name = var.project_name
  environment  = local.environment
  common_tags  = local.common_tags

  guardrail_name = var.guardrail_name

  ssm_prefix_backend = "/CSExternal/Dev/Backend"
}

# =============================================================================
# S3 APP BUCKET STACK
# =============================================================================
# Env level S3 bucket for storing runtime artifacts produced or consumed by the app.

module "s3_app_bucket" {
  source = "../../stacks/s3-app-bucket"

  project_name = var.project_name
  environment  = local.environment
  common_tags  = local.common_tags
}

# =============================================================================
# API STACK (CloudFront + WAF → API Gateway REST API → VPC Link → internal NLB)
# Default behavior: React SPA from S3.
# Ordered behaviors (/api/*): proxied through REST API VPC Link to internal NLB.
#
# Two-phase deploy:
#   Phase 1: k8s NLB Service applied → NLB provisioned by AWS LBC.
#   Phase 2: api_nlb_name set in tfvars → NLB found → VPC Link + API GW created.
# =============================================================================

module "api" {
  source = "../../stacks/api"

  project_name = var.project_name
  environment  = local.environment
  common_tags  = local.common_tags
  aws_region   = var.aws_region

  nlb_arn            = length(data.aws_lb.ai_agents_nlb) > 0 ? data.aws_lb.ai_agents_nlb[0].arn : ""
  nlb_dns_name       = length(data.aws_lb.ai_agents_nlb) > 0 ? data.aws_lb.ai_agents_nlb[0].dns_name : ""
  nlb_backend_domain = var.nlb_backend_domain
  api_path_patterns  = var.api_path_patterns

  acm_certificate_arn = var.api_acm_certificate_arn
  customer_domain     = var.api_customer_domain
  ssm_prefix_api      = "/CSExternal/Dev/Api"

  providers = {
    aws           = aws
    aws.us_east_1 = aws.us_east_1
  }
}

# =============================================================================
# IDGW STACK (Identity Gateway — internal-only service)
# =============================================================================
# IAM role, Secrets Manager entries, and SSM parameters for the idgw service.
# No external-facing resources (no CloudFront, API GW, WAF, or NLB).
# k8s ClusterIP Service reachable at:
#   http://ai-agents-idgw.ai-agents.svc.cluster.local:8003

module "idgw" {
  source = "../../stacks/idgw"

  project_name = var.project_name
  environment  = local.environment
  common_tags  = local.common_tags

  enabled         = var.idgw_enabled
  ssm_prefix_idgw = "/CSExternal/Dev/Idgw"

  # Non-sensitive config — override per-environment in terraform.tfvars
  ssm_auth_domain         = var.idgw_ssm_auth_domain
  ssm_client_id           = var.idgw_ssm_client_id
  ssm_auth_audience       = var.idgw_ssm_auth_audience
  ssm_auth_issuer         = var.idgw_ssm_auth_issuer
  ssm_auth_cookie_name    = var.idgw_ssm_auth_cookie_name
  ssm_session_cookie_name = var.idgw_ssm_session_cookie_name

  grant_app_config_secret_access = var.grant_app_config_secret_access
  app_config_secret_arn          = module.app_config_secrets.app_config_secret_arn
  app_config_kms_key_arn         = module.app_config_secrets.app_config_kms_key_arn
}

# =============================================================================
# CROSS-REPO POD IDENTITY CONTRACT
# =============================================================================
# Publishes the IAM role ARNs and Kubernetes service account bindings for all
# services in this repo to SSM. The platform (litellm-infra-external) reads
# this parameter and creates EKS Pod Identity associations without any
# app-specific knowledge hardcoded in platform code.
#
# Apply this state before applying litellm-infra-external.
# =============================================================================

locals {
  _pod_identity_map = {
    api = {
      namespace       = "ai-agents"
      service_account = "ai-agents-api-sa"
      role_arn        = module.api.pod_service_role_arn
    }
    api-db = {
      namespace       = "ai-agents"
      service_account = "ai-agents-sa"
      role_arn        = module.ai_agents_iam.api_role_arn
    }
    backend = {
      namespace       = "ai-agents"
      service_account = "ai-agents-backend-sa"
      role_arn        = module.ai_agents_iam.backend_role_arn
    }
    idgw = {
      namespace       = "ai-agents"
      service_account = "ai-agents-idgw-sa"
      role_arn        = module.idgw.idgw_pod_service_role_arn
    }
    mcp-server = {
      namespace       = "ai-agents"
      service_account = "ai-agents-mcp-server-sa"
      role_arn        = module.ai_agents_iam.mcp_role_arn
    }
  }
}

resource "aws_ssm_parameter" "pod_identity_contract" {
  # checkov:skip=CKV2_AWS_34: This parameter contains non-sensitive infrastructure metadata (namespace, service_account, role_arn). No KMS encryption needed.
  name = "/platform/ai-agents-external/${local.environment}/pod-identity-associations"
  type = "String"
  value = jsonencode({
    for k, v in local._pod_identity_map : k => v
    if v.role_arn != ""
  })
  tags = local.common_tags
}

