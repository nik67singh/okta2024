# =============================================================================
# ELASTICACHE STACK — Dedicated Valkey cluster for ai-agents-external
# =============================================================================
# Self-contained ElastiCache Valkey replication group owned by the app team.
# Separate from the shared litellm-infra-external platform cluster so the
# app team can control node type, eviction policy, and lifecycle independently.
#
# This stack provisions the cluster and outputs connection URLs as sensitive
# Terraform values. The environment main.tf merges them into the app-config
# JSON secret (app-config-secrets stack) so the app reads one consolidated
# secret from Secrets Manager at runtime.
#
# Auth modes (mutually exclusive — switching after creation requires replacement):
#
#   enable_acl = false (default)
#     Single shared AUTH token. All services share the same credentials.
#     Output: redis_url (sensitive string)
#
#   enable_acl = true
#     Valkey RBAC via ElastiCache User Groups. Each service in acl_service_names
#     gets its own user with keyspace isolation (e.g. idgw can only access idgw:*).
#     The default user is disabled to block unauthenticated access.
#     Output: acl_service_urls (map of service → URL, all sensitive)
# =============================================================================

# ----------------------------------------------------------------------------
# Security Group
# ----------------------------------------------------------------------------

resource "aws_security_group" "redis" {
  name        = "${local.name_prefix}-elasticache-sg"
  description = "ElastiCache Valkey cluster for ${var.project_name} ${var.environment}"
  vpc_id      = data.aws_vpc.platform.id

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-elasticache-sg"
  })
}

resource "aws_vpc_security_group_ingress_rule" "from_eks_nodes" {
  security_group_id            = aws_security_group.redis.id
  referenced_security_group_id = data.aws_security_group.eks_nodes.id
  from_port                    = 6379
  to_port                      = 6379
  ip_protocol                  = "tcp"
  description                  = "Redis from EKS node SG"
}

# ----------------------------------------------------------------------------
# Parameter Group
# ----------------------------------------------------------------------------

resource "aws_elasticache_parameter_group" "redis" {
  name   = "${local.name_prefix}-${local.parameter_family}-params"
  family = local.parameter_family

  # allkeys-lru: app-owned cache — safe to evict LRU keys under memory pressure.
  # Unlike the platform cluster (noeviction for LangGraph/Celery state), this
  # cluster is used for response/object caching where eviction is acceptable.
  parameter {
    name  = "maxmemory-policy"
    value = var.maxmemory_policy
  }

  parameter {
    name  = "timeout"
    value = "0"
  }

  parameter {
    name  = "tcp-keepalive"
    value = "300"
  }

  parameter {
    name  = "notify-keyspace-events"
    value = ""
  }

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-redis-params"
  })
}

# ----------------------------------------------------------------------------
# Subnet Group
# ----------------------------------------------------------------------------

resource "aws_elasticache_subnet_group" "redis" {
  name       = "${local.name_prefix}-redis-subnet-group"
  subnet_ids = data.aws_subnets.internal.ids

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-redis-subnet-group"
  })
}

# ============================================================================
# AUTH MODE A: Single shared token (enable_acl = false)
# ============================================================================

resource "random_password" "redis_auth_token" {
  count = var.enable_acl ? 0 : 1

  length  = 32
  special = true
  # ElastiCache AUTH token: printable ASCII, no '/', '"', or '@'
  override_special = "-_=+"
  min_upper        = 1
  min_lower        = 1
  min_numeric      = 1
  min_special      = 1
}

# ============================================================================
# AUTH MODE B: Valkey RBAC / ACL user groups (enable_acl = true)
# ============================================================================

# The default user is always required in a user group.
# Disabled here (off ~* -@all) so unauthenticated connections are rejected.
resource "aws_elasticache_user" "default_disabled" {
  count = var.enable_acl ? 1 : 0

  user_id       = "${local.name_prefix}-default"
  user_name     = "default"
  access_string = "off ~* -@all"
  engine        = local.resolved_engine

  authentication_mode {
    type = "no-password-required"
  }

  tags = local.common_tags
}

# One random password per ACL service user
resource "random_password" "acl_user" {
  for_each = var.enable_acl ? toset(var.acl_service_names) : []

  length           = 32
  special          = true
  override_special = "-_=+"
  min_upper        = 1
  min_lower        = 1
  min_numeric      = 1
  min_special      = 1
}

# One ElastiCache user per service. Keyspace is restricted to "<service>:*" so
# idgw cannot read backend keys and vice versa.
resource "aws_elasticache_user" "service" {
  for_each = var.enable_acl ? toset(var.acl_service_names) : []

  user_id       = "${local.name_prefix}-${each.key}"
  user_name     = each.key
  access_string = "on ~${each.key}:* +@all"
  engine        = local.resolved_engine

  authentication_mode {
    type      = "password"
    passwords = [random_password.acl_user[each.key].result]
  }

  tags = merge(local.common_tags, {
    Service = each.key
  })
}

resource "aws_elasticache_user_group" "redis" {
  count = var.enable_acl ? 1 : 0

  engine        = local.resolved_engine
  user_group_id = "${local.name_prefix}-user-group"

  user_ids = concat(
    [aws_elasticache_user.default_disabled[0].user_id],
    [for u in aws_elasticache_user.service : u.user_id]
  )

  tags = local.common_tags
}

# ----------------------------------------------------------------------------
# Replication Group
# ----------------------------------------------------------------------------

resource "aws_elasticache_replication_group" "redis" {
  replication_group_id = local.replication_group_id
  description          = "Valkey cache for ${var.project_name} ${var.environment}"

  engine               = local.resolved_engine
  engine_version       = local.engine_version
  node_type            = var.node_type
  port                 = 6379
  parameter_group_name = aws_elasticache_parameter_group.redis.name

  num_cache_clusters         = var.num_cache_nodes
  automatic_failover_enabled = var.num_cache_nodes > 1
  multi_az_enabled           = var.num_cache_nodes > 1

  subnet_group_name  = aws_elasticache_subnet_group.redis.name
  security_group_ids = [aws_security_group.redis.id]

  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
  transit_encryption_mode    = "required"
  kms_key_id                 = data.aws_kms_alias.platform.target_key_arn

  # auth_token and user_group_ids are mutually exclusive in the ElastiCache API.
  # Switching between them after cluster creation requires cluster replacement.
  auth_token     = var.enable_acl ? null : random_password.redis_auth_token[0].result
  user_group_ids = var.enable_acl ? [aws_elasticache_user_group.redis[0].id] : null

  maintenance_window       = var.maintenance_window
  snapshot_window          = var.snapshot_window
  snapshot_retention_limit = var.snapshot_retention_limit
  apply_immediately        = var.apply_immediately

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-redis"
  })
}
