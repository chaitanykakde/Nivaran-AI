#!/usr/bin/env python3
"""Publish a built frontend (apps/<app>/dist) to its S3 bucket + invalidate CloudFront.

boto3-based (works without the AWS CLI). Reads bucket/distribution from arguments.
index.html is sent no-cache; hashed assets are cached immutably for a year.

Usage: python3 scripts/deploy_frontend.py <app> <bucket> <distribution_id>
       AWS_PROFILE defaults to nivaran-dev.
"""
import mimetypes
import os
import sys
import time

import boto3

app, bucket, dist = sys.argv[1], sys.argv[2], sys.argv[3]
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
dist_dir = os.path.join(root, "apps", app, "dist")
if not os.path.isdir(dist_dir):
    sys.exit(f"no build at {dist_dir} — run the app's `npm run build` first")

session = boto3.Session(profile_name=os.environ.get("AWS_PROFILE", "nivaran-dev"),
                        region_name="ap-south-1")
s3 = session.client("s3")
cf = session.client("cloudfront")

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/json", ".webmanifest")
mimetypes.add_type("font/woff2", ".woff2")

n = 0
for dirpath, _dirs, files in os.walk(dist_dir):
    for f in files:
        full = os.path.join(dirpath, f)
        key = os.path.relpath(full, dist_dir).replace(os.sep, "/")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        cache = "no-cache" if key == "index.html" else "public,max-age=31536000,immutable"
        with open(full, "rb") as fh:
            s3.put_object(Bucket=bucket, Key=key, Body=fh.read(),
                          ContentType=ctype, CacheControl=cache)
        n += 1
print(f"{app}: uploaded {n} files to s3://{bucket}")

inv = cf.create_invalidation(
    DistributionId=dist,
    InvalidationBatch={"Paths": {"Quantity": 1, "Items": ["/*"]},
                       "CallerReference": f"{app}-{int(time.time())}"},
)
print(f"{app}: invalidation {inv['Invalidation']['Id']} created on {dist}")
