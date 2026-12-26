#!/usr/bin/env bash
# Build the Nivaran frontends and publish them to their S3 + CloudFront sites.
#
# Citizen intake is the Flutter app in apps/mobile (web build at /).
# Officer Flutter (apps/officer-web) is served at /officer-app/.
# officer-release.apk is preserved.
# Admin React stays on the separate admin CloudFront distribution.
#
# Prereqs: frontend Terraform applied, AWS CLI configured (AWS_PROFILE,
# default "nivaran-dev"), Flutter for web, Node for admin.
#
# Usage: scripts/deploy_frontend.sh [web|officer|admin|all]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TF_DIR="$ROOT/infra/terraform/envs/frontend"
APP="${1:-all}"
export AWS_PROFILE="${AWS_PROFILE:-nivaran-dev}"

tf_out() { terraform -chdir="$TF_DIR" output -raw "$1"; }

# Flutter keeps asset names fixed (the icon font is rebuilt with only the icons in
# use), so a browser holding last release's copy shows blank icons. Serve each
# release's assets from their own path. index.html is always revalidated, so it
# names this release's bootstrap, which names this release's code and assets.
version_assets() {
  local build="$1" id
  id="$(cd "$build" && find assets main.dart.js -type f -print0 | sort -z | xargs -0 shasum -a 256 | shasum -a 256 | cut -c1-12)"
  mkdir -p "$build/rel/$id"
  mv "$build/assets" "$build/rel/$id/assets"
  # The recorder plugin loads its scripts from a fixed path and ignores assetBase.
  # Without this copy the microphone captures nothing.
  local recorder="assets/packages/record_web/assets/js"
  if [ -d "$build/rel/$id/$recorder" ]; then
    mkdir -p "$build/$recorder"
    cp "$build/rel/$id/$recorder/"*.js "$build/$recorder/"
  fi
  ID="$id" perl -0pi -e 's/_flutter\.loader\.load\(\{/_flutter.loader.load({\n  config: { assetBase: "rel\/$ENV{ID}\/" },/' \
    "$build/flutter_bootstrap.js"
  ID="$id" perl -pi -e 's/"mainJsPath":"main\.dart\.js"/"mainJsPath":"main.dart.js?v=$ENV{ID}"/' "$build/flutter_bootstrap.js"
  ID="$id" perl -pi -e 's/flutter_bootstrap\.js"/flutter_bootstrap.js?v=$ENV{ID}"/' "$build/index.html"
  grep -q "rel/$id/" "$build/flutter_bootstrap.js" && grep -q "main.dart.js?v=$id" "$build/flutter_bootstrap.js" \
    && grep -q "flutter_bootstrap.js?v=$id" "$build/index.html" || { echo "could not version assets in $build"; exit 1; }
}

# Publish a Flutter build to s3://bucket/prefix. Entry files are never cached.
publish_flutter() {
  local build="$1" dest="$2" f
  shift 2
  local entry=(index.html flutter_bootstrap.js flutter.js flutter_service_worker.js main.dart.js version.json manifest.json
    assets/packages/record_web/assets/js/record.worklet.js assets/packages/record_web/assets/js/record.fixwebmduration.js)
  local skip=()
  for f in "${entry[@]}"; do skip+=(--exclude "$f"); done
  # New assets first, then the entry files that point at them, then clean up.
  aws s3 sync "$build/" "$dest" "$@" "${skip[@]}" --cache-control "public,max-age=31536000,immutable"
  for f in "${entry[@]}"; do
    if [ -f "$build/$f" ]; then aws s3 cp "$build/$f" "$dest$f" --cache-control "no-cache"; fi
  done
  aws s3 sync "$build/" "$dest" "$@" "${skip[@]}" --delete --cache-control "public,max-age=31536000,immutable"
}

deploy_web() {
  local bucket dist api_base
  bucket="$(tf_out web_bucket)"
  dist="$(tf_out web_distribution_id)"
  api_base="$(tf_out web_url)"
  echo "==> Building Flutter citizen intake (NIVARAN_API_BASE='${api_base}')"
  (
    cd "$ROOT/apps/mobile"
    flutter pub get
    flutter build web --release --base-href / \
      --dart-define="NIVARAN_API_BASE=${api_base}"
  )
  rm -rf "$ROOT/apps/mobile/build/web/rel"
  version_assets "$ROOT/apps/mobile/build/web"
  [ -f "$ROOT/apps/mobile/build/web/assets/packages/record_web/assets/js/record.worklet.js" ] \
    || { echo "recorder script missing: the microphone would not work"; exit 1; }
  echo "==> Syncing apps/mobile/build/web -> s3://$bucket (keep officer-app + apk)"
  publish_flutter "$ROOT/apps/mobile/build/web" "s3://$bucket/" \
    --exclude "officer-app/*" --exclude "officer-release.apk"
  echo "==> Invalidating CloudFront $dist"
  aws cloudfront create-invalidation --distribution-id "$dist" --paths "/*" >/dev/null
  echo "==> citizen intake live at: $(tf_out web_url)"
}

deploy_officer() {
  local bucket dist
  bucket="$(tf_out web_bucket)"
  dist="$(tf_out web_distribution_id)"
  echo "==> Building Flutter officer console"
  (
    cd "$ROOT/apps/officer-web"
    flutter pub get
    flutter build web --release --base-href /officer-app/
  )
  rm -rf "$ROOT/apps/officer-web/build/web/rel"
  version_assets "$ROOT/apps/officer-web/build/web"
  publish_flutter "$ROOT/apps/officer-web/build/web" "s3://$bucket/officer-app/"
  echo "==> Invalidating CloudFront $dist"
  aws cloudfront create-invalidation --distribution-id "$dist" --paths "/officer-app/*" >/dev/null
  echo "==> officer console live at: $(tf_out web_url)/officer-app/"
}

deploy_admin() {
  local bucket dist
  bucket="$(tf_out admin_bucket)"
  dist="$(tf_out admin_distribution_id)"
  echo "==> Building admin"
  npm --prefix "$ROOT/apps/admin" ci
  npm --prefix "$ROOT/apps/admin" run build
  echo "==> Syncing apps/admin/dist -> s3://$bucket"
  aws s3 sync "$ROOT/apps/admin/dist/" "s3://$bucket/" --delete \
    --exclude "index.html" \
    --cache-control "public,max-age=31536000,immutable"
  aws s3 cp "$ROOT/apps/admin/dist/index.html" "s3://$bucket/index.html" \
    --cache-control "no-cache"
  echo "==> Invalidating CloudFront $dist"
  aws cloudfront create-invalidation --distribution-id "$dist" --paths "/*" >/dev/null
  echo "==> admin live at: $(tf_out admin_url)"
}

case "$APP" in
  web)   deploy_web ;;
  officer) deploy_officer ;;
  admin) deploy_admin ;;
  all)   deploy_web; deploy_officer; deploy_admin ;;
  *) echo "usage: $0 [web|officer|admin|all]"; exit 1 ;;
esac
echo "Done."
