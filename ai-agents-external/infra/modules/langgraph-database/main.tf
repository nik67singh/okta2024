# =============================================================================
# LANGRAPH DATABASE - Aurora PostgreSQL
# =============================================================================
# Config/runtime database for LangGraph deployments.
# Aurora PostgreSQL cluster with optional IAM auth, RDS Proxy, and reader instance.
# Aurora storage is automatically encrypted, replicated across 3 AZs, and scales
# automatically — no allocated_storage or multi_az flags needed.
# =============================================================================

data "aws_caller_identity" "db" {}
data "aws_region" "db" {}

locals {
  identifier = "${var.project_name}-langgraph-config-${var.environment}"
  # Use explicit variable if provided; otherwise derive from naming convention.
  _eks_cluster_name = var.eks_cluster_name != "" ? var.eks_cluster_name : "${var.project_name}-eks-cluster-${var.environment}"
  db_name           = "langgraph_config"
  master_username   = "postgres"
  app_username      = "langgraph_config"

  # BTVULN-669/673 — see kb-ingestion-lambda module for full context.
  automation_role_boundary_arn = "arn:aws:iam::${data.aws_caller_identity.db.account_id}:policy/litellm-external-automation-role-boundary"
}

resource "aws_security_group" "db" {
  name        = "${local.identifier}-sg"
  description = "Aurora security group for LangGraph config DB"
  vpc_id      = var.vpc_id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = merge(var.common_tags, {
    Name = "${local.identifier}-sg"
  })
}

resource "aws_security_group_rule" "eks_ingress" {
  description              = "EKS pods to LangGraph Aurora DB"
  type                     = "ingress"
  from_port                = 5432
  to_port                  = 5432
  protocol                 = "tcp"
  security_group_id        = aws_security_group.db.id
  source_security_group_id = var.eks_node_security_group_id
}

resource "aws_security_group_rule" "tooling_ci_ingress" {
  count = length(var.tooling_node_subnet_cidrs) > 0 ? 1 : 0

  description       = "Allow Argo Workflows CI pods in tooling EKS node subnets to run migrations via TGW"
  type              = "ingress"
  from_port         = 5432
  to_port           = 5432
  protocol          = "tcp"
  security_group_id = aws_security_group.db.id
  cidr_blocks       = var.tooling_node_subnet_cidrs
}

resource "aws_security_group_rule" "proxy_self_ingress" {
  description              = "RDS Proxy to Aurora (proxy shares DB SG; self-referencing rule allows proxy ENI to reach cluster)"
  type                     = "ingress"
  from_port                = 5432
  to_port                  = 5432
  protocol                 = "tcp"
  security_group_id        = aws_security_group.db.id
  source_security_group_id = aws_security_group.db.id
}

resource "aws_security_group_rule" "developer_vpn_ingress" {
  count = length(var.developer_vpn_cidrs) > 0 ? 1 : 0

  description       = "Developer VPN - read-only IDE access to Aurora over corporate VPN"
  type              = "ingress"
  from_port         = 5432
  to_port           = 5432
  protocol          = "tcp"
  security_group_id = aws_security_group.db.id
  cidr_blocks       = var.developer_vpn_cidrs
}

resource "aws_iam_role" "rds_enhanced_monitoring" {
  count = var.monitoring_interval > 0 ? 1 : 0

  name                 = "${local.identifier}-enhanced-monitoring"
  permissions_boundary = local.automation_role_boundary_arn

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "monitoring.rds.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  tags = merge(var.common_tags, {
    Name = "${local.identifier}-enhanced-monitoring"
  })
}

resource "aws_iam_role_policy_attachment" "rds_enhanced_monitoring" {
  count      = var.monitoring_interval > 0 ? 1 : 0
  role       = aws_iam_role.rds_enhanced_monitoring[0].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonRDSEnhancedMonitoringRole"
}

resource "aws_db_subnet_group" "db" {
  name       = "${local.identifier}-subnet-group"
  subnet_ids = var.subnet_ids

  tags = merge(var.common_tags, {
    Name = "${local.identifier}-subnet-group"
  })
}

resource "random_password" "master" {
  length           = 32
  special          = true
  override_special = "!#$%&*()-_=+[]{}<>:?" # Excludes /, @, ", space — invalid for RDS MasterUserPassword
}

