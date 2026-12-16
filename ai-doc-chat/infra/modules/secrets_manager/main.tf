# Variable for key-value pair
variable "key-value" {
  default = {
    key1 = "value1"
  }

  type = map(string)
}

# Create AWS Secret Manager for Salesforce
resource "aws_secretsmanager_secret" "sf-bedrock-chat-helper-open-api-secrets" {
  name = var.secret_name_open_api_key
  description = "Secret details for salesforce for sf-bedrock-chat-helper lambda"
  lifecycle {
    ignore_changes = [tags]
  }
  tags = {
    "Environment" = "uat"
    "Project" = "ai-doc-chat"
    "CreatedBy" = "nadhiya.balasubramanian@okta.com"
    "CreatedDate" = "2024-05-01T20:02:37Z"
    "RotatedBy" = "nadhiya.balasubramanian@okta.com"
    "RotatedDate" = "2024-05-01T20:02:38Z"
  }
}

# Create AWS Secret Manager Version for Salesforce
resource "aws_secretsmanager_secret_version" "openAI-secret-version" {
  secret_id     = aws_secretsmanager_secret.sf-bedrock-chat-helper-open-api-secrets.id
  secret_string = jsonencode(var.key-value)
}


# Create AWS Secret Manager for AmazonKendra-Confluence-key
resource "aws_secretsmanager_secret" "sf-bedrock-chat-helper-confluence-secrets" {
  name = var.secret_name_confluence_key
  description = "Secret details for confluence for sf-bedrock-chat-helper lambda"
  lifecycle {
    ignore_changes = [tags]
  }
  tags = {
    "Environment" = "uat"
    "Project" = "ai-doc-chat"
    "CreatedBy"   = "nadhiya.balasubramanian@okta.com"
    "CreatedDate" = "2024-05-01T20:02:37Z"
    "RotatedBy"   = "nadhiya.balasubramanian@okta.com"
    "RotatedDate" = "2024-05-01T20:02:38Z"
  }
}

# Create AWS Secret Manager Version for Salesforce
resource "aws_secretsmanager_secret_version" "AmazonKendra-Confluence-key-secret-version" {
  secret_id     = aws_secretsmanager_secret.sf-bedrock-chat-helper-confluence-secrets.id
  secret_string = jsonencode(var.key-value)
}


