# Bedrock KB Lambda Transformation Module - Variables

variable "project_name" {
  description = "Project prefix for naming/tagging"
  type        = string
}

variable "environment" {
  description = "Environment name (dev, uat, prod)"
  type        = string
}

variable "common_tags" {
  description = "Common tags applied to all resources"
  type        = map(string)
  default     = {}
}

# Lambda Configuration
variable "create_lambda" {
  description = "Whether to create the Lambda function"
  type        = bool
  default     = true
}

variable "function_name" {
  description = "Lambda function name"
  type        = string
  default     = "bedrock-chunk-cleaner"
}

variable "lambda_handler" {
  description = "Lambda handler entrypoint"
  type        = string
  default     = "handler.lambda_handler"
}

variable "lambda_runtime" {
  description = "Lambda Python runtime version"
  type        = string
  default     = "python3.13"
}

variable "lambda_timeout" {
  description = "Lambda timeout in seconds"
  type        = number
  default     = 300
}

variable "lambda_memory_size" {
  description = "Lambda memory size in MB"
  type        = number
  default     = 512
}

variable "log_level" {
  description = "Lambda log level (DEBUG, INFO, WARNING, ERROR)"
  type        = string
  default     = "INFO"
}

# Lambda Source Code
variable "lambda_source_path" {
  description = "Path to Lambda source code directory (must contain handler.py and requirements.txt)"
  type        = string
}

# IAM Permissions
variable "transformation_bucket_arn" {
  description = "ARN of S3 bucket used for intermediate storage during transformation"
  type        = string
}

variable "knowledge_base_ids" {
  description = "List of Knowledge Base IDs that will invoke this Lambda"
  type        = list(string)
  default     = []
}

# CloudWatch Logs
variable "log_retention_days" {
  description = "CloudWatch log retention period in days"
  type        = number
  default     = 30
}
