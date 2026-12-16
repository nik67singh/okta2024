output "primary_endpoint_address" {
  description = "Primary Valkey endpoint address"
  value       = aws_elasticache_replication_group.redis.primary_endpoint_address
}

output "replication_group_id" {
  description = "ElastiCache replication group ID"
  value       = aws_elasticache_replication_group.redis.id
}

output "security_group_id" {
  description = "Security group ID of the ElastiCache cluster"
  value       = aws_security_group.redis.id
}

output "acl_enabled" {
  description = "Whether ACL/RBAC user groups are in use"
  value       = var.enable_acl
}

# Single-token mode (enable_acl = false).
# "default" username required by GLIDE (empty username fails its validation).
output "redis_url" {
  description = "Full Redis URL for single-token mode: rediss://default:token@host:6379. Null when enable_acl = true."
  value       = var.enable_acl ? null : "rediss://default:${random_password.redis_auth_token[0].result}@${aws_elasticache_replication_group.redis.primary_endpoint_address}:6379"
  sensitive   = true
}

# ACL mode (enable_acl = true).
# Map of service name → rediss://<service>:password@host:6379
output "acl_service_urls" {
  description = "Per-service Redis URLs for ACL mode: map of service → rediss://service:pwd@host:6379. Empty when enable_acl = false."
  value = var.enable_acl ? {
    for svc in var.acl_service_names :
    svc => "rediss://${svc}:${random_password.acl_user[svc].result}@${aws_elasticache_replication_group.redis.primary_endpoint_address}:6379"
  } : {}
  sensitive = true
}
