#!/usr/bin/env python3
"""Publish a built frontend to its S3 bucket + invalidate CloudFront.

Citizen web (`web` / `mobile`) uploads the Flutter build at apps/mobile/build/web
and never deletes officer-app/ or officer-release.apk.
Admin uploads apps/admin/dist.

Usage: python3 scripts/deploy_frontend.py <web|mobile|admin> <bucket> <distribution_id>
       AWS_PROFILE defaults to nivaran-dev.
"""
from __future__ import annotations

import mimetypes
import os
import sys
import time

import boto3

NO_CACHE = {
    "index.html",
    "flutter_bootstrap.js",
    "flutter.js",
    "flutter_service_worker.js",
    "main.dart.js",
    "version.json",
}
KEEP_PREFIXES = ("officer-app/",)
KEEP_KEYS = {"officer-release.apk"}

app, bucket, dist = sys.argv[1], sys.argv[2], sys.argv[3]
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if app in {"web", "mobile"}:
    dist_dir = os.path.join(root, "apps", "mobile", "build", "web")
    preserve_officer = True
elif app == "admin":
    dist_dir = os.path.join(root, "apps", "admin", "dist")
    preserve_officer = False
else:
    sys.exit("usage: deploy_frontend.py <web|mobile|admin> <bucket> <distribution_id>")

if not os.path.isdir(dist_dir):
    sys.exit(f"no build at {dist_dir} — build the app first")

session = boto3.Session(
    profile_name=os.environ.get("AWS_PROFILE", "nivaran-dev"),
    region_name="ap-south-1",
)
s3 = session.client("s3")
cf = session.client("cloudfront")

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/json", ".webmanifest")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("application/wasm", ".wasm")

local_keys: set[str] = set()
n = 0
for dirpath, _dirs, files in os.walk(dist_dir):
    for f in files:
        full = os.path.join(dirpath, f)
        key = os.path.relpath(full, dist_dir).replace(os.sep, "/")
        local_keys.add(key)
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        cache = "no-cache" if key in NO_CACHE else "public,max-age=31536000,immutable"
        with open(full, "rb") as fh:
            s3.put_object(
                Bucket=bucket,
                Key=key,
                Body=fh.read(),
                ContentType=ctype,
                CacheControl=cache,
            )
        n += 1
print(f"{app}: uploaded {n} files to s3://{bucket}")

paginator = s3.get_paginator("list_objects_v2")
to_delete: list[dict[str, str]] = []
for page in paginator.paginate(Bucket=bucket):
    for obj in page.get("Contents", []):
        key = obj["Key"]
        if preserve_officer and (
            key in KEEP_KEYS or key.startswith(KEEP_PREFIXES)
        ):
            continue
        if key not in local_keys:
            to_delete.append({"Key": key})
for i in range(0, len(to_delete), 1000):
    chunk = to_delete[i : i + 1000]
    s3.delete_objects(Bucket=bucket, Delete={"Objects": chunk, "Quiet": True})
if to_delete:
    print(f"{app}: deleted {len(to_delete)} stale objects")

inv = cf.create_invalidation(
    DistributionId=dist,
    InvalidationBatch={
        "Paths": {"Quantity": 1, "Items": ["/*"]},
        "CallerReference": f"{app}-{int(time.time())}",
    },
)
print(f"{app}: invalidation {inv['Invalidation']['Id']} created on {dist}")