resource "aws_secretsmanager_secret" "credentials" {
  name        = "${var.project_name}/langgraph-config/credentials-${var.environment}"
  description = "Credentials for Aurora cluster ${local.identifier}"
  kms_key_id  = var.kms_key_id

  tags = merge(var.common_tags, {
    Name = "${local.identifier}-credentials"
  })

  lifecycle {
    ignore_changes = [tags, tags_all]
  }
}

# Master password secret — always stored so it can be retrieved without digging into Terraform state.
# Required for DB maintenance tasks (e.g. CREATE USER, GRANT) that need the postgres superuser.
resource "aws_secretsmanager_secret" "master_password" {
  name        = "${var.project_name}/langgraph-config/master-password-${var.environment}"
  description = "Master password for Aurora cluster ${local.identifier} (postgres superuser)"
  kms_key_id  = var.kms_key_id

  tags = merge(var.common_tags, {
    Name = "${local.identifier}-master-password"
  })

  lifecycle {
    ignore_changes = [tags, tags_all]
  }
}

resource "aws_secretsmanager_secret_version" "master_password" {
  secret_id = aws_secretsmanager_secret.master_password.id
  secret_string = jsonencode({
    username = local.master_username
    password = random_password.master.result
    host     = aws_rds_cluster.db.endpoint
    port     = aws_rds_cluster.db.port
    dbname   = "postgres"
  })
}

resource "aws_secretsmanager_secret_version" "credentials" {
  secret_id = aws_secretsmanager_secret.credentials.id
  secret_string = var.iam_database_authentication_enabled ? jsonencode({
    username    = local.app_username
    host        = aws_rds_cluster.db.endpoint
    reader_host = aws_rds_cluster.db.reader_endpoint
    port        = aws_rds_cluster.db.port
    dbname      = aws_rds_cluster.db.database_name
    iam_auth    = true
    url         = null # App builds URL at runtime using generate-db-auth-token
    }) : jsonencode({
    username    = local.master_username
    password    = random_password.master.result
    host        = aws_rds_cluster.db.endpoint
    reader_host = aws_rds_cluster.db.reader_endpoint
    port        = aws_rds_cluster.db.port
    dbname      = aws_rds_cluster.db.database_name
    url         = "postgresql://${local.master_username}:${urlencode(random_password.master.result)}@${aws_rds_cluster.db.endpoint}:${aws_rds_cluster.db.port}/${aws_rds_cluster.db.database_name}?sslmode=require"
  })
}

# =============================================================================
# AURORA CLUSTER
# =============================================================================

resource "aws_rds_cluster" "db" {
  cluster_identifier = local.identifier
  engine             = "aurora-postgresql"
  engine_version     = var.engine_version

  database_name   = local.db_name
  master_username = local.master_username
  master_password = random_password.master.result
  port            = 5432

  db_subnet_group_name   = aws_db_subnet_group.db.name
  vpc_security_group_ids = [aws_security_group.db.id]

  storage_encrypted = true
  kms_key_id        = var.kms_key_id
  storage_type      = "aurora"

  dynamic "serverlessv2_scaling_configuration" {
    for_each = var.instance_class == "db.serverless" ? [1] : []
    content {
      min_capacity = var.serverless_min_capacity
      max_capacity = var.serverless_max_capacity
    }
  }

  iam_database_authentication_enabled = var.iam_database_authentication_enabled

  backup_retention_period      = var.backup_retention_days
  preferred_backup_window      = "03:00-04:00"
  preferred_maintenance_window = "mon:04:00-mon:05:00"

  allow_major_version_upgrade = var.allow_major_version_upgrade

  deletion_protection   = var.deletion_protection
  skip_final_snapshot   = var.skip_final_snapshot
  copy_tags_to_snapshot = true

  enabled_cloudwatch_logs_exports = var.enabled_cloudwatch_logs_exports

  apply_immediately = var.apply_immediately

  tags = merge(var.common_tags, {
    Name = local.identifier
  })

  lifecycle {
    precondition {
      condition     = var.instance_class != "db.serverless" || var.serverless_min_capacity <= var.serverless_max_capacity
      error_message = "serverless_min_capacity (${var.serverless_min_capacity}) must be <= serverless_max_capacity (${var.serverless_max_capacity})."
    }
  }
}

