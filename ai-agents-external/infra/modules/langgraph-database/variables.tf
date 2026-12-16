# =============================================================================
# LANGRAPH DATABASE MODULE - VARIABLES
# =============================================================================

variable "project_name" {
  description = "Project name for resource naming"
  type        = string
}

variable "environment" {
  description = "Environment (dev, uat, prod)"
  type        = string
}

variable "vpc_id" {
  description = "VPC ID"
  type        = string
}

variable "subnet_ids" {
  description = "Subnet IDs for DB subnet group"
  type        = list(string)
}

variable "eks_node_security_group_id" {
  description = "EKS node security group ID for DB ingress"
  type        = string
}

variable "kms_key_id" {
  description = "KMS key ID for encryption"
  type        = string
}

variable "engine_version" {
  description = "Aurora PostgreSQL engine version"
  type        = string
  default     = "17.7"
}

variable "allow_major_version_upgrade" {
  description = "Allow major engine version upgrades. Enable only during planned upgrade runs; leave false otherwise to prevent accidental in-place major upgrades."
  type        = bool
  default     = false
}

variable "apply_immediately" {
  description = "Apply DB changes immediately instead of waiting for the next maintenance window. Set true to force minor version upgrades to take effect on next apply."
  type        = bool
  default     = false
}

variable "instance_class" {
  description = "Aurora DB instance class. Use 'db.serverless' for Aurora Serverless v2."
  type        = string
  default     = "db.serverless"
}

variable "serverless_min_capacity" {
  description = "Minimum Aurora Serverless v2 capacity in ACUs (0.5–128). Ignored when instance_class != db.serverless."
  type        = number
  default     = 0.5
  validation {
    condition     = var.serverless_min_capacity >= 0.5 && var.serverless_min_capacity <= 128
    error_message = "serverless_min_capacity must be between 0.5 and 128 ACUs."
  }
}

variable "serverless_max_capacity" {
  description = "Maximum Aurora Serverless v2 capacity in ACUs (1–128). Ignored when instance_class != db.serverless."
  type        = number
  default     = 8
  validation {
    condition     = var.serverless_max_capacity >= 1 && var.serverless_max_capacity <= 128
    error_message = "serverless_max_capacity must be between 1 and 128 ACUs."
  }
}

variable "backup_retention_days" {
  description = "Backup retention in days"
  type        = number
  default     = 7
}

variable "deletion_protection" {
  description = "Enable deletion protection"
  type        = bool
  default     = true
}

variable "skip_final_snapshot" {
  description = "Skip final snapshot on destroy"
  type        = bool
  default     = false
}

variable "performance_insights_enabled" {
  description = "Enable Performance Insights"
  type        = bool
  default     = true
}

variable "performance_insights_retention_period" {
  description = "Retention period in days for Performance Insights data (7 or 731)."
  type        = number
  default     = 7
}

variable "monitoring_interval" {
  description = "Enhanced Monitoring interval in seconds (0 disables). Valid values: 0, 1, 5, 10, 15, 30, 60."
  type        = number
  default     = 60
}

variable "enabled_cloudwatch_logs_exports" {
  description = "List of log types to export to CloudWatch Logs. Aurora PostgreSQL supports: postgresql"
  type        = list(string)
  default     = ["postgresql"]
}

variable "common_tags" {
  description = "Common tags"
  type        = map(string)
  default     = {}
}

variable "iam_database_authentication_enabled" {
  description = "Enable IAM database authentication. When true, credentials secret uses iam_auth format (no password)."
  type        = bool
  default     = true
}

variable "reader_instance_count" {
  description = "Number of Aurora reader instances to create (0 = writer-only)."
  type        = number
  default     = 0
  validation {
    condition     = var.reader_instance_count >= 0 && floor(var.reader_instance_count) == var.reader_instance_count
    error_message = "reader_instance_count must be a non-negative integer."
  }
}

variable "replica_instance_class" {
  description = "Instance class for reader instances. Defaults to the same as the primary."
  type        = string
  default     = null
}

variable "create_db_proxy" {
  description = "Create an RDS Proxy in front of the primary DB instance"
  type        = bool
  default     = false
}

variable "tooling_node_subnet_cidrs" {
  description = "CIDRs of the tooling VPC CNI pod subnets (e.g. [\"100.64.64.0/18\", \"100.64.128.0/18\", \"100.64.192.0/18\"]). Pod IPs come from CNI subnets (not node subnets) because custom networking is enabled. When set, allows Argo Workflows CI pods to connect to the DB over Transit Gateway for running migrations. Defaults to empty (no rule created)."
  type        = list(string)
  default     = []
}

variable "developer_vpn_cidrs" {
  description = "VPN CIDR ranges that developers use to connect to Aurora directly from IDE clients (e.g. [\"172.24.0.0/16\"]). When non-empty, creates an SG ingress rule on port 5432, a developer_readonly PostgreSQL role with SELECT-only access, and an IAM policy scoped to its Secrets Manager secret. Leave empty (default) to disable all developer direct-access resources."
  type        = list(string)
  default     = []
}


variable "eks_cluster_name" {
  description = "EKS cluster name used by local-exec provisioners to configure kubectl context before running kubectl commands. Defaults to the standard naming convention."
  type        = string
  default     = ""
}
