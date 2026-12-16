# =============================================================================
# AI AGENTS IAM STACK
# =============================================================================
# Two purpose-built roles, one per service account:
#
#   ai-agents-api-iam-<env>      (ai-agents-sa)         rds-db:connect
#   ai-agents-backend-iam-<env>  (ai-agents-backend-sa) rds-db:connect + bedrock
#
# =============================================================================

locals {
  api_role_name     = "${var.project_name}-ai-agents-api-iam-${var.environment}"
  backend_role_name = "${var.project_name}-ai-agents-backend-iam-${var.environment}"
  app_bucket_name   = lower("${var.project_name}-${var.environment}-${data.aws_region.current.region}-${data.aws_caller_identity.current.account_id}")

  # BTVULN-669/673 — see kb-ingestion-lambda module for full context.
  automation_role_boundary_arn = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:policy/litellm-external-automation-role-boundary"
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# ---------------------------------------------------------------------------
# API role — DB access only
# ---------------------------------------------------------------------------

resource "aws_iam_role" "ai_agents_api" {
  count = var.enabled ? 1 : 0

  name                 = local.api_role_name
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
    Name        = local.api_role_name
    Application = "ai-agents"
  })
}

resource "aws_iam_role_policy" "ai_agents_api_db_connect" {
  count = var.enabled ? 1 : 0

  name = "rds-db-connect"
  role = aws_iam_role.ai_agents_api[0].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "rds-db:connect"
      Resource = var.iam_resource_arn
    }]
  })
}

# ---------------------------------------------------------------------------
# Backend role — DB access + Bedrock
# ---------------------------------------------------------------------------

resource "aws_iam_role" "ai_agents_backend" {
  count = var.enabled ? 1 : 0

  name                 = local.backend_role_name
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
    Name        = local.backend_role_name
    Application = "ai-agents-backend"
  })
}

resource "aws_iam_role_policy" "ai_agents_backend_db_connect" {
  count = var.enabled ? 1 : 0

  name = "rds-db-connect"
  role = aws_iam_role.ai_agents_backend[0].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "rds-db:connect"
      Resource = var.iam_resource_arn
    }]
  })
}

resource "aws_iam_role_policy" "ai_agents_backend_bedrock" {
  count = var.enabled ? 1 : 0

  name = "bedrock-invoke"
  role = aws_iam_role.ai_agents_backend[0].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
        Resource = "arn:aws:bedrock:*::foundation-model/*"
      },
      {
        Effect   = "Allow"
        Action   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
        Resource = "arn:aws:bedrock:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:inference-profile/*"
      },
      {
        Effect   = "Allow"
        Action   = "bedrock:ApplyGuardrail"
        Resource = "arn:aws:bedrock:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:guardrail/*"
      }
    ]
  })
}

resource "aws_iam_role_policy" "ai_agents_backend_s3_app_bucket" {
  count = var.enabled ? 1 : 0

  name = "s3-app-bucket-access"
  role = aws_iam_role.ai_agents_backend[0].name

  # in general read is granted, if write is needed, specify additional s3 prefixes with write permissions below
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:ListBucket",
        ]
        Resource = [
          "arn:aws:s3:::${local.app_bucket_name}",
          "arn:aws:s3:::${local.app_bucket_name}/*"
        ]
      },
    ]
  })
}

resource "aws_iam_role_policy" "ai_agents_backend_app_config" {
  count = var.enabled && var.grant_app_config_secret_access ? 1 : 0

  name = "app-config-secret-read"
  role = aws_iam_role.ai_agents_backend[0].name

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

resource "aws_iam_role_policy" "ai_agents_backend_ssm" {
  count = var.enabled ? 1 : 0

  name = "ssm-parameter-read"
  role = aws_iam_role.ai_agents_backend[0].name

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
        "arn:aws:ssm:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:parameter${var.ssm_prefix_backend}",
        "arn:aws:ssm:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:parameter${var.ssm_prefix_backend}/*"
      ]
    }]
  })
}

# ---------------------------------------------------------------------------
# MCP Server role — Bedrock KB + Secrets Manager + KMS + SSM
# ---------------------------------------------------------------------------
# Pod identity association lives in litellm-infra-external (pod-identity-associations.tf)
# alongside all other service associations. Only IAM role + policies are here.

locals {
  mcp_role_name              = "${var.project_name}-ai-agents-mcp-iam-${var.environment}"
  mcp_secrets_manager_prefix = "${var.project_name}-${var.environment}"
}

resource "aws_iam_role" "ai_agents_mcp" {
  count = var.enabled ? 1 : 0

  name                 = local.mcp_role_name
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
    Name        = local.mcp_role_name
    Application = "ai-agents-mcp-server"
  })
}

resource "aws_iam_role_policy" "ai_agents_mcp_bedrock" {
  count = var.enabled ? 1 : 0

  name = "bedrock-kb"
  role = aws_iam_role.ai_agents_mcp[0].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "BedrockKBRetrieve"
        Effect = "Allow"
        Action = [
          "bedrock-agent-runtime:Retrieve",
          "bedrock:Retrieve"
        ]
        Resource = "arn:aws:bedrock:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:knowledge-base/*"
      },
      {
        Sid    = "BedrockKBHealthCheck"
        Effect = "Allow"
        Action = [
          "bedrock-agent:GetKnowledgeBase",
          "bedrock-agent:ListDataSources",
          "bedrock-agent:ListIngestionJobs"
        ]
        Resource = "arn:aws:bedrock:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:knowledge-base/*"
      },
      {
        Sid      = "STSCallerIdentity"
        Effect   = "Allow"
        Action   = "sts:GetCallerIdentity"
        Resource = "*"
      }
    ]
  })
}

resource "aws_iam_role_policy" "ai_agents_mcp_secrets" {
  count = var.enabled ? 1 : 0

  name = "secrets-manager-read"
  role = aws_iam_role.ai_agents_mcp[0].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "secretsmanager:GetSecretValue",
        "secretsmanager:DescribeSecret"
      ]
      Resource = "arn:aws:secretsmanager:${data.aws_region.current.region}:*:secret:${local.mcp_secrets_manager_prefix}/*"
    }]
  })
}

resource "aws_iam_role_policy" "ai_agents_mcp_app_config_kms" {
  count = var.enabled && var.grant_app_config_secret_access ? 1 : 0

  name = "app-config-kms-decrypt"
  role = aws_iam_role.ai_agents_mcp[0].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["kms:Decrypt", "kms:DescribeKey"]
      Resource = var.app_config_kms_key_arn
      Condition = {
        StringEquals = {
          "kms:ViaService" = "secretsmanager.${data.aws_region.current.region}.amazonaws.com"
        }
      }
    }]
  })
}


resource "aws_iam_role_policy" "ai_agents_mcp_ssm" {
  count = var.enabled ? 1 : 0

  name = "ssm-parameter-read"
  role = aws_iam_role.ai_agents_mcp[0].name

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
        "arn:aws:ssm:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:parameter${var.ssm_prefix_mcp}",
        "arn:aws:ssm:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:parameter${var.ssm_prefix_mcp}/*"
      ]
    }]
  })
}
