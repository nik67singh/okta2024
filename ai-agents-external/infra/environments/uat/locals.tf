# =============================================================================
# UAT ENVIRONMENT LOCALS
# =============================================================================

locals {
  environment = module.shared.environment
  common_tags = module.shared.common_tags

  # Multi-datasource configuration (4 sources: 3 web + 1 S3)
  kb_data_sources = [
    # ==========================================================================
    # 1. okta.com - Marketing and Product Pages
    # ==========================================================================
    {
      name        = "okta-com"
      description = "Okta.com marketing and product pages"
      type        = "WEB"

      web_seed_urls = [
        "https://www.okta.com/",
        "https://www.okta.com/products/",
        "https://www.okta.com/faq/",
        "https://www.okta.com/identity-101/whats-the-difference-between-oauth-openid-connect-and-saml/",
        "https://www.okta.com/identity-101/authentication-vs-authorization/",
        "https://www.okta.com/identity-101/why-mfa-is-everywhere/",
        "https://www.okta.com/identity-101/building-zero-trust-networks/",
        "https://www.okta.com/products/single-sign-on-workforce-identity/",
        "https://www.okta.com/products/adaptive-multi-factor-authentication/",
        "https://www.okta.com/identity-101/why-your-company-needs-an-identity-provider/",
      ]
      web_crawler_scope = "HOST_ONLY"
      web_rate_limit    = 300

      web_exclusion_filters = [
        ".*\\.js\\?.*",
        ".*\\.css\\?.*",
        ".*\\.svg$",
        ".*\\.png$",
        ".*\\.jpeg$",
        ".*\\.jpg$",
        ".*\\.gif$",
        ".*\\.js$",
        ".*\\.css$",
        ".*/admin/.*",
        ".*/comment/reply/.*",
        ".*/resources/whitepaper/.*",
        ".*/initiatives/.*",
        ".*/up-and-comers/.*",
        ".*/customers/.*",
        ".*/tag/.*",
        ".*/cookies-policy/.*",
        ".*/video/.*",
        ".*/company/careers/.*",
        ".*/press-room/.*",
        ".*/webinars/.*",
        ".*/integrations/.*",
        "/README.txt",
        ".*/profiles/.*",
        ".*/core/.*"
      ]

      chunking_strategy             = "FIXED_SIZE"
      fixed_size_max_tokens         = 300
      fixed_size_overlap_percentage = 20
    },

    # ==========================================================================
    # 2. developer.okta.com - Developer Documentation
    # ==========================================================================
    {
      name        = "developer-okta-docs"
      description = "Okta developer documentation and code examples"
      type        = "WEB"

      web_seed_urls = [
        "https://developer.okta.com/docs/",
        "https://developer.okta.com/code/"
      ]
      web_crawler_scope = "HOST_ONLY"
      web_rate_limit    = 6

      web_exclusion_filters = [
        ".*\\.png$",
        ".*\\.css$",
        ".*\\.js$",
        ".*\\.jpg$",
        ".*\\.jpeg$",
        ".*\\.pdf$",
        ".*\\.svg$",
        ".*\\.woff$",
        ".*\\.woff2$",
        ".*\\.gif$",
        ".*\\.ico$",
        ".*github\\.com.*",
        ".*/blog/.*",
        ".*/books/.*",
        ".*/okta-sdk-java/apidocs/.*",
        ".*/okta-sdk-nodejs/jsdocs/.*",
        ".*/3rd_party_notices/.*",
        ".*/edit/.*"
      ]

      chunking_strategy             = "FIXED_SIZE"
      fixed_size_max_tokens         = 300
      fixed_size_overlap_percentage = 20
    },

    # ==========================================================================
    # 3. help.okta.com - All English Documentation
    # ==========================================================================
    {
      name        = "okta-help-english-minimal"
      description = "Okta help documentation - Admin, OIE, ASA, OAG, Workflows, End-user, ISPM"
      type        = "WEB"

      web_seed_urls = [
        "https://help.okta.com/en-us/content/index-admin.htm",
        "https://help.okta.com/oie/en-us/content/topics/identity-engine/oie-index.htm",
        "https://help.okta.com/asa/en-us/content/topics/adv_server_access/docs/asa-overview.htm",
        "https://help.okta.com/oag/en-us/content/topics/access-gateway/ag-main.htm",
        "https://help.okta.com/wf/en-us/content/topics/workflows/workflows-main.htm",
        "https://help.okta.com/eu/en-us/content/topics/end-user/end-user-home.htm",
        "https://help.okta.com/ispm/en-us/content/topics/ispm/home.htm"
      ]
      web_crawler_scope = "HOST_ONLY"
      web_rate_limit    = 300

      web_inclusion_filters = [
        "https://help.okta.com/.*/en-us/content/topics/.*",
        "https://help.okta.com/en-us/content/topics/.*"
      ]

      web_exclusion_filters = [
        ".*\\.png$",
        ".*\\.css$",
        ".*\\.js$",
        ".*\\.jpg$",
        ".*\\.jpeg$",
        ".*\\.pdf$",
        ".*\\.svg$",
        ".*\\.woff$",
        ".*\\.woff2$",
        ".*\\.gif$",
        ".*\\.ico$",
        ".*\\.otf$",
        ".*\\.ttf$",
        ".*/content/resources/.*",
        ".*/netlify/.*",
        ".*/tests/.*",
        ".*/Resources/.*",
        ".*/i18n-util/.*",
        ".*/ja-jp/.*"
      ]

      chunking_strategy             = "FIXED_SIZE"
      fixed_size_max_tokens         = 300
      fixed_size_overlap_percentage = 20
    },

    # ==========================================================================
    # 4. Salesforce KB - S3 Data Source
    # ==========================================================================
    {
      name        = "salesforce-kb"
      description = "Salesforce Knowledge Articles from S3"
      type        = "S3"

      s3_bucket_arn       = "arn:aws:s3:::ai-agents-external-uat-us-west-2-334602727034"
      s3_inclusion_prefix = "kb-documents/salesforce/"

      chunking_strategy             = "FIXED_SIZE"
      fixed_size_max_tokens         = 300
      fixed_size_overlap_percentage = 20
    }
  ]
}