# Writer instance
resource "aws_rds_cluster_instance" "writer" {
  identifier         = "${local.identifier}-writer-1"
  cluster_identifier = aws_rds_cluster.db.id
  engine             = "aurora-postgresql"
  engine_version     = var.engine_version
  instance_class     = var.instance_class

  publicly_accessible = false
  apply_immediately   = var.apply_immediately

  monitoring_interval = var.monitoring_interval
  monitoring_role_arn = var.monitoring_interval > 0 ? aws_iam_role.rds_enhanced_monitoring[0].arn : null

  performance_insights_enabled          = var.performance_insights_enabled
  performance_insights_retention_period = var.performance_insights_enabled ? var.performance_insights_retention_period : null
  performance_insights_kms_key_id       = var.performance_insights_enabled ? var.kms_key_id : null

  ca_cert_identifier = "rds-ca-rsa2048-g1"

  tags = merge(var.common_tags, {
    Name = "${local.identifier}-writer"
  })
}

# =============================================================================
# AURORA READER INSTANCE (optional replication / HA)
# =============================================================================

resource "aws_rds_cluster_instance" "reader" {
  count = var.reader_instance_count

  identifier         = "${local.identifier}-reader-${count.index + 1}"
  cluster_identifier = aws_rds_cluster.db.id
  engine             = "aurora-postgresql"
  engine_version     = var.engine_version
  instance_class     = coalesce(var.replica_instance_class, var.instance_class)

  publicly_accessible = false
  apply_immediately   = var.apply_immediately

  monitoring_interval = var.monitoring_interval
  monitoring_role_arn = var.monitoring_interval > 0 ? aws_iam_role.rds_enhanced_monitoring[0].arn : null

  performance_insights_enabled          = var.performance_insights_enabled
  performance_insights_retention_period = var.performance_insights_enabled ? var.performance_insights_retention_period : null
  performance_insights_kms_key_id       = var.performance_insights_enabled ? var.kms_key_id : null

  ca_cert_identifier = "rds-ca-rsa2048-g1"

  tags = merge(var.common_tags, {
    Name = "${local.identifier}-reader-${count.index + 1}"
  })
}

# =============================================================================
# RDS PROXY
# =============================================================================

resource "aws_iam_role" "rds_proxy" {
  count = var.create_db_proxy ? 1 : 0

  name                 = "${var.project_name}-langgraph-config-proxy-role-${var.environment}"
  description          = "IAM role for RDS Proxy to access Secrets Manager"
  permissions_boundary = local.automation_role_boundary_arn

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "rds.amazonaws.com"
      }
      Action = ["sts:AssumeRole"]
    }]
  })

  tags = merge(var.common_tags, {
    Name = "${var.project_name}-langgraph-config-proxy-role-${var.environment}"
  })
}

resource "aws_iam_role_policy" "rds_proxy" {
  count = var.create_db_proxy ? 1 : 0

  name = "secrets-manager-access"
  role = aws_iam_role.rds_proxy[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "GetSecretValue"
        Effect = "Allow"
        Action = ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]
        # Splat: developer_readonly_credentials[*].arn is [] when developer_vpn_cidrs is not set.
        Resource = concat([aws_secretsmanager_secret.credentials.arn], aws_secretsmanager_secret.developer_readonly_credentials[*].arn)
      },
      {
        Sid      = "DecryptSecret"
        Effect   = "Allow"
        Action   = ["kms:Decrypt"]
        Resource = [var.kms_key_id]
        Condition = {
          StringEquals = {
            "kms:ViaService" = "secretsmanager.${data.aws_region.db.region}.amazonaws.com"
          }
        }
      }
    ]
  })
}

resource "aws_db_proxy" "db" {
  count = var.create_db_proxy ? 1 : 0

  name                   = "${var.project_name}-langgraph-config-proxy-${var.environment}"
  debug_logging          = false
  engine_family          = "POSTGRESQL"
  idle_client_timeout    = 1800
  require_tls            = true
  role_arn               = aws_iam_role.rds_proxy[0].arn
  vpc_subnet_ids         = var.subnet_ids
  vpc_security_group_ids = [aws_security_group.db.id]

  auth {
    auth_scheme = "SECRETS"
    iam_auth    = var.iam_database_authentication_enabled ? "REQUIRED" : "DISABLED"
    secret_arn  = aws_secretsmanager_secret.credentials.arn
  }

  # When developer VPN access is enabled, add a second auth entry for developer_readonly.
  # iam_auth = REQUIRED forces developers to use aws rds generate-db-auth-token — they
  # never see the underlying DB password. The app auth block above is unaffected.
  dynamic "auth" {
    for_each = length(var.developer_vpn_cidrs) > 0 ? [1] : []
    content {
      auth_scheme = "SECRETS"
      iam_auth    = "REQUIRED"
      secret_arn  = aws_secretsmanager_secret.developer_readonly_credentials[0].arn
    }
  }

  tags = merge(var.common_tags, {
    Name = "${var.project_name}-langgraph-config-proxy-${var.environment}"
  })

  depends_on = [aws_rds_cluster_instance.writer, aws_secretsmanager_secret_version.credentials]
}

