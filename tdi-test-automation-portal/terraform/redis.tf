# Prerequisite for desired_count > 1 or enable_autoscaling — see the guardrail
# comment on aws_ecs_service.portal in ecs.tf.
#
# Reflex defaults to state_manager_mode = DISK (reflex_base/config.py:249),
# keeping per-session state on the container's local disk. A second Fargate
# task cannot read the first task's state; ALB stickiness only hides this until
# a task is replaced, at which point that user's session is gone regardless.
# Setting REFLEX_REDIS_URL (see var.redis_url in ecs.tf) switches Reflex to
# StateManagerRedis, which is what makes horizontal scaling safe.
#
# Left commented out because it costs money continuously and nothing in
# Phase 1 needs more than one task yet. To provision: uncomment, apply, then
# set redis_url in your tfvars to this file's redis_url output.
#
# IMPORTANT — credential handling if you add an auth token. Use the
# `redis_url_secret_arn` variable to pass the ARN of a Secrets Manager secret
# containing the complete authenticated `rediss://...:6379` URL. ecs.tf injects
# it through the ECS `secrets` field: the task definition/state contain only the
# ARN, not the value. The execution role gets GetSecretValue on that ARN.
#
# Do not put the auth token in `redis_url`: that variable is intentionally for a
# no-auth internal endpoint and is passed as a plain task-definition environment
# variable. Terraform's `sensitive` flag redacts CLI output but does NOT remove
# values from Terraform state or the ECS task definition. If a customer-managed
# KMS key encrypts the secret, also grant kms:Decrypt to the execution role.
#
# resource "aws_elasticache_subnet_group" "portal" {
#   name       = "${local.name}-redis"
#   subnet_ids = var.ecs_subnet_ids
#   tags       = local.tags
# }
#
# resource "aws_security_group" "redis" {
#   name        = "${local.name}-redis"
#   description = "Redis for Reflex state — inbound from the ECS task only"
#   vpc_id      = var.vpc_id
#
#   ingress {
#     description     = "Reflex state manager"
#     from_port       = 6379
#     to_port         = 6379
#     protocol        = "tcp"
#     security_groups = [aws_security_group.task.id]
#   }
#
#   egress {
#     from_port   = 0
#     to_port     = 0
#     protocol    = "-1"
#     cidr_blocks = ["0.0.0.0/0"]
#   }
#
#   tags = local.tags
# }
#
# resource "aws_elasticache_replication_group" "portal" {
#   replication_group_id = local.name
#   description           = "Reflex session state for ${local.name}"
#
#   engine         = "valkey"
#   engine_version = "8.0"
#   node_type      = "cache.t4g.micro"
#
#   num_cache_clusters = 1
#
#   subnet_group_name = aws_elasticache_subnet_group.portal.name
#   security_group_ids = [aws_security_group.redis.id]
#
#   at_rest_encryption_enabled = true
#   transit_encryption_enabled = true
#
#   tags = local.tags
# }
#
# output "redis_url" {
#   description = "Set this as redis_url in tfvars once provisioned"
#   value       = "rediss://${aws_elasticache_replication_group.portal.primary_endpoint_address}:6379"
#   sensitive   = true
# }
