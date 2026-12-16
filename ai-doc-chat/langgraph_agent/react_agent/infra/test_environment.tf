# Terraform configuration for test agent infrastructure

terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region  = "us-west-2"
  profile = "okta-bt-genai-infra-dev"
}

# Test RDS Instance for LangGraph
resource "aws_db_instance" "langgraph_test" {
  identifier           = "langgraph-test-db"
  engine              = "postgres"
  engine_version      = "15.4"
  instance_class      = "db.t3.medium"
  allocated_storage   = 20
  storage_encrypted   = true
  
  db_name  = "langgraph"
  username = "admin"
  password = data.aws_secretsmanager_secret_version.db_password.secret_string
  
  vpc_security_group_ids = [aws_security_group.langgraph_test.id]
  db_subnet_group_name   = aws_db_subnet_group.langgraph_test.name
  
  backup_retention_period = 7
  skip_final_snapshot    = false
  final_snapshot_identifier = "langgraph-test-final-snapshot"
  
  tags = {
    Name        = "langgraph-test-db"
    Environment = "test"
    Purpose     = "performance-testing"
  }
}

# Security Group
resource "aws_security_group" "langgraph_test" {
  name        = "langgraph-test-db-sg"
  description = "Security group for LangGraph test database"
  vpc_id      = data.aws_vpc.main.id
  
  ingress {
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/8"]  # Adjust to your VPC CIDR
  }
  
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
  
  tags = {
    Name = "langgraph-test-db-sg"
  }
}

# Outputs
output "test_db_endpoint" {
  value = aws_db_instance.langgraph_test.endpoint
}

output "test_db_name" {
  value = aws_db_instance.langgraph_test.db_name
}
