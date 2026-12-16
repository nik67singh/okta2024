# =============================================================================
# LANGRAPH DATABASE STACK
# =============================================================================

module "langgraph_database" {
  source = "../../modules/langgraph-database"

  project_name     = var.project_name
  environment      = var.environment
  common_tags      = var.common_tags
  eks_cluster_name = data.aws_eks_cluster.platform.name

  vpc_id                     = data.aws_vpc.platform.id
  subnet_ids                 = data.aws_subnets.database.ids
  eks_node_security_group_id = data.aws_security_group.eks_nodes.id
  kms_key_id                 = data.aws_kms_alias.platform.target_key_arn

  engine_version                        = var.engine_version
  allow_major_version_upgrade           = var.allow_major_version_upgrade
  apply_immediately                     = var.apply_immediately
  instance_class                        = var.instance_class
  serverless_min_capacity               = var.serverless_min_capacity
  serverless_max_capacity               = var.serverless_max_capacity
  backup_retention_days                 = var.backup_retention_days
  deletion_protection                   = var.deletion_protection
  skip_final_snapshot                   = var.skip_final_snapshot
  performance_insights_enabled          = var.performance_insights_enabled
  performance_insights_retention_period = var.performance_insights_retention_period
  monitoring_interval                   = var.monitoring_interval
  enabled_cloudwatch_logs_exports       = var.enabled_cloudwatch_logs_exports
  iam_database_authentication_enabled   = var.iam_database_authentication_enabled

  reader_instance_count     = var.reader_instance_count
  replica_instance_class    = var.replica_instance_class
  create_db_proxy           = var.create_db_proxy
  tooling_node_subnet_cidrs = var.tooling_node_subnet_cidrs
  developer_vpn_cidrs       = var.developer_vpn_cidrs
}
