# =============================================================================
# KB INGESTION ORCHESTRATOR LAMBDA MODULE
# =============================================================================

locals {
  account_id = data.aws_caller_identity.current.account_id
  region     = data.aws_region.current.region

  # BTVULN-669/673 — the litellm-external automation role's `iam:CreateRole`
  # is gated on `iam:PermissionsBoundary` matching this policy ARN. Every
  # `aws_iam_role` in this module sets `permissions_boundary = local.automation_role_boundary_arn`.
  # The policy is owned by litellm-infra-external (its core stack publishes
  # the ARN as `automation_role_boundary_arn` output); we construct the ARN
  # by name + account-id rather than via `data "aws_iam_policy"` because the
  # automation role lacks `iam:ListPolicies`.
  automation_role_boundary_arn = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:policy/litellm-external-automation-role-boundary"
}

# =============================================================================
# LAMBDA FUNCTION (terraform-aws-modules/lambda)
# =============================================================================

module "lambda_function" {
  source  = "terraform-aws-modules/lambda/aws"
  version = "~> 8.0"

  count = var.enabled ? 1 : 0

  function_name = var.lambda_function_name
  description   = "Orchestrates Bedrock KB ingestion with flip-flop strategy"
  handler       = "handler.lambda_handler"
  runtime       = "python3.13"
  timeout       = var.lambda_timeout
  memory_size   = var.lambda_memory_size

  source_path = var.lambda_source_path

  create_role = false
  lambda_role = aws_iam_role.lambda[0].arn

  environment_variables = {
    LOG_LEVEL            = var.lambda_log_level
    PARAMETER_STORE_PATH = var.parameter_store_path
    SQS_QUEUE_URL        = var.sqs_queue_url
  }

  cloudwatch_logs_retention_in_days = var.log_retention_days

  tags = var.common_tags
}

# =============================================================================
# IAM ROLE
# =============================================================================

resource "aws_iam_role" "lambda" {
  count = var.enabled ? 1 : 0

  name                 = "${var.project_name}-${var.environment}-kb-ingestion-orchestrator"
  assume_role_policy   = data.aws_iam_policy_document.lambda_assume_role[0].json
  permissions_boundary = local.automation_role_boundary_arn

  tags = var.common_tags
}

data "aws_iam_policy_document" "lambda_assume_role" {
  count = var.enabled ? 1 : 0

  statement {
    effect = "Allow"
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
    actions = ["sts:AssumeRole"]
  }
}

# =============================================================================
# IAM POLICY
# =============================================================================

resource "aws_iam_role_policy" "lambda" {
  count = var.enabled ? 1 : 0

  name = "kb-ingestion-orchestrator-policy"
  role = aws_iam_role.lambda[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "CloudWatchLogs"
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = [
          "arn:aws:logs:${local.region}:${local.account_id}:log-group:/aws/lambda/${var.lambda_function_name}",
          "arn:aws:logs:${local.region}:${local.account_id}:log-group:/aws/lambda/${var.lambda_function_name}:*"
        ]
      },
      {
        Sid    = "BedrockKnowledgeBase"
        Effect = "Allow"
        Action = [
          "bedrock-agent:GetKnowledgeBase",
          "bedrock-agent:ListDataSources",
          "bedrock-agent:StartIngestionJob",
          "bedrock-agent:GetIngestionJob",
          "bedrock-agent:ListIngestionJobs"
        ]
        Resource = "arn:aws:bedrock:${local.region}:${local.account_id}:knowledge-base/*"
      },
      {
        Sid    = "SQSQueue"
        Effect = "Allow"
        Action = [
          "sqs:ReceiveMessage",
          "sqs:DeleteMessage",
          "sqs:SendMessage",
          "sqs:GetQueueAttributes"
        ]
        Resource = var.sqs_queue_arn
      },
      {
        Sid    = "ParameterStore"
        Effect = "Allow"
        Action = [
          "ssm:GetParameter",
          "ssm:PutParameter"
        ]
        Resource = [
          "arn:aws:ssm:${local.region}:${local.account_id}:parameter${var.parameter_store_path}/active_kb",
          "arn:aws:ssm:${local.region}:${local.account_id}:parameter${var.parameter_store_path}/kb_current_id",
          "arn:aws:ssm:${local.region}:${local.account_id}:parameter${var.parameter_store_path}/kb_backup_id"
        ]
      }
    ]
  })
}
