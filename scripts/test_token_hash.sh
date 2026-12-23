#!/usr/bin/env bash
set -euo pipefail

# Demonstrates the Part 1 rule: persist SHA-256 hex, never the raw token.
SAMPLE_TOKEN="${1:-sample-stream-or-receipt-token}"
HASH="$(printf '%s' "$SAMPLE_TOKEN" | shasum -a 256 | awk '{print $1}')"

if [[ ${#HASH} -ne 64 ]]; then
  echo "Expected 64-char SHA-256 hex digest, got: $HASH" >&2
  exit 1
fi

echo "alg=sha256"
echo "digest=$HASH"
echo "Store digest only. Do not write the raw token to the database."