resource "aws_db_proxy_default_target_group" "db" {
  count = var.create_db_proxy ? 1 : 0

  db_proxy_name = aws_db_proxy.db[0].name

  connection_pool_config {
    max_connections_percent      = 90
    max_idle_connections_percent = 50
    connection_borrow_timeout    = 120
  }
}

# Configures kubectl context before any local-exec provisioner runs kubectl.
# Required when running tofu apply via the automated pipeline (Argo Workflows)
# where the argo-ci container starts with an empty kubeconfig.
#
# The `always_run` trigger forces re-execution on every apply so that CI runs,
# which start with an empty kubeconfig, never skip this step.
resource "null_resource" "eks_kubeconfig" {
  triggers = {
    cluster_name = local._eks_cluster_name
    region       = data.aws_region.db.region
    always_run   = timestamp()
  }

  provisioner "local-exec" {
    interpreter = ["/bin/sh", "-c"]
    command     = "aws eks update-kubeconfig --name ${local._eks_cluster_name} --region ${data.aws_region.db.region}"
  }
}

# Create the app user and grant IAM auth + superuser privileges.
# Connects as the master user (postgres) via a temporary EKS pod since the
# local-exec runner has no direct VPC access to the private Aurora endpoint.
# AWS prohibits rds_iam for the master user, so we create a dedicated app user.
resource "null_resource" "grant_rds_iam" {
  count = var.iam_database_authentication_enabled ? 1 : 0

  triggers = {
    cluster_endpoint = aws_rds_cluster.db.endpoint
    app_username     = local.app_username
    # Bump to re-run on existing clusters: switched from ownership transfer to
    # explicit grants so postgres retains DB ownership (least privilege).
    command_version = "3"
  }

  provisioner "local-exec" {
    # PGPASSWORD passed via environment so it is redacted from Terraform logs.
    environment = {
      PGPASSWORD = random_password.master.result
    }
    command     = <<-EOT
      kubectl run langgraph-config-grant-rds-iam-${var.environment} --rm -i --restart=Never \
        --image=public.ecr.aws/docker/library/postgres:17 \
        --env="PGPASSWORD=$PGPASSWORD" \
        --env="PGSSLMODE=require" \
        -- psql \
          -h ${aws_rds_cluster.db.endpoint} \
          -U ${local.master_username} \
          -d ${local.db_name} \
          -v ON_ERROR_STOP=1 \
          -c "DO 'BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = ''${local.app_username}'') THEN CREATE ROLE ${local.app_username} WITH LOGIN; END IF; END';" \
          -c "GRANT rds_iam TO ${local.app_username};" \
          -c "ALTER DATABASE ${local.db_name} OWNER TO ${local.master_username};" \
          -c "REVOKE CONNECT ON DATABASE ${local.db_name} FROM PUBLIC;" \
          -c "REVOKE CONNECT ON DATABASE postgres FROM PUBLIC;" \
          -c "CREATE EXTENSION IF NOT EXISTS vector;" \
          -c "GRANT CONNECT ON DATABASE ${local.db_name} TO ${local.app_username};" \
          -c "GRANT CREATE ON DATABASE ${local.db_name} TO ${local.app_username};" \
          -c "GRANT CREATE ON SCHEMA public TO ${local.app_username};"
    EOT
    interpreter = ["/bin/sh", "-c"]
  }

  depends_on = [aws_rds_cluster_instance.writer, aws_secretsmanager_secret_version.credentials, null_resource.eks_kubeconfig]
}

resource "aws_db_proxy_target" "db" {
  count = var.create_db_proxy ? 1 : 0

  db_cluster_identifier = aws_rds_cluster.db.id
  db_proxy_name         = aws_db_proxy.db[0].name
  target_group_name     = "default"

  depends_on = [aws_db_proxy_default_target_group.db]
}

# =============================================================================
# DEVELOPER READ-ONLY ACCESS
# =============================================================================
# When developer_vpn_cidrs is set:
#   - SG rule above opens port 5432 to VPN clients
#   - A `developer_readonly` PostgreSQL role is created with SELECT-only access
#     on the langgraph_config database (and future tables via DEFAULT PRIVILEGES)
#   - Credentials are stored in a dedicated Secrets Manager secret
#   - An IAM managed policy is created; attach it to the developer IAM group/role
#     so that team members can retrieve the password via `aws secretsmanager get-secret-value`
#
# Sandbox databases (sandbox_pr_N) are separate databases in the same cluster.
# The sandbox pipeline's db-create step grants developer_readonly CONNECT + SELECT
# on each sandbox database when it is created.
# =============================================================================

