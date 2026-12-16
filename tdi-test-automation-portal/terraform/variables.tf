variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "us-west-2"
}

variable "vpc_id" {
  description = "Existing VPC to deploy into"
  type        = string
}

variable "public_subnet_ids" {
  description = "Subnet IDs for the internal ALB (at least 2 AZs)"
  type        = list(string)
}

variable "ecs_subnet_ids" {
  description = "Subnet IDs for the ECS Fargate task"
  type        = list(string)
}

variable "allowed_cidr_blocks" {
  description = "CIDRs allowed to reach the portal via the ALB. This is the VPN lock — the only access control until SSO is enabled (see has_cert / oidc_secret_name)."
  type        = list(string)
  default     = ["172.24.0.0/16"]
}

# ---------------------------------------------------------------------------
# Scale
#
# Defaults here keep the DPE-688 spike to one cheap, disposable task. Phase 1
# flips these via phase1.tfvars — see the README's spike-vs-Phase-1 table.
# ---------------------------------------------------------------------------

variable "desired_count" {
  description = <<-EOT
    Number of Fargate tasks. Zero is intentional for first-time bootstrap: create
    the ECS service before its first image exists in ECR, push the image, then
    apply again with desired_count = 1. The Terraform AWS provider waiter checks
    one deployment and runningCount == desiredCount; zero tasks satisfies that
    condition, so wait_for_steady_state can stay true throughout. See README.

    WARNING: do not raise above 1 without also setting exactly one of redis_url
    (a no-auth internal endpoint) or redis_url_secret_arn (an authenticated URL
    stored in Secrets Manager). Reflex stores session state on the container's
    local disk by default (state_manager_mode = DISK), which on Fargate is
    per-task ephemeral storage, so a second task cannot see the first task's
    sessions. ALB stickiness only masks this until a task is replaced. See redis.tf.
  EOT
  type        = number
  default     = 0
}

variable "enable_autoscaling" {
  description = "Target-tracking autoscaling on average CPU. Same redis_url prerequisite as desired_count, since scaling out means more than one task."
  type        = bool
  default     = false
}

variable "autoscaling_min_capacity" {
  description = "Minimum task count when autoscaling is enabled"
  type        = number
  default     = 1
}

variable "autoscaling_max_capacity" {
  description = "Maximum task count when autoscaling is enabled"
  type        = number
  default     = 4
}

variable "autoscaling_cpu_target" {
  description = "Target average CPU utilisation percentage for autoscaling"
  type        = number
  default     = 60
}

variable "redis_url" {
  description = "Non-secret, no-auth Redis/Valkey connection URL, injected as REFLEX_REDIS_URL in the environment. Use only for an internal endpoint protected by the task security group. For URLs containing an auth token, use redis_url_secret_arn instead."
  type        = string
  default     = ""
}

variable "redis_url_secret_arn" {
  description = "ARN of a Secrets Manager secret containing an authenticated Redis/Valkey connection URL. ECS resolves it at task start; the secret value is never embedded in Terraform state or the task definition. Mutually exclusive with redis_url."
  type        = string
  default     = ""
}

variable "redis_secret_kms_key_arn" {
  description = "ARN of the customer-managed KMS key encrypting the redis_url_secret_arn secret, if any. Leave empty when the secret uses the account's default aws/secretsmanager key — AWS grants decrypt on that key implicitly to any principal with secretsmanager:GetSecretValue, so no extra IAM grant is needed. Set this when the secret uses a customer-managed key, so the execution role can decrypt it at task start; the key's own key policy must separately allow this role (or a broader principal) to use it."
  type        = string
  default     = ""
}

# ---------------------------------------------------------------------------
# Deployment safety
# ---------------------------------------------------------------------------

variable "deployment_minimum_healthy_percent" {
  description = "Lower bound on healthy tasks during a deployment, as a percentage of desired_count. Declared explicitly rather than inheriting the provider default so the rolling-deploy behaviour is reviewable in code, not only in plan output."
  type        = number
  default     = 100
}

