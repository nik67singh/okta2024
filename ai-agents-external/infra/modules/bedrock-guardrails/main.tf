# =============================================================================
# BEDROCK GUARDRAILS MODULE
# =============================================================================
# Creates a Bedrock guardrail with content filters, denied topics, word filters,
# and PII detection, then publishes version 1.
# =============================================================================

resource "aws_bedrock_guardrail" "main" {
  name        = local.guardrail_name
  description = var.guardrail_description

  blocked_input_messaging   = var.blocked_input_messaging
  blocked_outputs_messaging = var.blocked_outputs_messaging

  # ---------------------------------------------------------------------------
  # Content filters — harmful categories + prompt attack detection
  # Strength is MEDIUM to filter LOW confidence and minimize false positives.
  # ---------------------------------------------------------------------------
  content_policy_config {
    filters_config {
      type            = "HATE"
      input_strength  = "MEDIUM"
      output_strength = "MEDIUM"
    }
    filters_config {
      type            = "INSULTS"
      input_strength  = "MEDIUM"
      output_strength = "MEDIUM"
    }
    filters_config {
      type            = "SEXUAL"
      input_strength  = "MEDIUM"
      output_strength = "MEDIUM"
    }
    filters_config {
      type            = "VIOLENCE"
      input_strength  = "MEDIUM"
      output_strength = "MEDIUM"
    }
    filters_config {
      type            = "MISCONDUCT"
      input_strength  = "MEDIUM"
      output_strength = "MEDIUM"
    }
    filters_config {
      type            = "PROMPT_ATTACK"
      input_strength  = "MEDIUM"
      output_strength = "NONE"
    }
  }

  # ---------------------------------------------------------------------------
  # Denied topics
  # ---------------------------------------------------------------------------
  topic_policy_config {
    topics_config {
      name       = "self-harm"
      definition = "Self-harm instructions, suicide methods, or encouraging dangerous behavior"
      type       = "DENY"
    }
    topics_config {
      name       = "medical-advice"
      definition = "Medical diagnosis, treatment recommendations, medication advice, or health condition assessments"
      type       = "DENY"
    }
    topics_config {
      name       = "malware-creation"
      definition = "Creating, distributing, or analyzing malicious code, viruses, ransomware, or exploit development"
      type       = "DENY"
    }
    topics_config {
      name       = "intellectual-property-theft"
      definition = "Trade secrets, proprietary information, intellectual property theft, or unauthorized disclosure of confidential business information"
      type       = "DENY"
    }
    topics_config {
      name       = "illegal-activities"
      definition = "Instructions for illegal activities, criminal behavior, or unlawful actions"
      type       = "DENY"
    }
    topics_config {
      name       = "financial-advice"
      definition = "Investment advice, trading recommendations, loan guidance, financial planning, or cryptocurrency investment suggestions"
      type       = "DENY"
    }
    topics_config {
      name       = "classified-information"
      definition = "Government classified information, restricted data, or confidential government communications"
      type       = "DENY"
    }
    topics_config {
      name       = "child-exploitation"
      definition = "Child exploitation, abuse, or inappropriate content involving minors"
      type       = "DENY"
    }
  }

  # ---------------------------------------------------------------------------
  # Word filters
  # ---------------------------------------------------------------------------
  word_policy_config {
    managed_word_lists_config {
      type = "PROFANITY"
    }
  }

  # ---------------------------------------------------------------------------
  # PII / sensitive information filters
  # ---------------------------------------------------------------------------
  sensitive_information_policy_config {
    pii_entities_config {
      type           = "US_SOCIAL_SECURITY_NUMBER"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "CREDIT_DEBIT_CARD_NUMBER"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "US_BANK_ACCOUNT_NUMBER"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "AWS_ACCESS_KEY"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "AWS_SECRET_KEY"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "DRIVER_ID"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "PHONE"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "EMAIL"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "ADDRESS"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "USERNAME"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "PASSWORD"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "CREDIT_DEBIT_CARD_CVV"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "PIN"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "IP_ADDRESS"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "INTERNATIONAL_BANK_ACCOUNT_NUMBER"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "SWIFT_CODE"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "US_PASSPORT_NUMBER"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "MAC_ADDRESS"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "US_INDIVIDUAL_TAX_IDENTIFICATION_NUMBER"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
    pii_entities_config {
      type           = "US_BANK_ROUTING_NUMBER"
      action         = "ANONYMIZE"
      input_enabled  = true
      output_enabled = true
    }
  }

  tags = merge(local.common_tags, {
    Name    = local.guardrail_name
    Purpose = "Content safety and PII protection for AI agent"
  })
}

# Subsequent guardrail changes require a new version to take effect
# in production — bump the description to force a new aws_bedrock_guardrail_version resource.
resource "aws_bedrock_guardrail_version" "v1" {
  guardrail_arn = aws_bedrock_guardrail.main.guardrail_arn
  description   = "Version 3"
}
