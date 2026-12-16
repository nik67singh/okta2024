variable "lambda_arn" {
  description = "lambda arn"
  type        = string
}

variable "lambda_iam_role" {
  description = "lambda iam role"
  type = string
}

variable "chat_function_invoke_arn" {
  description = "lambda name"
  type        = string
}

variable "feedback_lambda_arn" {
  description = "lambda arn"
  type        = string
}

variable "feedback_function_invoke_arn" {
  description = "feedback function invoke arn"
  type        = string
}

variable "prompt_lambda_arn" {
  description = "lambda arn"
  type        = string
}

variable "prompt_function_invoke_arn" {
  description = "prompt function invoke arn"
  type        = string
}

variable "auth_function_invoke_arn" {
  description = "auth function invoke arn"
  type        = string
}

variable "api_gateway_name" {
  description = "api gateway"
  type        = string
}
variable "tags" {}