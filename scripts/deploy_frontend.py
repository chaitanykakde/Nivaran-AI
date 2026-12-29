#!/usr/bin/env python3
"""Publish a built React frontend without touching API/MCP routes or other apps.

Usage: deploy_frontend.py <web|admin> <bucket> <distribution_id> [--retire-flutter]
AWS_PROFILE defaults to the repository's existing nivaran-dev deployment profile.
Entry files are backed up locally; hashed assets publish before index.html.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
import boto3

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('app', choices=['web', 'admin'])
parser.add_argument('bucket')
parser.add_argument('distribution')
parser.add_argument('--retire-flutter', action='store_true')
args = parser.parse_args()
if args.retire_flutter and args.app != 'web':
    parser.error('--retire-flutter applies only to the citizen website')
root = Path(__file__).resolve().parent.parent
build = root / 'apps' / args.app / 'dist'
index = build / 'index.html'
if not index.is_file():
    parser.error(f'Build {build} first')
html = index.read_text()
if not re.search(r'/assets/[^"\s]+\.js', html):
    parser.error('Expected a built React index with hashed JavaScript assets')
session = boto3.Session(profile_name=os.environ.get('AWS_PROFILE', 'nivaran-dev'), region_name=os.environ.get('AWS_REGION', 'ap-south-1'))
s3, cf = session.client('s3'), session.client('cloudfront')
backup = Path(tempfile.mkdtemp(prefix=f'nivaran-{args.app}-before-react-'))
for key in ['index.html', 'flutter_bootstrap.js', 'flutter_service_worker.js', 'main.dart.js', 'manifest.json']:
    try:
        obj = s3.get_object(Bucket=args.bucket, Key=key)
    except s3.exceptions.NoSuchKey:
        continue
    (backup / key).write_bytes(obj['Body'].read())
    (backup / (key + '.metadata.json')).write_text(json.dumps({k: obj[k] for k in ['ContentType', 'CacheControl'] if k in obj}))
print(f'Previous entry files backed up at {backup}', flush=True)
mimetypes.add_type('application/javascript', '.js')
mimetypes.add_type('font/woff2', '.woff2')
files = [p for p in build.rglob('*') if p.is_file()]
entries = {'index.html', 'flutter_service_worker.js'}
def upload(path: Path) -> None:
    key = path.relative_to(build).as_posix()
    hashed = bool(re.match(r'assets/.+-[A-Za-z0-9_-]{8,}\.(js|css)$', key) or re.match(r'images/optimized/.+-[a-f0-9]{12}\.webp$', key))
    cache = 'public,max-age=31536000,immutable' if hashed else 'no-cache' if key in entries or key == 'evaluator-telemetry.html' else 'public,max-age=3600,must-revalidate'
    s3.put_object(Bucket=args.bucket, Key=key, Body=path.read_bytes(), ContentType=mimetypes.guess_type(key)[0] or 'application/octet-stream', CacheControl=cache)
with ThreadPoolExecutor(max_workers=6) as pool:
    list(pool.map(upload, [p for p in files if p.relative_to(build).as_posix() not in entries]))
upload(index)
if (build / 'flutter_service_worker.js').exists():
    upload(build / 'flutter_service_worker.js')
# Verify the published entry before retiring obsolete files.
assert s3.get_object(Bucket=args.bucket, Key='index.html')['Body'].read() == index.read_bytes()
removed = []
if args.retire_flutter:
    legacy_files = {'main.dart.js', 'main.dart.wasm', 'flutter.js', 'flutter_bootstrap.js', 'version.json', 'manifest.json', 'favicon.png', 'nivaran-mark.png', '.last_build_id'}
    legacy_prefixes = ('icons/', 'rel/', 'canvaskit/', 'assets/assets/', 'assets/fonts/', 'assets/packages/', 'assets/shaders/', 'assets/AssetManifest', 'assets/FontManifest', 'assets/NOTICES')
    for page in s3.get_paginator('list_objects_v2').paginate(Bucket=args.bucket):
        for obj in page.get('Contents', []):
            key = obj['Key']
            if key in legacy_files or key.startswith(legacy_prefixes):
                removed.append({'Key': key})
    for offset in range(0, len(removed), 1000):
        s3.delete_objects(Bucket=args.bucket, Delete={'Objects': removed[offset:offset+1000], 'Quiet': True})
inv = cf.create_invalidation(DistributionId=args.distribution, InvalidationBatch={'Paths': {'Quantity': 1, 'Items': ['/*']}, 'CallerReference': f'{args.app}-react-{time.time_ns()}'})['Invalidation']
print(json.dumps({'app': args.app, 'files': len(files), 'legacy_objects_removed': len(removed), 'invalidation': inv['Id'], 'distribution': args.distribution, 'entry_sha256': hashlib.sha256(index.read_bytes()).hexdigest()}), flush=True)
