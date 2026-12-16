# =============================================================================
# BEDROCK KB SSM PARAMETER STORE — SUPPORT SCRIPTS CONFIGURATION
# =============================================================================
# Parameters are stored under the KB-specific prefix (e.g. /CSExternal/Dev/KB).
# Support scripts read them via SSM parameter lookup.
#
# Naming convention: lowercase-with-dashes service names under the prefix path.
# Example full path: /CSExternal/Dev/KB/salesforce-kb-retriever/config
#
# Values are supplied per-environment via terraform.tfvars. Defaults here
# are safe placeholders — override them for each environment.
# =============================================================================

data "aws_caller_identity" "ssm" {
  count = var.ssm_prefix_kb != "" ? 1 : 0
}

data "aws_region" "ssm" {
  count = var.ssm_prefix_kb != "" ? 1 : 0
}

locals {
  # Construct S3 bucket name following app bucket convention
  # Format: ai-agents-external-{environment}-{region}-{account_id}
  app_bucket_name = var.ssm_prefix_kb != "" ? lower("ai-agents-external-${var.environment}-${data.aws_region.ssm[0].region}-${data.aws_caller_identity.ssm[0].account_id}") : ""
}

resource "aws_ssm_parameter" "sf_kb_sync_config" {
  count = var.create_sf_kb_sync_config && var.ssm_prefix_kb != "" ? 1 : 0

  #checkov:skip=CKV2_AWS_34:Configuration data, not sensitive
  name        = "${var.ssm_prefix_kb}/salesforce-kb-retriever/config"
  description = "Configuration for Salesforce Knowledge Base sync script"
  type        = "String"

  value = jsonencode({
    service_name      = "salesforce-kb-retriever"
    sf_account_creds  = var.sf_account_creds_secret_name
    domain            = var.sf_domain
    sf_kb_query       = var.sf_kb_query
    s3_jsonl_key      = var.sf_s3_prefix
    S3_BUCKET_NAME    = local.app_bucket_name
    AWS_REGION        = data.aws_region.ssm[0].region
    knowledge_base_id = var.create_knowledge_base ? module.bedrock_knowledge_base.knowledge_base_id : var.sf_knowledge_base_id
    data_source_id    = var.create_knowledge_base && length(var.data_sources) > 0 && contains(keys(module.bedrock_knowledge_base.data_source_ids), var.sf_data_source_name) ? module.bedrock_knowledge_base.data_source_ids[var.sf_data_source_name] : var.sf_data_source_id
  })

  tags = merge(var.common_tags, {
    Name    = "salesforce-kb-sync-config"
    Purpose = "Configuration for Salesforce KB sync support script"
  })
}

# --- SSM parameter for cosine KB sync config --------------------------------

resource "aws_ssm_parameter" "sf_kb_sync_config_cosine" {
  count = var.create_sf_kb_sync_config && var.create_cosine_knowledge_base && var.ssm_prefix_kb != "" ? 1 : 0

  #checkov:skip=CKV2_AWS_34:Configuration data, not sensitive
  name        = "${var.ssm_prefix_kb}/salesforce-kb-retriever-cosine/config"
  description = "Configuration for Salesforce Knowledge Base sync script (cosine KB)"
  type        = "String"

  value = jsonencode({
    service_name      = "salesforce-kb-retriever-cosine"
    sf_account_creds  = var.sf_account_creds_secret_name
    domain            = var.sf_domain
    sf_kb_query       = var.sf_kb_query
    s3_jsonl_key      = var.sf_s3_prefix
    S3_BUCKET_NAME    = local.app_bucket_name
    AWS_REGION        = data.aws_region.ssm[0].region
    knowledge_base_id = var.create_knowledge_base && var.create_cosine_knowledge_base ? module.bedrock_knowledge_base.cosine_knowledge_base_id : ""
    data_source_id    = var.create_knowledge_base && var.create_cosine_knowledge_base && length(var.data_sources) > 0 && contains(keys(module.bedrock_knowledge_base.cosine_data_source_ids), var.sf_data_source_name) ? module.bedrock_knowledge_base.cosine_data_source_ids[var.sf_data_source_name] : ""
  })

  tags = merge(var.common_tags, {
    Name    = "salesforce-kb-sync-config-cosine"
    Purpose = "Configuration for Salesforce KB sync support script - cosine KB"
  })
}
