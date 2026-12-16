
resource "aws_dynamodb_table" "feedback_table" {
  name         = var.feedback_table_name
  billing_mode  = "PAY_PER_REQUEST"
  hash_key      = "id"  # Partition key
   attribute {
    name = "id"
    type = "S"
  }
}

resource "aws_dynamodb_table" "GenAI_prompt_table" {
  name         = var.prompt_table_name
  billing_mode  = "PAY_PER_REQUEST"
  hash_key      = "source"  # Partition key

    attribute {
    name = "source"
    type = "S"
  }
}