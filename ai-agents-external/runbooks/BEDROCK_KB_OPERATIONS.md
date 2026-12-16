# Support Scripts

Support scripts for operational tasks related to the AI Agents External project.

## List Knowledge Base Data Sources

### Purpose

List all data sources for a Bedrock Knowledge Base to discover data source IDs.

### Usage

```bash
make local-ada

PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.kb_list_data_sources \
    --knowledge-base-id YKUUUNGS30
```

### Output

Displays a table with:
- Data Source ID
- Name
- Status (AVAILABLE, DELETING, etc.)
- Last updated timestamp

### Example Workflow

```bash
# 1. Authenticate
make local-ada

# 2. List all data sources for a KB
PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.kb_list_data_sources \
    --knowledge-base-id YKUUUNGS30

# 3. Copy a data source ID from the output

# 4. Trigger ingestion for that specific data source
PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.kb_ingestion \
    --knowledge-base-id YKUUUNGS30 \
    --data-source-id <COPIED_ID> \
    --wait
```

---

## Knowledge Base Ingestion

### Purpose

Trigger Bedrock Knowledge Base data source ingestion/sync jobs on-demand or as part of post-deployment workflows.

### Usage

#### Start Ingestion (Return Immediately)

```bash
make local-ada

PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.kb_ingestion \
    --knowledge-base-id "KB ID" \
    --data-source-id "data source ID"
```

#### Start Ingestion and Wait for Completion

```bash
make local-ada

PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.kb_ingestion \
    --knowledge-base-id "KB ID" \
    --data-source-id "data source ID"
    --wait \
    --poll-interval 30
```

### Configuration

The script supports configuration via both CLI arguments and environment variables (CLI takes precedence):

| CLI Argument | Environment Variable | Default | Description |
|-------------|---------------------|---------|-------------|
| `--knowledge-base-id` | `KB_KNOWLEDGE_BASE_ID` | (required) | Bedrock Knowledge Base ID |
| `--data-source-id` | `KB_DATA_SOURCE_ID` | (required) | Data source ID within the KB |
| `--region` | `KB_AWS_REGION` or `AWS_REGION` | `us-west-2` | AWS region |
| `--wait` | N/A | `false` | Wait for job completion |
| `--poll-interval` | N/A | `30` | Seconds between status checks |
| `--max-wait` | N/A | `3600` | Max wait seconds (1 hour) |

**Note**: Authentication is handled via `make local-ada` which sets up AWS SSO credentials.

### Advanced Options

#### Use Environment Variables

```bash
make local-ada
export KB_KNOWLEDGE_BASE_ID=YKUUUNGS30
export KB_DATA_SOURCE_ID=Z1VUCQGIWZ

PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.kb_ingestion --wait
```

#### Custom Poll Interval and Region

```bash
make local-ada

PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.kb_ingestion \
    --knowledge-base-id YKUUUNGS30 \
    --data-source-id Z1VUCQGIWZ \
    --wait \
    --poll-interval 60 \
    --region us-west-2
```

### Post-Deployment Workflow

After deploying Bedrock KB infrastructure with Terraform:

1. Get the Knowledge Base ID and Data Source ID from Terraform outputs:
   ```bash
   cd infra/stacks/bedrock-knowledge-base
   terraform output knowledge_base_id
   terraform output data_source_id
   ```

2. Authenticate with AWS:
   ```bash
   make local-ada
   ```

3. Trigger initial ingestion:
   ```bash
   PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.kb_ingestion \
       --knowledge-base-id $(terraform output -raw knowledge_base_id) \
       --data-source-id $(terraform output -raw data_source_id) \
       --wait
   ```

### Exit Codes

- `0`: Success
- `1`: Configuration error or ingestion job failed

### Output

The script logs:
- Configuration summary
- Job ID and initial status
- Status updates (when `--wait` is enabled)
- Document statistics (scanned, modified, deleted, failed)
- Final completion status

### Data Source Types Supported

- **S3**: Documents stored in an S3 bucket
- **Web Crawler**: Crawled web pages from seed URLs

Both types use the same ingestion API and script invocation.

---

## Salesforce Knowledge Base Sync

### Purpose

Fetch Knowledge Articles from Salesforce using SOQL queries, convert to Bedrock KB JSONL format, upload to S3, and trigger ingestion. Configuration is stored in SSM Parameter Store and Secrets Manager.

### Features

- ✅ **SSM Parameter Store Configuration**: Environment-aware config (dev/uat/prod)
- ✅ **Secrets Manager Integration**: Secure credential retrieval
- ✅ **SOQL Query Execution**: Direct Salesforce API queries
- ✅ **HTML Cleaning**: Extracts clean text from HTML-formatted fields
- ✅ **Bedrock KB Format**: Individual JSONL files per article
- ✅ **Parallel S3 Upload**: 50 concurrent uploads (~41 files/sec)
- ✅ **Optional Ingestion Trigger**: Automatic KB sync after upload

### SSM Configuration

Configuration is stored at:
```
/CSExternal/{Environment}/KB/salesforce-kb-retriever/config
```