variable "deployment_maximum_percent" {
  description = "Upper bound on RUNNING+PENDING tasks during a deployment. With 100/200 and desired_count=1, ECS starts the replacement task before stopping the old one, so there is no gap in service."
  type        = number
  default     = 200
}

variable "wait_for_steady_state" {
  description = "Block terraform apply until ECS reports the service stable. Pairs with the deployment circuit breaker: the breaker rolls a bad deploy back, this makes CI actually fail instead of reporting success on a broken rollout."
  type        = bool
  default     = true
}

variable "enable_execute_command" {
  description = "Allow `aws ecs execute-command` to open a shell in a running task. Useful while the stack is new; grants container shell access to anyone with the IAM permission, so review before the portal handles anything sensitive."
  type        = bool
  default     = true
}

# ---------------------------------------------------------------------------
# ALB / target group tuning
# ---------------------------------------------------------------------------

variable "health_check_interval" {
  description = "Seconds between ALB health checks"
  type        = number
  default     = 15
}

variable "health_check_healthy_threshold" {
  description = "Consecutive passing checks before a target is considered healthy"
  type        = number
  default     = 2
}

variable "health_check_unhealthy_threshold" {
  description = "Consecutive failing checks before a target is considered unhealthy"
  type        = number
  default     = 2
}

variable "deregistration_delay" {
  description = "Seconds the ALB drains connections from a removed target. The AWS default of 300 adds five minutes to every deploy; this app does not need that much draining."
  type        = number
  default     = 30
}

variable "enable_deletion_protection" {
  description = "ALB deletion protection. Off for the spike so it can be torn down. NOTE: the companion `prevent_destroy` lifecycle rule cannot be driven by a variable — Terraform requires a literal there — so Phase 1 needs a one-line edit in alb.tf as well."
  type        = bool
  default     = false
}

variable "db_final_snapshot_suffix" {
  description = "Suffix of the RDS final snapshot name (<name>-<suffix>) taken on destroy, which is always required. Must not match an existing snapshot: change it (e.g. to a date) before a destroy if an earlier teardown already used the current value."
  type        = string
  default     = "final"
}

variable "okta_logout_url" {
  description = "Okta end-session URL the portal's Log out action redirects to, including post_logout_redirect_uri (which must be registered as a sign-out redirect URI on the Okta app). The ALB has no logout of its own: without this the Okta session survives and the next request signs the user straight back in, so when empty the Log out link is hidden."
  type        = string
  default     = ""
}

variable "reports_bucket" {
  description = "S3 bucket of HTML test reports the dashboard lists and reads. The task role gets read-only access to this bucket only. Must match BUCKET in tdi_portal/s3_reports.py."
  type        = string
  default     = "tdi-ai-regression-tests"
}

variable "locust_report_buckets" {
  description = "S3 buckets the Performance tab reads Locust load-test runs from (one per project, written by each project's Locust stack). The task role gets read-only access to these buckets only. Must include the buckets in LOCUST_BUCKETS in tdi_portal/locust_reports.py, or those set in TDI_LOCUST_BUCKETS. Empty turns the access off."
  type        = list(string)
  default     = ["tdi-test-locust-reports-okta-one", "tdi-test-locust-reports-external-cs"]
}

variable "locust_runners" {
  description = "Optional private Locust control endpoints and Secrets Manager bearer-token ARNs, keyed by external_cs or okta_one. Values are read at runtime by the task role; never supply token values. Empty disables native execution without changing S3 report access."
  type = map(object({
    url        = string
    secret_arn = string
  }))
  default = {}

  validation {
    condition = length(distinct([for runner in values(var.locust_runners) : runner.secret_arn])) == length(var.locust_runners) && alltrue([
      for project, runner in var.locust_runners :
      contains(["external_cs", "okta_one"], project) &&
      runner.url == lookup({
        external_cs = "http://master.locust-external-cs.internal:8089"
        okta_one    = "http://master.locust-okta-one.internal:8089"
      }, project, "") &&
      can(regex("^arn:[a-z0-9-]+:secretsmanager:[a-z0-9-]+:[0-9]{12}:secret:[A-Za-z0-9/_+=.@-]+$", runner.secret_arn))
    ])
    error_message = "Each Locust runner must use an allowlisted project, its existing private Cloud Map HTTP origin on port 8089, and a distinct exact Secrets Manager ARN (not a token or wildcard)."
  }
}

