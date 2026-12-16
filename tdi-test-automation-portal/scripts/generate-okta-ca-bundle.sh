#!/usr/bin/env bash
# Export Okta's TLS-inspection root/intermediate CAs from the macOS System
# keychain, for Docker builds to trust.
#
# Same pattern as tdi-sdet-ia/scripts/docker/import-okta-certs.sh: the script
# is committed, its OUTPUT is not — regenerate it locally rather than trusting
# a stale copy of certs from someone else's laptop.
#
# Usage: ./scripts/generate-okta-ca-bundle.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="${SCRIPT_DIR}/../okta-ca-bundle.crt"

# "Decryption Root CA" is the actual self-signed root the proxy chains to —
# verified against a live TLS handshake (`openssl s_client -showcerts`), not
# assumed. "Root CA" and "Forward Trust CA" (a prefix match, catching the RSA
# and ECDSA variants) round out the chain. tdi-sdet-ia's
# scripts/docker/import-okta-certs.sh omits Decryption Root CA; add it there
# too if that build ever needs a fresh proxied TLS connection rather than an
# already-warm one.
: > "$OUT"
for name in "Okta Inc Decryption Root CA" "Okta Inc Root CA" "Okta Inc Forward Trust CA"; do
  security find-certificate -c "$name" -a -p /Library/Keychains/System.keychain >> "$OUT" 2>/dev/null || true
done

# `|| true` matters: grep -c exits 1 on zero matches, which under `set -e` would
# abort here before the diagnostic below could run, leaving an empty bundle and
# no explanation.
count=$(grep -c "BEGIN CERTIFICATE" "$OUT" || true)
if [ "${count:-0}" -eq 0 ]; then
  echo "No Okta CA certificates found in the System keychain — are you on a non-Okta-managed machine?" >&2
  rm -f "$OUT"
  exit 1
fi
echo "Wrote $count certificate(s) to $OUT"
