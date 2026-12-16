output "distribution_domain_name" {
  value = module.distribution.distribution_domain_name
}

output "bucket_name" {
  value = module.s3_deployment.bucket_name
}

output "bucket_region" {
  value = module.s3_deployment.bucket_region
}

output "bucket_regional_domain_name" {
  value = module.s3_deployment.bucket_regional_domain_name
}