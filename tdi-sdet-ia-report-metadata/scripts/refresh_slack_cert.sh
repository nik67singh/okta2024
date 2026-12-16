#!/bin/bash
# Regenerate slackCerts.pem from the live Slack TLS chain.
# Run this once locally or whenever you get SSL cert errors.
#
# Usage:
#   bash scripts/refresh_slack_cert.sh

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CERT_FILE="${REPO_ROOT}/slackCerts.pem"

echo "Fetching Slack TLS certificate chain..."
echo | openssl s_client -connect slack.com:443 -showcerts 2>/dev/null > "${CERT_FILE}"

CERT_COUNT=$(grep -c "BEGIN CERTIFICATE" "${CERT_FILE}" || true)
echo "Saved ${CERT_COUNT} certificate(s) → ${CERT_FILE}"
echo "Generated: $(date)"
