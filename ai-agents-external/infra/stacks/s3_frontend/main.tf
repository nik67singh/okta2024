data "aws_caller_identity" "current" {}

module "s3_deployment" {
  source = "../../modules/s3-deployment"

  project_name = var.project_name
  environment  = var.environment
  common_tags  = var.common_tags

  enable_versioning = true
  asset_path        = "../../../frontend/health"
  bucket_name       = "${var.project_name}-website-${var.environment}-${data.aws_caller_identity.current.account_id}-${var.aws_region}"
}

module "distribution" {
  source = "../../modules/distribution"

  project_name = var.project_name
  environment  = var.environment
  common_tags  = var.common_tags

  origin_id          = "S3Origin"
  origin_secret      = uuid()
  origin_bucket_name = module.s3_deployment.bucket_name
  origin_domain_name = module.s3_deployment.bucket_regional_domain_name # must be regional domain name for CF OAC

  enable_hosted_zone   = true
  base_domain_name     = var.base_domain_name
  hosted_zone_name     = var.base_domain_name
  base_certificate_arn = var.base_certificate_arn
  sub_domain_name      = var.sub_domain_name

  depends_on = [module.s3_deployment]

  providers = {
    aws           = aws
    aws.us_east_1 = aws.us_east_1
  }
}
