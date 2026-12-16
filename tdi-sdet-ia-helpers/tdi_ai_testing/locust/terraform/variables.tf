variable "aws_region" {
  description = "AWS region"
  default     = "us-west-2"
}

variable "aws_profile" {
  description = "AWS CLI profile to use"
  default     = "okta-bt-ia-devprod-cicd"
}

variable "vpc_id" {
  description = "Existing VPC ID to deploy into"
  type        = string
}

variable "public_subnet_ids" {
  description = "Public subnet IDs for the ALB (at least 2 AZs)"
  type        = list(string)
}

variable "ecs_subnet_ids" {
  description = "Subnet IDs for ECS Fargate tasks (can be same as public)"
  type        = list(string)
}

variable "allowed_cidr_blocks" {
  description = "CIDRs allowed to access the Locust web UI via ALB"
  type        = list(string)
  default     = ["172.24.0.0/16"]
}

variable "worker_count" {
  description = "Number of Locust worker ECS tasks"
  default     = 4
}

variable "image_tag" {
  description = "Docker image tag to deploy"
  default     = "latest"
}

variable "s3_report_bucket" {
  description = "S3 bucket where Locust reports are uploaded"
  default     = "tdi-test-locust-reports"
}

variable "s3_report_prefix" {
  description = "S3 prefix where Locust reports are uploaded"
  default     = "locust-reports"
}

variable "secret_name_locator" {
  description = "AWS Secrets Manager secret name injected as SECRET_NAME_LOCATOR. Required when auth.method is cookie."
  default     = ""
}

variable "secret_name_locators" {
  description = "All AWS Secrets Manager secret names referenced by the agent's load_profile.yml (auth.secret_name plus each environment's secret), used to scope task role read/write access."
  type        = list(string)
  default     = []
}

variable "portal_secret_arn" {
  description = "Optional ARN of this project's raw SecretString bearer token for native portal controls. Read at runtime using the task role; empty disables the API. Never add this to secret_name_locators (those permit cookie writes)."
  type        = string
  default     = ""

  validation {
    condition     = var.portal_secret_arn == "" || can(regex("^arn:[a-z0-9-]+:secretsmanager:[a-z0-9-]+:[0-9]{12}:secret:[A-Za-z0-9/_+=.@-]+$", var.portal_secret_arn))
    error_message = "portal_secret_arn must be empty or an exact Secrets Manager ARN, not a token or wildcard."
  }
}

variable "portal_task_security_group_id" {
  description = "Optional exact portal ECS task SG allowed to reach the master's port 8089, including legacy routes. Not the portal ALB or axe-runner SG; empty adds no ingress."
  type        = string
  default     = ""

  validation {
    condition     = var.portal_task_security_group_id == "" || can(regex("^sg-[0-9a-f]+$", var.portal_task_security_group_id))
    error_message = "portal_task_security_group_id must be empty or a single security group ID."
  }
}

variable "cluster_name" {
  description = "ECS cluster name"
  default     = "tdi-load-test"
}

variable "agent_slug" {
  description = "Slug of the agent to deploy"
  default     = ""
}

variable "master_cpu" {
  description = "CPU units for the master ECS task"
  default     = 1024
}

variable "worker_cpu" {
  description = "CPU units for each worker ECS task"
  default     = 512
}

variable "master_memory" {
  description = "Memory (MiB) for the master ECS task"
  default     = 2048
}

variable "worker_memory" {
  description = "Memory (MiB) for each worker ECS task"
  default     = 1024
}

variable "cicd_role_arn" {
  description = "IAM role ARN of the CI/CD runner that pushes images to ECR"
  type        = string
}

variable "has_cert" {
  description = "Whether an issued ACM certificate exists for <agent_slug>.tdi-locust.atko.ai. Auto-detected by deploy-locust.sh; when true, provisions the ALB's HTTPS listener, otherwise the ALB serves plain HTTP. The OIDC authenticate rule is gated separately on has_sso."
  type        = bool
  default     = false
}

variable "has_sso" {
  description = "Whether to provision the ALB's OIDC authenticate rule in front of the Locust UI. Requires has_cert and a real oidc_secret_name. Leave false until the SSO intake form is approved and the app's CLIENT_ID/CLIENT_SECRET are in Secrets Manager: a certificate is often issued days earlier, and gating the OIDC resources on has_cert alone breaks plan/apply for the whole agent in that gap (the secret version data source would look up a secret literally named \"\"). Turning this false on an agent that already has the rule REMOVES it, leaving the UI reachable with no SSO — the HTTPS listener's default action forwards straight to the target group, so this rule is the only thing gating access."
  type        = bool
  default     = false

  validation {
    # has_sso = true with no secret name is the original failure this gating
    # exists to prevent — reject it at plan time with a clear message instead of
    # letting the secret-version lookup fail on a secret named "".
    condition     = !var.has_sso || var.oidc_secret_name != ""
    error_message = "has_sso = true requires oidc_secret_name to be set (the OIDC rule reads CLIENT_ID/CLIENT_SECRET from that secret). Leave has_sso = false until the SSO app is approved and its credentials exist."
  }

  validation {
    # HTTPS is a prerequisite: the OIDC rule attaches to the HTTPS listener,
    # which only exists when has_cert is true.
    condition     = !var.has_sso || var.has_cert
    error_message = "has_sso = true requires has_cert = true — the OIDC rule attaches to the ALB's HTTPS listener, which is only provisioned when a certificate exists."
  }
}

variable "oidc_secret_name" {
  description = "AWS Secrets Manager secret name holding the OIDC client_id/client_secret used by the ALB's authenticate-oidc rule. Required when has_sso is true; leave blank until the SSO intake form is approved and the app's credentials exist."
  type        = string
  default     = ""
}
