#!/usr/bin/env bash
# Build the Nivaran frontends and publish them to their S3 + CloudFront sites.
#
# Citizen website is the React app in apps/web (the Flutter applications are unchanged).
# officer-release.apk is preserved.
# Admin React stays on the separate admin CloudFront distribution.
#
# Prereqs: frontend Terraform applied, AWS CLI configured (AWS_PROFILE,
# default "nivaran-dev"), Node, Python with boto3, and Terraform outputs.
#
# Usage: scripts/deploy_frontend.sh [web|admin|all]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TF_DIR="$ROOT/infra/terraform/envs/frontend"
APP="${1:-all}"
export AWS_PROFILE="${AWS_PROFILE:-nivaran-dev}"

# Testing only: login screens come prefilled with the demo accounts created by
# DEMO_ACCOUNTS_ENABLED=1 in the seed. These passwords are public in the page.
# Enable demo credentials explicitly on synthetic environments.
DEMO_EMAIL="" DEMO_PASSWORD="" DEMO_OFFICER_PASSWORD="" DEMO_ADDRESSAL_PASSWORD="" OFFICER_EPHEMERAL_SESSION=false
if [ "${DEMO_LOGINS:-0}" = "1" ]; then
  DEMO_EMAIL="${DEMO_CITIZEN_EMAIL:-citizen@example.test}"
  DEMO_PASSWORD="${DEMO_CITIZEN_PASSWORD:-NivaranTest123}"
  DEMO_OFFICER_PASSWORD="${OFFICER_SEED_PASSWORD:-nivaran_officer_dev_only}"
  DEMO_ADDRESSAL_PASSWORD="${RESOLVING_OFFICER_SEED_PASSWORD:-$DEMO_OFFICER_PASSWORD}"
  OFFICER_EPHEMERAL_SESSION=true
fi

tf_out() { terraform -chdir="$TF_DIR" output -raw "$1"; }

deploy_web() {
  local bucket dist
  bucket="$(tf_out web_bucket)"
  dist="$(tf_out web_distribution_id)"
  echo "==> Building React citizen website"
  npm --prefix "$ROOT/apps/web" ci
  npm --prefix "$ROOT/apps/web" test
  npm --prefix "$ROOT/apps/web" run build
  python3 "$ROOT/scripts/deploy_frontend.py" web "$bucket" "$dist" --retire-flutter
  echo "==> Citizen site live at: $(tf_out web_url)"
}

deploy_admin() {
  local bucket dist
  bucket="$(tf_out admin_bucket)"
  dist="$(tf_out admin_distribution_id)"
  echo "==> Building admin"
  npm --prefix "$ROOT/apps/admin" ci
  VITE_INCIDENT_DESKS="${VITE_INCIDENT_DESKS:-true}" VITE_DEMO_OFFICER_PASS="$DEMO_OFFICER_PASSWORD" \
    VITE_DEMO_ADDRESSAL_PASS="$DEMO_ADDRESSAL_PASSWORD" VITE_OFFICER_EPHEMERAL_SESSION="$OFFICER_EPHEMERAL_SESSION" \
    npm --prefix "$ROOT/apps/admin" run build
  echo "==> Syncing apps/admin/dist -> s3://$bucket"
  python3 "$ROOT/scripts/deploy_frontend.py" admin "$bucket" "$dist"
  echo "==> admin live at: $(tf_out admin_url)"
}

case "$APP" in
  web)   deploy_web ;;
  admin) deploy_admin ;;
  all)   deploy_web; deploy_admin ;;
  *) echo "usage: $0 [web|admin|all]"; exit 1 ;;
esac
echo "Done."
