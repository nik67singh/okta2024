locals {
  name_prefix = "${var.project_name}-${var.environment}"
  common_tags = merge(var.common_tags, {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "OpenTofu"
    Repository  = "ai-agents-external"
  })

  replication_group_id = "${local.name_prefix}-redis"

  engine_defaults = {
    redis  = "8.0"
    valkey = "8.2"
  }
  resolved_engine      = lower(var.engine)
  engine_version       = trimspace(var.engine_version) != "" ? var.engine_version : lookup(local.engine_defaults, local.resolved_engine, local.engine_defaults.valkey)
  engine_major_version = split(".", local.engine_version)[0]
  parameter_family     = "${local.resolved_engine}${local.engine_major_version}"
}
