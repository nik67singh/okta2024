#!/usr/bin/env python3
"""
Add External CS session cookies to AWS Secrets Manager.

This script helps you add pre-configured session cookies to AWS Secrets Manager
so that tests can run instantly without OAuth authentication overhead.

Usage:
    python scripts/add_external_cs_cookies.py

The script will:
1. Prompt you for the sid cookie and ref_id
2. Fetch the current secret from AWS Secrets Manager
3. Add the new keys (without overwriting existing ones)
4. Update the secret
5. Verify the cookies work

Requirements:
    - AWS credentials configured (okta-bt-ia-devprod-cicd profile)
    - Permission to update External_CS_DEV_Credentials secret
"""

import boto3
import json
import sys
import os


def main():
    print("=" * 70)
    print(" Add External CS Session Cookies to AWS Secrets Manager")
    print("=" * 70)
    print()

    # Prompt for cookies
    print("📋 Please provide the following values:")
    print()
    print("1. sid cookie value (from browser DevTools → Application → Cookies)")
    print("   Example: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...")
    print()
    sid_cookie = input("   Enter sid cookie: ").strip()

    if not sid_cookie:
        print("❌ Error: sid cookie cannot be empty")
        sys.exit(1)

    print()
    print("2. ref_id / session_id (from API response)")
    print("   Example: 019dc1c0-3a5f-7dd3-bed5-7f4921ac6681")
    print()
    ref_id = input("   Enter ref_id (or press Enter to skip): ").strip()

    print()
    print("3. AWS Profile (default: okta-bt-ia-devprod-cicd)")
    aws_profile = input("   Enter AWS profile [okta-bt-ia-devprod-cicd]: ").strip()
    if not aws_profile:
        aws_profile = "okta-bt-ia-devprod-cicd"

    print()
    print("4. Secret Name (default: External_CS_DEV_Credentials)")
    secret_name = input("   Enter secret name [External_CS_DEV_Credentials]: ").strip()
    if not secret_name:
        secret_name = "External_CS_DEV_Credentials"

    print()
    print("-" * 70)
    print("Summary:")
    print(f"  AWS Profile: {aws_profile}")
    print(f"  Secret Name: {secret_name}")
    print(f"  sid cookie:  {sid_cookie[:50]}... ({len(sid_cookie)} chars)")
    if ref_id:
        print(f"  ref_id:      {ref_id}")
    print("-" * 70)
    print()

    confirm = input("Proceed? [y/N]: ").strip().lower()
    if confirm != 'y':
        print("❌ Cancelled")
        sys.exit(0)

    print()
    print("🔄 Connecting to AWS Secrets Manager...")

    try:
        # Create AWS client
        session = boto3.Session(profile_name=aws_profile, region_name='us-west-2')
        client = session.client('secretsmanager')

        print(f"✅ Connected to AWS (region: us-west-2)")
        print()
        print(f"📥 Fetching current secret: {secret_name}...")

        # Get current secret
        response = client.get_secret_value(SecretId=secret_name)
        secrets = json.loads(response['SecretString'])

        print(f"✅ Current secret has {len(secrets)} keys")
        print()

        # Add new keys
        print("➕ Adding new keys...")
        secrets['EXTERNAL_CS_SESSION_COOKIE'] = sid_cookie
        if ref_id:
            secrets['EXTERNAL_CS_REF_ID'] = ref_id

        print(f"   - EXTERNAL_CS_SESSION_COOKIE ({len(sid_cookie)} chars)")
        if ref_id:
            print(f"   - EXTERNAL_CS_REF_ID ({ref_id})")
        print()

        # Update secret
        print("📤 Updating secret in AWS...")
        client.update_secret(
            SecretId=secret_name,
            SecretString=json.dumps(secrets, indent=2)
        )

        print("✅ Secret updated successfully!")
        print()
        print("=" * 70)
        print(" ✅ SUCCESS - Cookies Added to AWS Secrets Manager")
        print("=" * 70)
        print()
        print("Next steps:")
        print("  1. Run tests to verify:")
        print(f"     pytest tdi_ai_testing/integration/test_external_cs_with_auth.py \\")
        print(f"            --bot=external_cs --env=dev -v -s")
        print()
        print("  2. You should see:")
        print("     ✅ Authentication: LOADED")
        print("     ✅ This auth will be REUSED for all tests")
        print()

    except client.exceptions.ResourceNotFoundException:
        print(f"❌ Error: Secret '{secret_name}' not found")
        print(f"   Available secrets for this profile:")
        try:
            secrets_list = client.list_secrets()
            for secret in secrets_list['SecretList'][:10]:
                print(f"   - {secret['Name']}")
        except Exception as e:
            print(f"   Could not list secrets: {e}")
        sys.exit(1)

    except Exception as e:
        print(f"❌ Error: {e}")
        print()
        print("Troubleshooting:")
        print("  - Verify AWS profile is configured: aws sts get-caller-identity --profile " + aws_profile)
        print("  - Check you have permission to update secrets")
        print("  - Verify the secret name is correct")
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n❌ Cancelled by user")
        sys.exit(1)