variable "log_retention_days" {
  description = "CloudWatch retention for container logs. 7 is fine for a spike; Phase 1 should hold longer."
  type        = number
  default     = 7
}

# ---------------------------------------------------------------------------
# HTTPS + Okta SSO (dormant until an ACM certificate exists)
# ---------------------------------------------------------------------------

variable "portal_host" {
  description = "Hostname the ACM certificate is issued for. Only used when has_cert is true; otherwise the portal is served on the ALB's own DNS name."
  type        = string
  default     = "tdi-devprod-portal.atko.ai"
}

variable "manage_cert" {
  description = "Manage the ACM certificate for portal_host in Terraform (aws_acm_certificate). Keep this true for the certificate's whole lifetime: once the HTTPS listener uses it (has_cert = true), setting it false makes the next apply try to destroy a certificate that is in use. This account cannot write to the atko.ai DNS zone, so Terraform can request the cert but cannot validate it — read the cert_validation_* outputs and hand them to BT Infra's DNS intake ticket. Independent of has_cert: this manages the cert, has_cert switches the ALB to use one already ISSUED."
  type        = bool
  default     = false
}

variable "has_cert" {
  description = "Whether an ISSUED ACM certificate exists for portal_host. When true, provisions the HTTPS listener and the Okta OIDC authenticate rule; when false, a plain HTTP listener. The certificate may be managed by manage_cert or provisioned externally; Terraform looks up the ISSUED certificate for the listener, while its DNS validation record is provisioned out-of-band."
  type        = bool
  default     = false
}

variable "oidc_secret_name" {
  description = "Secrets Manager secret holding the Okta OIDC CLIENT_ID / CLIENT_SECRET. Optional: when empty, has_cert gives HTTPS only, without the Okta login rule."
  type        = string
  default     = ""
}

variable "container_port" {
  description = "Port the Reflex app listens on. `reflex run --env prod` serves frontend + backend on this single port."
  type        = number
  default     = 3000
}

variable "health_check_path" {
  description = "ALB target group health check path. Reflex exposes /_health on the backend."
  type        = string
  default     = "/_health"
}

variable "image_tag" {
  description = "Docker image tag to deploy"
  type        = string
  default     = "latest"
}

variable "task_cpu" {
  description = "CPU units for the Fargate task"
  type        = number
  default     = 1024
}

variable "task_memory" {
  description = "Memory (MiB) for the Fargate task"
  type        = number
  default     = 2048
}

variable "cicd_role_arn" {
  description = "IAM role ARN of the CI/CD runner that creates the encrypted ECR repository and pushes images"
  type        = string
}

variable "alb_idle_timeout" {
  description = "ALB idle timeout in seconds. Must exceed the default 60s or the ALB cuts Reflex's event WebSocket."
  type        = number
  default     = 300
}

# ---------------------------------------------------------------------------
# Database (rds.tf)
# ---------------------------------------------------------------------------

variable "db_engine_version" {
  description = "Postgres major version for the portal database"
  type        = string
  default     = "16"
}

variable "db_instance_class" {
  description = "RDS instance class. The table holds users and grants only, so the smallest class is plenty."
  type        = string
  default     = "db.t4g.micro"
}

variable "db_allocated_storage" {
  description = "Initial storage in GiB"
  type        = number
  default     = 20
}

variable "db_max_allocated_storage" {
  description = "Storage autoscaling ceiling in GiB"
  type        = number
  default     = 50
}

