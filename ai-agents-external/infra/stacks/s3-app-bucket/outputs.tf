output "bucket_id" {
  description = "ID of the S3 App bucket"
  value       = aws_s3_bucket.app_bucket.id
}

output "bucket_arn" {
  description = "ARN of the S3 App bucket"
  value       = aws_s3_bucket.app_bucket.arn
}
