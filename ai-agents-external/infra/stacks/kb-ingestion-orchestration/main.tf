# =============================================================================
# KB INGESTION ORCHESTRATION STACK
# =============================================================================
# Orchestrates daily Bedrock Knowledge Base ingestion
# flip-flop strategy between current and backup KB instances.
# =============================================================================

locals {
  name_prefix = "${var.project_name}-${var.environment}"
  region      = data.aws_region.current.region
  account_id  = data.aws_caller_identity.current.account_id
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# =============================================================================
# SQS QUEUE
# =============================================================================

resource "aws_sqs_queue" "kb_ingestion" {
  # checkov:skip=CKV_AWS_27: Queue contains temporary job metadata (datasource IDs) that expires within 7 days. No KMS encryption needed.
  count = var.enabled ? 1 : 0

  name = "${local.name_prefix}-kb-ingestion-jobs"

  visibility_timeout_seconds = 600    # 10 minutes
  message_retention_seconds  = 604800 # 7 days
  receive_wait_time_seconds  = 0      # Short polling

  tags = var.common_tags
}

# =============================================================================
# LAMBDA FUNCTION
# =============================================================================

module "kb_ingestion_lambda" {
  source = "../../modules/kb-ingestion-lambda"

  enabled = var.enabled

  project_name = var.project_name
  environment  = var.environment
  common_tags  = var.common_tags

  lambda_function_name = "${local.name_prefix}-kb-ingestion-orchestrator"
  lambda_source_path   = var.lambda_source_path
  lambda_timeout       = var.lambda_timeout
  lambda_memory_size   = var.lambda_memory_size
  lambda_log_level     = var.lambda_log_level
  log_retention_days   = var.log_retention_days

  parameter_store_path = var.parameter_store_path
  sqs_queue_url        = var.enabled ? aws_sqs_queue.kb_ingestion[0].url : ""
  sqs_queue_arn        = var.enabled ? aws_sqs_queue.kb_ingestion[0].arn : ""
}

# =============================================================================
# SSM PARAMETERS - KB IDS
# =============================================================================
# Store KB IDs in Parameter Store to break circular dependency
# Lambda reads these at runtime instead of via environment variables

resource "aws_ssm_parameter" "kb_current_id" {
  # checkov:skip=CKV2_AWS_34: This parameter contains non-sensitive infrastructure metadata (Knowledge Base ID). No KMS encryption needed.
  count = var.enabled ? 1 : 0

  name  = "${var.parameter_store_path}/kb_current_id"
  type  = "String"
  value = var.kb_current_id

  tags = var.common_tags
}

resource "aws_ssm_parameter" "kb_backup_id" {
  # checkov:skip=CKV2_AWS_34: This parameter contains non-sensitive infrastructure metadata (Knowledge Base ID). No KMS encryption needed.
  count = var.enabled && var.kb_backup_id != null ? 1 : 0

  name  = "${var.parameter_store_path}/kb_backup_id"
  type  = "String"
  value = var.kb_backup_id

  tags = var.common_tags
}

# =============================================================================
# EVENTBRIDGE RULES
# =============================================================================

# Rule 1: Daily global ingestion (10 AM IST = 4:30 AM UTC)
resource "aws_cloudwatch_event_rule" "global_ingestion" {
  count = var.enabled ? 1 : 0

  name                = "${local.name_prefix}-kb-global-ingestion"
  description         = "Daily KB ingestion - populate SQS queue"
  schedule_expression = "cron(30 4 * * ? *)"

  tags = var.common_tags
}

resource "aws_cloudwatch_event_target" "global_ingestion" {
  count = var.enabled ? 1 : 0

  rule      = aws_cloudwatch_event_rule.global_ingestion[0].name
  target_id = "KBGlobalIngestion"
  arn       = module.kb_ingestion_lambda.lambda_function_arn

  input = jsonencode({
    event_type = "GLOBAL_INGESTION"
  })
}

resource "aws_lambda_permission" "allow_eventbridge_global" {
  count = var.enabled ? 1 : 0

  statement_id  = "AllowEventBridgeGlobalIngestion"
  action        = "lambda:InvokeFunction"
  function_name = module.kb_ingestion_lambda.lambda_function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.global_ingestion[0].arn
}

# Rule 2: Every 2 hours single datasource ingestion (12 PM - 10 PM IST = 6:30 AM - 4:30 PM UTC)
resource "aws_cloudwatch_event_rule" "single_datasource" {
  count = var.enabled ? 1 : 0

  name                = "${local.name_prefix}-kb-single-datasource"
  description         = "Process next datasource from SQS queue"
  schedule_expression = "cron(30 6-16/2 * * ? *)"

  tags = var.common_tags
}

resource "aws_cloudwatch_event_target" "single_datasource" {
  count = var.enabled ? 1 : 0

  rule      = aws_cloudwatch_event_rule.single_datasource[0].name
  target_id = "KBSingleDatasource"
  arn       = module.kb_ingestion_lambda.lambda_function_arn

  input = jsonencode({
    event_type = "SINGLE_DATASOURCE_INGESTION"
  })
}

resource "aws_lambda_permission" "allow_eventbridge_single" {
  count = var.enabled ? 1 : 0

  statement_id  = "AllowEventBridgeSingleDatasource"
  action        = "lambda:InvokeFunction"
  function_name = module.kb_ingestion_lambda.lambda_function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.single_datasource[0].arn
}

# =============================================================================
# CLOUDWATCH ALARMS
# =============================================================================

# Alarm 1: SQS oldest message age > 24 hours
resource "aws_cloudwatch_metric_alarm" "sqs_oldest_message" {
  count = var.enabled && var.enable_cloudwatch_alarms ? 1 : 0

  alarm_name          = "${local.name_prefix}-kb-sqs-oldest-message"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "ApproximateAgeOfOldestMessage"
  namespace           = "AWS/SQS"
  period              = 3600 # 1 hour
  statistic           = "Maximum"
  threshold           = 86400 # 24 hours in seconds
  alarm_description   = "SQS message stuck for more than 24 hours"
  treat_missing_data  = "notBreaching"

  dimensions = {
    QueueName = aws_sqs_queue.kb_ingestion[0].name
  }

  alarm_actions = var.sns_topic_arn != "" ? [var.sns_topic_arn] : []

  tags = var.common_tags
}

# Alarm 2: SQS messages visible > 5 for > 12 hours
resource "aws_cloudwatch_metric_alarm" "sqs_messages_visible" {
  count = var.enabled && var.enable_cloudwatch_alarms ? 1 : 0

  alarm_name          = "${local.name_prefix}-kb-sqs-messages-visible"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 12 # 12 hours (1 hour periods)
  metric_name         = "ApproximateNumberOfMessagesVisible"
  namespace           = "AWS/SQS"
  period              = 3600 # 1 hour
  statistic           = "Average"
  threshold           = 5
  alarm_description   = "SQS queue not draining - messages visible > 5 for 12+ hours"
  treat_missing_data  = "notBreaching"

  dimensions = {
    QueueName = aws_sqs_queue.kb_ingestion[0].name
  }

  alarm_actions = var.sns_topic_arn != "" ? [var.sns_topic_arn] : []

  tags = var.common_tags
}

# Alarm 3: Lambda errors > 5 in 10 minutes
resource "aws_cloudwatch_metric_alarm" "lambda_errors" {
  count = var.enabled && var.enable_cloudwatch_alarms ? 1 : 0

  alarm_name          = "${local.name_prefix}-kb-lambda-errors"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "Errors"
  namespace           = "AWS/Lambda"
  period              = 600 # 10 minutes
  statistic           = "Sum"
  threshold           = 5
  alarm_description   = "KB ingestion Lambda experiencing high error rate"
  treat_missing_data  = "notBreaching"

  dimensions = {
    FunctionName = module.kb_ingestion_lambda.lambda_function_name
  }

  alarm_actions = var.sns_topic_arn != "" ? [var.sns_topic_arn] : []

  tags = var.common_tags
}
