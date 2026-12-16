# =============================================================================
# ELASTICACHE STACK - VARIABLES
# =============================================================================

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

# Override when the VPC Name tag does not follow the default genai-external-<env> convention.
variable "vpc_name" {
  description = "VPC Name tag override. Defaults to genai-external-<environment>."
  type        = string
  default     = null
}

variable "engine" {
  description = "Cache engine (valkey or redis)"
  type        = string
  default     = "valkey"

  validation {
    condition     = contains(["redis", "valkey"], lower(var.engine))
    error_message = "Engine must be redis or valkey."
  }
}

variable "engine_version" {
  description = "Engine version (e.g. 8.2). Leave blank to use the engine default."
  type        = string
  default     = ""
}

variable "node_type" {
  description = "ElastiCache node type (e.g. cache.t4g.small, cache.r7g.large)"
  type        = string
  default     = "cache.t4g.small"
}

variable "num_cache_nodes" {
  description = "Number of nodes (1 primary + N-1 replicas). Use 1 for dev, >=2 for prod HA."
  type        = number
  default     = 1

  validation {
    condition     = var.num_cache_nodes >= 1 && var.num_cache_nodes <= 6
    error_message = "num_cache_nodes must be between 1 and 6."
  }
}

variable "maxmemory_policy" {
  description = "Valkey maxmemory eviction policy. allkeys-lru is safe for app-level caching."
  type        = string
  default     = "allkeys-lru"
}

variable "maintenance_window" {
  description = "Maintenance window (e.g. sun:03:00-sun:05:00)"
  type        = string
  default     = "sun:03:00-sun:05:00"
}

variable "snapshot_window" {
  description = "Daily snapshot window (e.g. 01:00-02:00)"
  type        = string
  default     = "01:00-02:00"
}

variable "snapshot_retention_limit" {
  description = "Snapshot retention days (0 = disabled)"
  type        = number
  default     = 1

  validation {
    condition     = var.snapshot_retention_limit >= 0 && var.snapshot_retention_limit <= 35
    error_message = "snapshot_retention_limit must be 0–35."
  }
}

variable "apply_immediately" {
  description = "Apply changes immediately instead of during maintenance window"
  type        = bool
  default     = false
}

# =============================================================================
# ACL / RBAC
# =============================================================================

variable "enable_acl" {
  description = <<-EOT
    Enable Valkey RBAC via ElastiCache User Groups.
    When true: each service in acl_service_names gets its own user with keyspace
    isolation (service "idgw" can only access "idgw:*" keys). The shared auth_token
    is removed and per-service URLs are written to Secrets Manager instead.
    WARNING: switching this after cluster creation requires cluster replacement.
    NOTE: ElastiCache User Groups are only supported on Valkey (not Redis). This
    variable must only be set to true when engine = "valkey".
  EOT
  type        = bool
  default     = false

  validation {
    condition     = !var.enable_acl || lower(var.engine) == "valkey"
    error_message = "enable_acl = true requires engine = \"valkey\". ElastiCache User Groups are not supported on Redis."
  }
}

variable "acl_service_names" {
  description = <<-EOT
    Service names to create ACL users for when enable_acl = true.
    Each service gets: user "<name>", keyspace "~<name>:*", all commands.
    Secrets Manager path: ai-agents-external-<env>/redis/<name>/url
  EOT
  type        = list(string)
  default     = ["backend", "idgw"]
}
