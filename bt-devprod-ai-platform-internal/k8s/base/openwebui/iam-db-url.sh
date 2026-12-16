# Sourced by OpenWebUI Jobs that need a short-lived IAM DATABASE_URL.
# Requires boto3 (installed in the branded image) plus DATABASE_HOST/PORT/USER/NAME.
set -euo pipefail
TOKEN="$(python3 -c "
import boto3, urllib.parse, os
c = boto3.client('rds', region_name=os.environ.get('AWS_REGION', 'us-west-2'))
t = c.generate_db_auth_token(
    DBHostname=os.environ['DATABASE_HOST'],
    Port=int(os.environ['DATABASE_PORT']),
    DBUsername=os.environ['DATABASE_USER'],
)
print(urllib.parse.quote(t, safe=''), end='')
")"
export DATABASE_URL="postgresql://${DATABASE_USER}:${TOKEN}@${DATABASE_HOST}:${DATABASE_PORT}/${DATABASE_NAME}?sslmode=require"