resource "random_password" "developer_readonly" {
  count = length(var.developer_vpn_cidrs) > 0 ? 1 : 0

  length           = 32
  special          = true
  override_special = "!#$%&*()-_=+[]{}<>:?" # Excludes /, @, ", space — invalid for PostgreSQL password prompts
}

resource "aws_secretsmanager_secret" "developer_readonly_credentials" {
  count = length(var.developer_vpn_cidrs) > 0 ? 1 : 0

  name        = "${var.project_name}/langgraph-config/developer-readonly-credentials-${var.environment}"
  description = "Proxy-internal credentials for developer_readonly Aurora user. Used by RDS Proxy (auth_scheme=SECRETS) only — not for direct developer retrieval. Developers connect via IAM token (scripts/db-token.sh)."
  kms_key_id  = var.kms_key_id

  tags = merge(var.common_tags, {
    Name = "${local.identifier}-developer-readonly-credentials"
  })

  lifecycle {
    ignore_changes = [tags, tags_all]
  }
}

resource "aws_secretsmanager_secret_version" "developer_readonly_credentials" {
  count = length(var.developer_vpn_cidrs) > 0 ? 1 : 0

  secret_id = aws_secretsmanager_secret.developer_readonly_credentials[0].id
  # RDS Proxy reads only `username` and `password` from this secret.
  # host/port/dbname are intentionally omitted — the proxy connects to Aurora
  # using the cluster endpoint configured on the proxy resource, not from here.
  # Developers never retrieve this secret; they use IAM auth tokens via scripts/db-token.sh.
  secret_string = jsonencode({
    username = "developer_readonly"
    password = random_password.developer_readonly[0].result
  })
}

# Create the developer_readonly role and grant minimum privileges.
# Uses the same kubectl-run-psql pattern as grant_rds_iam above.
# Two psql calls: first in `postgres` (cluster-level CREATE ROLE + GRANT CONNECT),
# then in `langgraph_config` (schema-level USAGE + SELECT + DEFAULT PRIVILEGES).
resource "null_resource" "create_developer_readonly_role" {
  count = length(var.developer_vpn_cidrs) > 0 ? 1 : 0

  triggers = {
    cluster_endpoint = aws_rds_cluster.db.endpoint
    # Re-run if the password is rotated so the role password stays in sync with the secret.
    password_hash = sha256(random_password.developer_readonly[0].result)
  }

  provisioner "local-exec" {
    # Sensitive values are passed via environment block — Terraform redacts them from all log output.
    # The command string contains only variable references ($RO_PW, $PGPASSWORD), never literal values.
    # override_special excludes ' so RO_PW can never break the single-quote SQL string boundary.
    # SQL piped to psql via -f /dev/stdin avoids any shell string-splitting of the password value.
    # Schemas confirmed: public (LangGraph runtime + alembic), cs_external (skill/tool catalog).
    environment = {
      RO_PW      = random_password.developer_readonly[0].result
      PGPASSWORD = random_password.master.result
    }
    command     = <<-EOT
      printf '%s\n' \
        "DO 'BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = ''developer_readonly'') THEN CREATE ROLE developer_readonly WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT CONNECTION LIMIT 10; END IF; END';" \
        "ALTER ROLE developer_readonly WITH PASSWORD '$RO_PW';" \
        "REVOKE ALL ON DATABASE ${local.db_name} FROM developer_readonly;" \
        "GRANT CONNECT ON DATABASE ${local.db_name} TO developer_readonly;" | \
      kubectl run langgraph-config-readonly-${var.environment}-1 --rm -i --restart=Never \
        --image=public.ecr.aws/docker/library/postgres:17 \
        --env="PGPASSWORD=$PGPASSWORD" \
        --env="PGSSLMODE=require" \
        --timeout=120s \
        -- psql \
          -h ${aws_rds_cluster.db.endpoint} \
          -U ${local.master_username} \
          -d postgres \
          -v ON_ERROR_STOP=1 \
          -f /dev/stdin \
      && \
      kubectl run langgraph-config-readonly-${var.environment}-2 --rm -i --restart=Never \
        --image=public.ecr.aws/docker/library/postgres:17 \
        --env="PGPASSWORD=$PGPASSWORD" \
        --env="PGSSLMODE=require" \
        --timeout=120s \
        -- psql \
          -h ${aws_rds_cluster.db.endpoint} \
          -U ${local.master_username} \
          -d ${local.db_name} \
          -v ON_ERROR_STOP=1 \
          -c "GRANT USAGE ON SCHEMA public TO developer_readonly;" \
          -c "GRANT SELECT ON ALL TABLES IN SCHEMA public TO developer_readonly;" \
          -c "GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO developer_readonly;" \
          -c "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO developer_readonly;" \
          -c "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON SEQUENCES TO developer_readonly;" \
          -c "GRANT USAGE ON SCHEMA cs_external TO developer_readonly;" \
          -c "GRANT SELECT ON ALL TABLES IN SCHEMA cs_external TO developer_readonly;" \
          -c "GRANT SELECT ON ALL SEQUENCES IN SCHEMA cs_external TO developer_readonly;" \
          -c "ALTER DEFAULT PRIVILEGES IN SCHEMA cs_external GRANT SELECT ON TABLES TO developer_readonly;" \
          -c "ALTER DEFAULT PRIVILEGES IN SCHEMA cs_external GRANT SELECT ON SEQUENCES TO developer_readonly;"
    EOT
    interpreter = ["/bin/sh", "-c"]
  }

  depends_on = [aws_rds_cluster_instance.writer, aws_secretsmanager_secret_version.developer_readonly_credentials, null_resource.eks_kubeconfig]
}

