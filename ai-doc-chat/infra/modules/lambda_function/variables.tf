variable "aws_region" {
  default     = "us-west-2"
  description = "The region of AWS"
}

variable "vpc_config" {
  type = object({
    vpc_id  = string
    subnet_ids = list(string)
  })

  default = {
    vpc_id             = ""
    subnet_ids         = []
  }
}

variable "tags" {
  type    = map
  default = {}
}

variable "function_name" {
  type = string
}

variable "feedback_function_name" {
  type = string
}

variable "prompt_function_name" {
  type = string
}

variable "auth_function_name" {
  type = string
}

variable "description" {
  type = string
}

variable "environment" {
  type = string
  default = ""
}

variable "publish" {
  default = false
}

variable "filename" {
  type    = string
  default = ""
}

variable "environment_variables" {
  type = map
}

variable "source_mappings" {
  type    = list
  default = []
}

variable "trigger_config" {
  type = object({
    enabled  = bool
    triggers = list(object({
      schedule_expression = string
      payload             = string
      enabled             = bool
    }))
  })

  default = {
    enabled  = false
    triggers = [
      {
        schedule_expression = ""
        payload             = ""
        enabled             = false
      }
    ]
  }
}

variable "sns_topic_subscription" {
  type = map

  default = {
    enabled = false
  }
}

variable "policies" {
  type    = list
  default = []
}

variable "permissions" {
  type = map

  default = {
    enabled = false
  }
}

variable "bucket_trigger" {
  type = map

  default = {
    enabled = false
  }
}

variable "memory_size" {
  type = string
}

variable "timeout" {
  type = string
}

variable "create_empty_function" {
  default = false
}

variable "reserved_concurrent_executions" {
  default = "-1"
}

variable "github_iam_user_name" {
  default = "github-actions-user"
  description = "Github actions IAM user that updates the function code."
}

variable "subnet_ids" {
  description = "List of subnet IDs for the Lambda function"
  type        = list(string)
}

variable "security_group_ids" {
  description = "List of security group IDs for the Lambda function"
  type        = list(string)
}
