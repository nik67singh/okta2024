# Bedrock KB Lambda Transformation Module
# Uses terraform-aws-modules/lambda for native packaging

locals {
  function_name = "${var.project_name}-${var.environment}-${var.function_name}"
  account_id    = data.aws_caller_identity.current.account_id
  region        = data.aws_region.current.region

  # BTVULN-669/673 — see kb-ingestion-lambda module for full context.
  automation_role_boundary_arn = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:policy/litellm-external-automation-role-boundary"
}

# Lambda function with native Terraform packaging
module "lambda_function" {
  source  = "terraform-aws-modules/lambda/aws"
  version = "~> 8.0"

  count = var.create_lambda ? 1 : 0

  function_name = local.function_name
  description   = "POST_CHUNKING transformation for Bedrock Knowledge Base ingestion"
  handler       = var.lambda_handler
  runtime       = var.lambda_runtime

  # Source code path - module handles pip install + packaging
  source_path = var.lambda_source_path

  # Lambda configuration
  timeout     = var.lambda_timeout
  memory_size = var.lambda_memory_size

  # Environment variables
  environment_variables = {
    LOG_LEVEL   = var.log_level
    ENVIRONMENT = var.environment
  }

  # Use existing IAM role
  create_role = false
  lambda_role = aws_iam_role.lambda[0].arn

  # CloudWatch Logs
  cloudwatch_logs_retention_in_days = var.log_retention_days

  # Tags
  tags = merge(
    var.common_tags,
    {
      Name = local.function_name
    }
  )

  depends_on = [
    aws_iam_role_policy.lambda_execution
  ]
}

# IAM Role for Lambda
resource "aws_iam_role" "lambda" {
  count = var.create_lambda ? 1 : 0

  name                 = "${local.function_name}-role"
  permissions_boundary = local.automation_role_boundary_arn

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
      Action = "sts:AssumeRole"
    }]
  })

  tags = merge(
    var.common_tags,
    {
      Name = "${local.function_name}-role"
    }
  )
}

# IAM Policy for Lambda Execution
resource "aws_iam_role_policy" "lambda_execution" {
  count = var.create_lambda ? 1 : 0

  name = "${local.function_name}-execution-policy"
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
          "arn:aws:logs:${local.region}:${local.account_id}:log-group:/aws/lambda/${local.function_name}",
          "arn:aws:logs:${local.region}:${local.account_id}:log-group:/aws/lambda/${local.function_name}:*"
        ]
      },
      {
        Sid    = "S3TransformationBucket"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject"
        ]
        Resource = "${var.transformation_bucket_arn}/*"
      },
      {
        Sid    = "S3ListBucket"
        Effect = "Allow"
        Action = [
          "s3:ListBucket"
        ]
        Resource = var.transformation_bucket_arn
      }
    ]
  })
}

# Lambda Permission for Bedrock KB Invocation
resource "aws_lambda_permission" "bedrock_invoke" {
  count = var.create_lambda ? length(var.knowledge_base_ids) : 0

  statement_id  = "AllowBedrockKBInvoke-${count.index}"
  action        = "lambda:InvokeFunction"
  function_name = module.lambda_function[0].lambda_function_name
  principal     = "bedrock.amazonaws.com"

  source_account = local.account_id
  source_arn     = "arn:aws:bedrock:${local.region}:${local.account_id}:knowledge-base/${var.knowledge_base_ids[count.index]}"
}