**SSM Parameter Format:**
```json
{
  "service_name": "salesforce-kb-retriever",
  "sf_account_creds": "salesforce-prod-secret",
  "domain": "login",
  "sf_kb_query": "SELECT Id, Title, Overview__c, Resolution__c... FROM Knowledge_Article__kav WHERE PublishStatus='Online'",
  "s3_jsonl_key": "kb-documents/salesforce/",
  "S3_BUCKET_NAME": "ai-agents-external-dev-us-west-2-123456789012",
  "AWS_REGION": "us-west-2",
  "knowledge_base_id": "YKUUUNGS30",
  "data_source_id": "Z1VUCQGIWZ"
}
```

**Setup SSM Parameter:**

SSM parameters are created via Terraform (see Terraform Configuration section below).

### Secrets Manager Configuration

Salesforce credentials are stored in Secrets Manager:

**Secret Format:**
```json
{
  "username": "user@okta.com",
  "password": "your-password",
  "client_id": "consumer-key",
  "client_secret": "consumer-secret",
  "security_token": "token"
}
```

**Secret Names (per environment):**
- Dev: `salesforce-dev-secret`
- UAT: `sf-uat-genaichathelper-user`
- Prod: `salesforce-prod-secret`

### Terraform Configuration

SSM parameters are created via Terraform:

```hcl
# infra/environments/dev/terraform.tfvars
kb_create_sf_sync_config         = true
kb_sf_account_creds_secret_name  = "salesforce-dev-secret"
kb_sf_domain                     = "test"
kb_sf_data_source_name           = "salesforce-kb"
```

Apply Terraform to create the SSM parameter:
```bash
cd infra/environments/dev
terraform plan
terraform apply
```

### Usage

#### Upload Only (No Ingestion)

```bash
# 1. Authenticate
make local-ada

# 2. Upload files to S3
PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.sf_kb_sync \
    --service-name salesforce-kb-retriever \
    --environment dev
```

#### Upload + Trigger Ingestion (No Wait)

```bash
make local-ada

PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.sf_kb_sync \
    --service-name salesforce-kb-retriever \
    --environment uat \
    --trigger-ingestion
```

**Note**: This starts the ingestion job and returns immediately. To wait for completion, run the ingestion script separately:

```bash
PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.kb_ingestion \
    --knowledge-base-id FGKDJDFX07 \
    --data-source-id OMCOC1JO1X \
    --wait
```

#### Override Environment Detection

```bash
# Environment is auto-detected from ENVIRONMENT env var
export ENVIRONMENT=uat

PYTHONPATH=support/src:common/src python -m okta.tdi.external.support.sf_kb_sync \
    --service-name salesforce-kb-retriever \
    --trigger-ingestion
```

### Output Format

Each article is saved as an individual JSONL file:
```
kb-documents/salesforce/ka01234567890.jsonl
kb-documents/salesforce/ka09876543210.jsonl
```

**JSONL Content:**
```json
{
  "AMAZON_BEDROCK_TEXT_CHUNK": "Overview:\nArticle content...\n\nResolution:\nSteps...",
  "AMAZON_BEDROCK_METADATA": "{\"doc_id\":\"ka0...\",\"source_url\":\"https://support.okta.com/...\",\"title\":\"Article Title\"}"
}
```

**Metadata Fields:**
- `doc_id` - Salesforce article ID
- `source_url` - Public URL
- `title` - Article title

### Filtering Logic

Articles are **skipped** if:
- `Public_URL_Okta_Documentation_only__c` does NOT contain "https://support.okta.com"
- All content fields (Overview, Resolution, Applies To, Documentation) are empty

### Performance

**Parallel Upload Performance (50 workers):**
- **5,721 articles**: ~2.3 minutes total
- **Upload rate**: ~41.3 files/sec
- **17x faster** than sequential uploads

### Environment-Specific Configuration

| Environment | Domain | Secret Name | SSM Prefix |
|-------------|--------|-------------|------------|
| Dev | `test` (sandbox) | `salesforce-dev-secret` | `/CSExternal/Dev/KB` |
| UAT | `test` (sandbox) | `sf-uat-genaichathelper-user` | `/CSExternal/Uat/KB` |
| Prod | `login` (production) | `salesforce-prod-secret` | `/CSExternal/Prod/KB` |

### Troubleshooting

#### SSM Parameter Not Found

```
ValueError: SSM parameter not found at: /CSExternal/Dev/KB/salesforce-kb-retriever/config
```

**Solution**: Create SSM parameter via Terraform
```bash
cd infra/environments/dev
terraform apply
```

#### Secrets Manager Access Denied

```
ClientError: An error occurred (AccessDeniedException)
```

**Solution**: Verify IAM permissions and secret name
```bash
aws secretsmanager get-secret-value --secret-id salesforce-dev-secret
```

#### S3 Upload Failed

```
Failed to upload: Permission denied
```

**Solution**: Check IAM role has S3 write permissions
```bash
aws s3 ls s3://ai-agents-external-dev-us-west-2-123456789012/kb-documents/salesforce/
```

#### SOQL Object Error

```
[INVALID_TYPE]: sObject type 'Knowledge__kav' is not supported
```

**Solution**: Use correct Salesforce object name
- ✅ Correct: `Knowledge_Article__kav`
- ❌ Wrong: `Knowledge__kav`