# Assumable IAM role — the workaround for SSO reserved roles being immutable via IAM API.
# Only PowerUser SSO sessions can assume this role (trust policy scoped to AWSReservedSSO_PowerUser_*).
# The hex-suffix wildcard survives permission set recreation without requiring a Terraform change.
# Onboarding/offboarding is managed entirely in IAM Identity Center — add/remove PowerUser assignment.
resource "aws_iam_role" "developer_db_access" {
  count = length(var.developer_vpn_cidrs) > 0 ? 1 : 0

  name                 = "${local.identifier}-developer-db-access"
  description          = "Assume from an SSO session to generate IAM auth tokens for the developer_readonly RDS Proxy. Requires corporate VPN to reach the proxy endpoint."
  permissions_boundary = local.automation_role_boundary_arn

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = "arn:aws:iam::${data.aws_caller_identity.db.account_id}:root" }
      Action    = "sts:AssumeRole"
      Condition = {
        StringLike = {
          # Scoped to PowerUser permission set only. Leading wildcard handles the optional
          # region path segment present in some accounts (e.g. .../us-west-2/AWSReservedSSO_PowerUser_*).
          # Trailing wildcard on hex suffix survives permission set recreation.
          "aws:PrincipalArn" = "arn:aws:iam::${data.aws_caller_identity.db.account_id}:role/aws-reserved/sso.amazonaws.com/*AWSReservedSSO_PowerUser_*"
        }
      }
    }]
  })

  tags = merge(var.common_tags, {
    Name = "${local.identifier}-developer-db-access"
  })
}

resource "aws_iam_role_policy_attachment" "developer_db_access" {
  count      = length(var.developer_vpn_cidrs) > 0 ? 1 : 0
  role       = aws_iam_role.developer_db_access[0].name
  policy_arn = aws_iam_policy.developer_db_readonly[0].arn
}

# IAM managed policy for developers — grants rds-db:connect scoped to the existing proxy.
# Attached to developer_db_access role above. Can also be attached to other roles/groups
# if the access pattern changes in future. Do NOT attach to application roles.
# Requires create_db_proxy = true (proxy is the IAM auth gateway).
resource "aws_iam_policy" "developer_db_readonly" {
  count = length(var.developer_vpn_cidrs) > 0 ? 1 : 0

  name        = "${local.identifier}-developer-db-readonly"
  description = "Allows developers to connect to Aurora via the RDS Proxy using IAM-generated auth tokens. Attach to developer IAM group/role. Requires corporate VPN."

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid    = "ConnectViaProxy"
      Effect = "Allow"
      Action = ["rds-db:connect"]
      Resource = [
        "arn:aws:rds-db:${data.aws_region.db.region}:${data.aws_caller_identity.db.account_id}:dbuser:${element(split(":", aws_db_proxy.db[0].arn), 6)}/developer_readonly"
      ]
    }]
  })

  tags = merge(var.common_tags, {
    Name = "${local.identifier}-developer-db-readonly"
  })
}

