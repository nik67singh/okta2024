variable "project_name" {
  description = "Project prefix for naming/tagging"
  type        = string
}

variable "common_tags" {
  description = "Common tags applied to all resources"
  type        = map(string)
  default     = {}
}

variable "create_ecr_repositories" {
  description = "Whether to create ECR repositories. Set to false when repos are owned by another environment's state (e.g. dev/uat share an account)."
  type        = bool
  default     = true
}

variable "create_sandbox_ecr_repositories" {
  description = "Whether to create sandbox-specific ECR repositories (ai-agents/*-sandbox). Only needed in the dev account where sandbox preview environments run. Defaults to false so prod and UAT do not create them."
  type        = bool
  default     = false
}
