#!/usr/bin/env bash
# Build the Nivaran frontends and publish them to their S3 + CloudFront sites.
#
# Prereqs: the frontend Terraform is applied (infra/terraform/envs/frontend),
# AWS CLI is configured (profile via AWS_PROFILE, default "nivaran-dev"), and
# Node is installed. The CloudFront URL is baked into the build as VITE_API_BASE
# so the apps call the live backend API.
#
# Usage: scripts/deploy_frontend.sh [web|admin|all]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TF_DIR="$ROOT/infra/terraform/envs/frontend"
APP="${1:-all}"
export AWS_PROFILE="${AWS_PROFILE:-nivaran-dev}"
# Backend API the built apps call (override by exporting VITE_API_BASE).
export VITE_API_BASE="${VITE_API_BASE:-http://43.205.217.182:8000}"

tf_out() { terraform -chdir="$TF_DIR" output -raw "$1"; }

deploy_one() {
  local app="$1"
  local bucket dist api_base
  bucket="$(tf_out "${app}_bucket")"
  dist="$(tf_out "${app}_distribution_id")"
  # The web app calls the backend same-origin (/api/* is routed by its own
  # CloudFront to the EC2), so it builds with an empty base to avoid mixed
  # content. The admin app runs on seed data and needs no backend.
  api_base="$VITE_API_BASE"
  [ "$app" = "web" ] && api_base=""
  echo "==> Building $app (VITE_API_BASE='${api_base}')"
  npm --prefix "$ROOT/apps/$app" ci
  VITE_API_BASE="$api_base" npm --prefix "$ROOT/apps/$app" run build
  echo "==> Syncing apps/$app/dist -> s3://$bucket"
  # Long-cache the hashed assets, no-cache the HTML entrypoint.
  aws s3 sync "$ROOT/apps/$app/dist/" "s3://$bucket/" --delete \
    --exclude "index.html" --exclude "officer-app/*" --exclude "officer-release.apk" \
    --cache-control "public,max-age=31536000,immutable"
  aws s3 cp "$ROOT/apps/$app/dist/index.html" "s3://$bucket/index.html" \
    --cache-control "no-cache"
  echo "==> Invalidating CloudFront $dist"
  aws cloudfront create-invalidation --distribution-id "$dist" --paths "/*" >/dev/null
  echo "==> $app live at: $(tf_out "${app}_url")"
}

case "$APP" in
  web)   deploy_one web ;;
  admin) deploy_one admin ;;
  all)   deploy_one web; deploy_one admin ;;
  *) echo "usage: $0 [web|admin|all]"; exit 1 ;;
esac
echo "Done."
