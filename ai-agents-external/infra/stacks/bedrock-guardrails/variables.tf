variable "project_name" {
  description = "Project prefix used for naming and tagging resources"
  type        = string
}

variable "environment" {
  description = "Deployment environment (dev, uat, prod)"
  type        = string
}

variable "common_tags" {
  description = "Common tags to apply to all resources"
  type        = map(string)
  default     = {}
}

variable "guardrail_name" {
  description = "Name for the Bedrock guardrail. Defaults to <project_name>-guardrail-<environment>."
  type        = string
  default     = ""
}

variable "guardrail_description" {
  description = "Description for the Bedrock guardrail"
  type        = string
  default     = "Comprehensive content guardrail for AI agent responses"
}

variable "blocked_input_messaging" {
  description = "Message shown to users when their input is blocked"
  type        = string
  default     = "Request blocked: Contains restricted content, personal information, or security violations. Incident logged. Contact support for assistance."
}

variable "blocked_outputs_messaging" {
  description = "Message shown to users when the model output is blocked"
  type        = string
  default     = "Response blocked: Contains restricted content or policy violations. Please try a different query. Incident logged."
}

# =============================================================================
# SSM CONFIGURATION
# =============================================================================
# The guardrail ID and version are written to SSM under the backend prefix so
# the backend service reads them at startup without any hardcoded values in CI.
# =============================================================================

variable "ssm_prefix_backend" {
  description = "SSM parameter path prefix for the backend service (e.g. /CSExternal/Dev/Backend). Leave empty to skip SSM writes."
  type        = string
  default     = ""
}
