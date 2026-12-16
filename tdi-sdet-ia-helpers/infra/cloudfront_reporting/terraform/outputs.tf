output "distribution_id" {
  description = "CloudFront distribution ID"
  value       = aws_cloudfront_distribution.reports.id
}

output "distribution_domain_name" {
  description = "CloudFront distribution domain — set this as distribution-domain-name in the report-signing Secrets Manager secret so upload_report_to_s3 signs URLs against this distribution."
  value       = aws_cloudfront_distribution.reports.domain_name
}

output "distribution_arn" {
  description = "CloudFront distribution ARN"
  value       = aws_cloudfront_distribution.reports.arn
}

output "public_key_id" {
  description = "CloudFront public key ID — set this as cloudfront-public-key-id in the report-signing secret."
  value       = aws_cloudfront_public_key.reports.id
}

output "key_group_id" {
  value = aws_cloudfront_key_group.reports.id
}

output "origin_access_control_id" {
  value = aws_cloudfront_origin_access_control.reports.id
}

output "bucket_policy_sid" {
  value = "AllowCloudFrontReports"
}