variable "db_multi_az" {
  description = "Standby replica in a second AZ. Off for the spike; turn on for Phase 1."
  type        = bool
  default     = false
}

variable "db_backup_retention_days" {
  description = "Days of automated backups. Grants are the portal's access record, so keep some."
  type        = number
  default     = 7
}

variable "github_app_secret_arn" {
  description = "ARN of the Secrets Manager secret holding the GitHub App credentials as JSON: {\"app_id\", \"installation_id\", \"private_key\"}. Empty disables the GitHub integration. Read at runtime by the task role, not injected into the container environment."
  type        = string
  default     = ""
}

variable "github_app_secret_kms_key_arn" {
  description = "CMK that encrypts github_app_secret_arn. Leave empty if it uses the default aws/secretsmanager key."
  type        = string
  default     = ""
}

variable "jira_secret_arn" {
  description = "ARN of the Secrets Manager secret holding the Jira service-account credentials as JSON: {\"Jira_Username\", \"Jira_APIToken\"}. Empty disables the Create JIRA button. Read at runtime by the task role, not injected into the container environment."
  type        = string
  default     = ""
}

variable "jira_project_key" {
  description = "Jira project that Create JIRA files product-bug tickets in (e.g. DPE)."
  type        = string
  default     = "DPE"
}

variable "grafana_secret_arn" {
  description = "ARN of the Secrets Manager secret holding a read-only (metrics:read) Grafana Cloud token as JSON: {\"prometheus_url\", \"user\", \"token\"}. Empty leaves the Metrics tab unconfigured. Read at runtime by the task role, not injected into the container environment."
  type        = string
  default     = ""
}

variable "axe_test_user_secret_patterns" {
  description = <<-EOT
    Secrets Manager name patterns (not ARNs) of the test users the axe runners
    may read for signed-in scans. "*" matches any characters, so the default
    "*_Credentials" covers every test-user secret, including ones added later,
    with no deploy. Only the axe runners' task role gets this; the portal's
    role can't read them. Who may run a signed-in scan is decided in the
    portal (Run accessibility scans permission + team). Empty means no access.
  EOT
  type        = list(string)
  default     = ["*_Credentials"]

  validation {
    # Must end in _Credentials, so a pattern can't reach the portal's own
    # secrets (GitHub App, OIDC, Slack, database).
    condition     = alltrue([for n in var.axe_test_user_secret_patterns : can(regex("^[A-Za-z0-9_+=.@*-]*_Credentials$", n))])
    error_message = "Each entry must be a secret name or pattern ending in _Credentials (\"*\" allowed), with no ARN or path."
  }
}

variable "github_actions_dispatch" {
  description = "Allow the portal to start GitHub Actions workflows (sets GITHUB_ACTIONS_DISPATCH=1). Who may start one is still decided in the portal by role/permission (Admin or Trigger jobs). Needs the GitHub App to have Actions: Read & write. Set false to make the portal read-only."
  type        = bool
  default     = true
}

variable "axe_runner_count" {
  description = "Axe runner tasks (terraform/axe_runner.tf): how many Accessibility scans run at once; the rest wait in the queue. 0 for bootstrap, before the runner image is in ECR. 3-4 is the usual baseline; raise to 8-9 for busy periods."
  type        = number
  default     = 0

  validation {
    condition     = var.axe_runner_count >= 0 && var.axe_runner_count <= 10 && floor(var.axe_runner_count) == var.axe_runner_count
    error_message = "axe_runner_count must be a whole number from 0 to 10."
  }
}

variable "axe_runner_cpu" {
  description = "CPU units per axe runner task. One headless Chromium scanning a page uses about one vCPU at peak."
  type        = number
  default     = 1024
}

variable "axe_runner_memory" {
  description = "Memory (MiB) per axe runner task: Chromium, axe-core and the result held before saving."
  type        = number
  default     = 2048
}
