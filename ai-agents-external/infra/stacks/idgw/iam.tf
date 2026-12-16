# =============================================================================
# IDGW IAM ROLE + EKS POD IDENTITY
# =============================================================================
# Purpose-built role for idgw pods.  Grants least-privilege access to:
#   - Secrets Manager: read cookie-secret and auth-credentials entries
#   - SSM Parameter Store: read non-sensitive config under the idgw prefix
#
# The role is bound to the ai-agents-idgw-sa service account via EKS Pod
# Identity (not legacy IRSA).  This gives pods short-lived credentials
# automatically — no static keys, no webhook token exchange.
# =============================================================================

locals {
  idgw_role_name = "${var.project_name}-idgw-pod-service-role-${var.environment}"

  # BTVULN-669/673 — see infra/modules/kb-ingestion-lambda for full context.
  automation_role_boundary_arn = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:policy/litellm-external-automation-role-boundary"
}

resource "aws_iam_role" "idgw_pod_service_role" {
  count = var.enabled ? 1 : 0

  name                 = local.idgw_role_name
  permissions_boundary = local.automation_role_boundary_arn

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = ["sts:AssumeRole", "sts:TagSession"]
      Principal = { Service = "pods.eks.amazonaws.com" }
    }]
  })

  tags = merge(var.common_tags, {
    Name        = local.idgw_role_name
    Application = "ai-agents-idgw"
  })
}

resource "aws_iam_role_policy" "idgw_secrets_manager" {
  count = var.enabled ? 1 : 0

  name = "secrets-manager-read"
  role = aws_iam_role.idgw_pod_service_role[0].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "secretsmanager:GetSecretValue",
        "secretsmanager:DescribeSecret"
      ]
      Resource = [
        aws_secretsmanager_secret.idgw_cookie_secret[0].arn,
        aws_secretsmanager_secret.idgw_auth_credentials[0].arn,
      ]
    }]
  })
}

resource "aws_iam_role_policy" "idgw_app_config" {
  count = var.enabled && var.grant_app_config_secret_access ? 1 : 0

  name = "app-config-secret-read"
  role = aws_iam_role.idgw_pod_service_role[0].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]
        Resource = var.app_config_secret_arn
      },
      {
        Effect   = "Allow"
        Action   = ["kms:Decrypt", "kms:DescribeKey"]
        Resource = var.app_config_kms_key_arn
        Condition = {
          StringEquals = {
            "kms:ViaService" = "secretsmanager.${data.aws_region.current.region}.amazonaws.com"
          }
        }
      }
    ]
  })
}

resource "aws_iam_role_policy" "idgw_ssm" {
  count = var.enabled ? 1 : 0

  name = "ssm-parameter-read"
  role = aws_iam_role.idgw_pod_service_role[0].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "ssm:GetParameter",
        "ssm:GetParameters",
        "ssm:GetParametersByPath"
      ]
      Resource = [
        "arn:aws:ssm:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:parameter${var.ssm_prefix_idgw}",
        "arn:aws:ssm:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:parameter${var.ssm_prefix_idgw}/*"
      ]
    }]
  })
}

