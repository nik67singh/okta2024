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

variable "create_ecr_repositories" {
  description = "Whether to create ECR repositories"
  type        = bool
  default     = true
}

variable "create_sandbox_ecr_repositories" {
  description = "Whether to create sandbox ECR repositories. Only needed in dev."
  type        = bool
  default     = false
}

variable "ecr_scan_on_push" {
  description = "Enable ECR image scanning on push"
  type        = bool
  default     = true
}

variable "ecr_lifecycle_count" {
  description = "Number of images to keep in ECR"
  type        = number
  default     = 10
}
