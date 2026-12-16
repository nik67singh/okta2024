# Copy this file to terraform.tfvars and fill in real values.
# terraform.tfvars is gitignored — never commit real IDs.

aws_region   = "us-west-2"
cluster_name = "tdi-load-test"

# Your existing VPC
vpc_id = "vpc-0737b4341597ae409"

# At least 2 subnets in different AZs for the ALB
public_subnet_ids = [
  "subnet-03f35cfa053df3701",
  "subnet-0e46b373d8fd7e313",
  "subnet-0f9455821012755d0"
]

# Subnets for ECS Fargate tasks (can be same as above)
ecs_subnet_ids = [
  "subnet-03f35cfa053df3701",
  "subnet-0e46b373d8fd7e313",
  "subnet-0f9455821012755d0"
]

# Restrict Locust web UI to your office/VPN IP — change to ["0.0.0.0/0"] to open to everyone
allowed_cidr_blocks = ["172.24.0.0/16"]

s3_report_bucket = "tdi-test-locust-reports"

cicd_role_arn = "arn:aws:iam::020125249763:role/github-runner-oidc-role"