variable "project_name" {
  description = "Project prefix for naming/tagging"
  type        = string
}

variable "common_tags" {
  description = "Common tags applied to all resources"
  type        = map(string)
  default     = {}
}
