# Database Connectivity Setup

The React Agent requires access to a PostgreSQL database (`langgraph-config-db`) which is in a private VPC and not accessible from your local machine.

## Option 1: AWS Systems Manager Session Manager Port Forwarding (Recommended)

This allows secure access to the private RDS database through an EC2 instance in the same VPC.

### Prerequisites
1. Install the AWS Session Manager plugin:
   ```bash
   # macOS
   brew install --cask session-manager-plugin
   
   # Or download from:
   # https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html
   ```

2. Verify installation:
   ```bash
   session-manager-plugin --version
   ```

### Setup Port Forwarding

1. Find an EC2 instance in the same VPC (e.g., LangGraph-Application):
   ```bash
   export AWS_PROFILE=okta-bt-genai-infra-dev
   aws ec2 describe-instances \
     --filters "Name=instance-state-name,Values=running" \
     --query 'Reservations[*].Instances[*].[InstanceId,Tags[?Key==`Name`].Value|[0]]' \
     --output table
   ```

2. Create a port forwarding tunnel to the database:
   ```bash
   # Use the LangGraph-Application instance (i-0266c3f6b956c0efe)
   aws ssm start-session \
     --target i-0266c3f6b956c0efe \
     --document-name AWS-StartPortForwardingSessionToRemoteHost \
     --parameters '{
       "host":["langgraph-config-db.c3wmgeasolxo.us-west-2.rds.amazonaws.com"],
       "portNumber":["5432"],
       "localPortNumber":["5433"]
     }' \
     --profile okta-bt-genai-infra-dev
   ```

3. In a **new terminal**, set environment variables to use the local tunnel:
   ```bash
   export AWS_PROFILE=okta-bt-genai-infra-dev
   export DB_HOST=localhost
   export DB_PORT=5433
   cd /Users/himanshutiwari/Documents/OKTA_WORKSPACE/ai-doc-chat/langgraph_agent/react_agent
   source venv/bin/activate
   ```

4. Run your tests:
   ```bash
   python testing/performance/test_sustained_load.py
   ```

## Option 2: Local PostgreSQL Database (For Testing Only)

Set up a local PostgreSQL database with test data for offline development.

### Prerequisites
```bash
brew install postgresql@14
brew services start postgresql@14
```

### Setup Local Database

1. Create database and user:
   ```bash
   createdb langgraph_test
   psql langgraph_test
   ```

2. In psql, create the schema:
   ```sql
   -- Create agent_config_view (simplified for testing)
   CREATE TABLE agent_config_view AS
   SELECT 
     '986bcb08-0cf8-4931-b28b-4b391c09fd8e'::uuid as agent_id,
     'Test React Agent' as agent_name,
     true as is_kendra,
     true as is_tool,
     'test-index-id' as kendra_index_id,
     ARRAY[]::text[] as kendra_datasource_ids,
     '[]'::jsonb as mcp_tools_json,
     '[{"type": "answer", "model_name": "gpt-4"}]'::jsonb as llm_configs_json,
     'query-generator' as question_prompt;
   ```

3. Set environment variables:
   ```bash
   export AWS_PROFILE=okta-bt-genai-infra-dev
   export DB_HOST=localhost
   export DB_PORT=5432
   export DB_SECRET_NAME=""  # Will use default postgres credentials
   ```

4. Update `agent_core/core/secrets.py` to handle empty DB_SECRET_NAME:
   ```python
   # When DB_SECRET_NAME is empty, use local postgres defaults
   if not secret_name or secret_name == "":
       return {
           "host": os.environ.get("DB_HOST", "localhost"),
           "port": int(os.environ.get("DB_PORT", "5432")),
           "user": os.environ.get("DB_USER", "postgres"),
           "password": os.environ.get("DB_PASSWORD", ""),
           "database": os.environ.get("DB_NAME", "langgraph_test")
       }
   ```

## Option 3: VPN Access

If your organization has a VPN to the AWS VPC:

1. Connect to the VPN
2. Run tests normally (no environment variable changes needed)

## Verification

Test the connection:
```bash
export AWS_PROFILE=okta-bt-genai-infra-dev
python -c "from agent_core.core import DatabaseManager; db = DatabaseManager(); print('✓ Database connected')"
```

## Troubleshooting

### Connection Timeout
- Ensure port forwarding tunnel is running
- Check DB_HOST and DB_PORT environment variables
- Verify AWS SSO session is active: `aws sts get-caller-identity --profile okta-bt-genai-infra-dev`

### Authentication Failed
- Check DB_SECRET_NAME is correct
- Verify AWS Secrets Manager permissions
- For local DB, ensure DB_PASSWORD matches your local postgres setup

### Instance Not Available
- Verify the EC2 instance is running and has SSM agent installed
- Check IAM permissions for Session Manager
- Try a different instance ID from the list
