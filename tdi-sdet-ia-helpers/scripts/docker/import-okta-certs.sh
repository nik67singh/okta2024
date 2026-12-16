#!/bin/sh

#Setup cert

echo "Generate Okta Pem file prisma_certificates.pem"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
security find-certificate -c "Okta Inc Root CA" -a -p > "${SCRIPT_DIR}/prisma_certificates.pem" && security find-certificate -c "Okta Inc Forward Trust CA" -a -p >> "${SCRIPT_DIR}/prisma_certificates.pem"
