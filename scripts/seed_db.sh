#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "Seed stub: load packages/seed-data/csv and packages/seed-data/sql into local Postgres."
echo "DDL must store stream_token and receipt_token as SHA-256 hashes only."
echo "DDL must not create storage for raw Web/App audio."
