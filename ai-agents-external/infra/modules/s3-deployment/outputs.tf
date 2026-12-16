output "bucket_id" {
  description = "S3 bucket ID"
  value       = aws_s3_bucket.this.id
}

output "bucket_arn" {
  description = "S3 bucket ARN"
  value       = aws_s3_bucket.this.arn
}

output "bucket_name" {
  description = "S3 bucket name"
  value       = aws_s3_bucket.this.bucket
}

output "bucket_domain_name" {
  description = "S3 bucket domain name"
  value       = aws_s3_bucket.this.bucket_domain_name
}

output "bucket_regional_domain_name" {
  description = "S3 bucket regional domain name"
  value       = aws_s3_bucket.this.bucket_regional_domain_name
}

output "bucket_region" {
  description = "S3 bucket region"
  value       = aws_s3_bucket.this.region
}

output "asset_files" {
  description = "List of uploaded files"
  value       = keys(aws_s3_object.asset)
}

output "asset_files_count" {
  description = "Number of uploaded files"
  value       = length(aws_s3_object.asset)
}

output "s3_bucket_policy" {
  description = "S3 bucket policy"
  value       = aws_s3_bucket_policy.this.policy
}

