# Postgres for the portal's users and access grants (tdi_portal/db.py).
#
# Not SQLite: a Fargate task's disk is per-task and lost on every deploy, so
# grants would vanish or diverge between tasks. Postgres is also what makes
# desired_count > 1 safe for this data.
#
# The master password is generated and stored by RDS in Secrets Manager
# (manage_master_user_password), so it never enters Terraform state or the task
# definition. ecs.tf hands the app the host/name/user as plain environment
# variables and the password as an ECS secret; db.py assembles the URL.

resource "aws_db_subnet_group" "portal" {
  name       = "${local.name}-db"
  subnet_ids = var.ecs_subnet_ids
  tags       = local.tags
}

resource "aws_security_group" "db" {
  name        = "${local.name}-db"
  description = "Portal Postgres - inbound from the ECS task only"
  vpc_id      = var.vpc_id

  ingress {
    description     = "Postgres from the portal task"
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.task.id]
  }

  # The axe runners claim scans from the queue and save the reports here
  # (tdi_portal/axe_store.py). Same database, same managed master secret.
  ingress {
    description     = "Postgres from the axe runner tasks"
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.axe_runner.id]
  }

  tags = local.tags
}

resource "aws_db_instance" "portal" {
  #checkov:skip=CKV_AWS_118:Enhanced monitoring is not needed for a small internal access table
  #checkov:skip=CKV_AWS_129:Postgres log export adds cost; the table holds only emails and grants
  #checkov:skip=CKV_AWS_161:IAM database auth not used - the app connects with the managed master secret
  #checkov:skip=CKV_AWS_157:Multi-AZ is variable-driven (var.db_multi_az); single-AZ for the spike
  #checkov:skip=CKV2_AWS_30:Query logging is not needed for a small internal access table
  identifier     = local.name
  engine         = "postgres"
  engine_version = var.db_engine_version
  instance_class = var.db_instance_class

  allocated_storage     = var.db_allocated_storage
  max_allocated_storage = var.db_max_allocated_storage
  storage_type          = "gp3"
  storage_encrypted     = true

  db_name  = "tdi_portal"
  username = "tdi_portal"

  manage_master_user_password = true

  db_subnet_group_name   = aws_db_subnet_group.portal.name
  vpc_security_group_ids = [aws_security_group.db.id]
  publicly_accessible    = false
  multi_az               = var.db_multi_az

  backup_retention_period    = var.db_backup_retention_days
  auto_minor_version_upgrade = true
  copy_tags_to_snapshot      = true

  deletion_protection = var.enable_deletion_protection

  # Always take a final snapshot on destroy, independent of deletion protection:
  # tying them together meant the apply that turns protection off (a prerequisite
  # to destroying) also turned the snapshot off, losing the users and grants.
  # The identifier must be unique per destroy; if "${local.name}-${var.db_final_snapshot_suffix}"
  # already exists from an earlier teardown, change the suffix (or delete that
  # snapshot) before destroying again.
  skip_final_snapshot       = false
  final_snapshot_identifier = "${local.name}-${var.db_final_snapshot_suffix}"

  tags = local.tags
}
