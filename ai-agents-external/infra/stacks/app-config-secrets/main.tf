# =============================================================================
# APP CONFIG SECRETS STACK
# =============================================================================
# Single Secrets Manager secret per environment that consolidates all runtime
# app config — API keys, OAuth creds, Redis connection URLs, and any other
# secrets that would otherwise live in separate SM entries.
#
# Secret path: ai-agents-external-<env>/app-config (default; override via app_config_secret_name)
# Accessed at runtime by application pods directly via the AWS SDK
# (e.g. boto3 secretsmanager.get_secret_value). No ExternalSecrets Operator needed.
#
# Redis URLs are injected by the environment main.tf (from elasticache stack
# outputs) and merged with the operator-supplied app_config_json before being
# written here, so the app only needs to read one secret.
#
# Usage: populate app_config_json via terraform.tfvars (sensitive) or a
# secrets management pipeline. The secret is created empty by default so
# tofu apply succeeds before secrets are populated.
# =============================================================================

locals {
  # Merge operator-supplied JSON with infrastructure-derived values.
  # Infrastructure values (Redis URLs) take precedence so the app always gets
  # the correct endpoint regardless of what is in app_config_json.
  infra_config = merge(
    var.redis_url != null ? { CACHE_URI = var.redis_url } : {},
    { for svc, url in var.acl_redis_urls : "CACHE_URI_${upper(replace(svc, "-", "_"))}" => url },
    var.openai_api_key != "" ? { OPENAI_API_KEY = var.openai_api_key } : {}
  )

  merged_config = merge(
    var.app_config_json != "" && var.app_config_json != "{}" ? jsondecode(var.app_config_json) : {},
    local.infra_config
  )

  final_secret_string = jsonencode(local.merged_config)
}

resource "aws_secretsmanager_secret" "app_config" {
  count = var.create_app_config_secret ? 1 : 0

  name        = local.secret_name
  description = "Runtime app config for ${var.project_name} ${var.environment}"
  kms_key_id  = data.aws_kms_alias.platform.target_key_arn

  tags = merge(local.common_tags, {
    Name = var.app_config_secret_name
  })

  lifecycle {
    ignore_changes = [tags, tags_all]
  }
}

resource "aws_secretsmanager_secret_version" "app_config" {
  count = var.create_app_config_secret ? 1 : 0

  secret_id     = aws_secretsmanager_secret.app_config[0].id
  secret_string = local.final_secret_string
}
