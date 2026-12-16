#!/usr/bin/env bash
# Sends 100 chat requests to the CS External endpoint, 2 seconds apart.
# All requests spoof the same IP via X-Forwarded-For.

ENDPOINT="https://ai-agents.dev.agents.okta.com/api/v1/chat/wait"
FORWARDED_IP="123.0.456.80"
TOTAL=110
DELAY=2

for i in $(seq 1 $TOTAL); do
  echo "--- Request $i/$TOTAL ---"
  curl -si -X POST "$ENDPOINT" \
    -H "Content-Type: application/json" \
    -H "X-Forwarded-For: $FORWARDED_IP" \
    -d '{"message": "How do I reset my Okta password?"}'
  echo ""
  sleep $DELAY
done
