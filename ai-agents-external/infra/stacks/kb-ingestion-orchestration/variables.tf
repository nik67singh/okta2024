variable "enabled" {
  description = "Enable KB ingestion orchestration infrastructure"
  type        = bool
  default     = true
}

variable "project_name" {
  description = "Project name"
  type        = string
}

variable "environment" {
  description = "Environment (dev/uat/prod)"
  type        = string
}

variable "common_tags" {
  description = "Common tags"
  type        = map(string)
  default     = {}
}

variable "lambda_source_path" {
  description = "Path to Lambda source code"
  type        = string
}

variable "lambda_timeout" {
  description = "Lambda timeout in seconds"
  type        = number
  default     = 900
}

variable "lambda_memory_size" {
  description = "Lambda memory size in MB"
  type        = number
  default     = 512
}

variable "lambda_log_level" {
  description = "Lambda log level"
  type        = string
  default     = "INFO"
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention in days"
  type        = number
  default     = 90
}

variable "parameter_store_path" {
  description = "SSM Parameter Store base path"
  type        = string
}

variable "kb_current_id" {
  description = "Current KB ID"
  type        = string
}

variable "kb_backup_id" {
  description = "Backup KB ID"
  type        = string
}

variable "enable_cloudwatch_alarms" {
  description = "Enable CloudWatch alarms"
  type        = bool
  default     = true
}

variable "sns_topic_arn" {
  description = "SNS topic ARN for alarm notifications (optional)"
  type        = string
  default     = ""
}
