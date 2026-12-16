#!/bin/bash
# Regenerate slackCerts.pem from the live Slack TLS chain.
#
# Why: behind a corporate proxy (Zscaler etc.), the proxy terminates TLS and
# re-signs it with its own root CA. Python/slack_sdk then rejects Slack's
# connection with:
#   [SSL: CERTIFICATE_VERIFY_FAILED] self-signed certificate in certificate chain
# Capturing the chain AS SEEN FROM THIS NETWORK bakes the proxy's root into the
# pem, so trusting this file (SSL_CERT_FILE) makes the verification pass.
#
# Run this on the SAME network where you hit the SSL error (i.e. behind the
# proxy), then re-run scripts/docker/run_test_docker.sh — it auto-mounts the
# pem and sets SSL_CERT_FILE. CI runners aren't behind the proxy, so they don't
# need this. Re-run whenever the proxy root rotates and the error returns.
#
# Usage:
#   bash scripts/refresh_slack_cert.sh

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CERT_FILE="${REPO_ROOT}/slackCerts.pem"

echo "Fetching Slack TLS certificate chain (as seen from this network)..."
echo | openssl s_client -connect slack.com:443 -showcerts 2>/dev/null > "${CERT_FILE}"

CERT_COUNT=$(grep -c "BEGIN CERTIFICATE" "${CERT_FILE}" || true)
if [ "${CERT_COUNT}" -eq 0 ]; then
  echo "❌ No certificates captured — check your network/proxy connectivity."
  rm -f "${CERT_FILE}"
  exit 1
fi
echo "✅ Saved ${CERT_COUNT} certificate(s) → ${CERT_FILE}"
echo "   Generated: $(date)"
echo "   Next: bash scripts/docker/run_test_docker.sh  (auto-mounts this pem)"
