"""Apply or roll back only the explicitly approved Vapi path on the existing CDN.

Dry-run by default. Full current snapshots stay in the ignored, protected local
deployment directory. No credentials, network rules, instances or calls are made.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
from pathlib import Path

import boto3

from prepare_private_origin import DISTRIBUTION, ORIGIN_ID, proposed_distribution

VPC_ORIGIN = "vo_HitRyALqVfXDIZL7hYmbSI"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="nivaran-dev")
    parser.add_argument("--output", default=".local/vapi-deployment-private-origin")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--apply", action="store_true")
    choice.add_argument("--rollback", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    client = boto3.Session(profile_name=args.profile, region_name="us-east-1").client("cloudfront")
    current = client.get_distribution_config(Id=DISTRIBUTION)
    original = current["DistributionConfig"]
    if args.rollback:
        proposal = copy.deepcopy(original)
        behaviors = proposal.get("CacheBehaviors", {}).get("Items", [])
        remaining = [item for item in behaviors if not (
            item.get("PathPattern") == "/webhooks/vapi" and item.get("TargetOriginId") == ORIGIN_ID)]
        if any(item.get("TargetOriginId") == ORIGIN_ID for item in remaining):
            raise RuntimeError("Other behaviors use the Vapi origin; inspect before rollback")
        proposal["CacheBehaviors"] = {"Quantity": len(remaining), **({"Items": remaining} if remaining else {})}
        origins = [item for item in proposal["Origins"]["Items"] if item["Id"] != ORIGIN_ID]
        proposal["Origins"] = {"Quantity": len(origins), "Items": origins}
        operation = "rollback"
    else:
        readiness = client.get_vpc_origin(Id=VPC_ORIGIN)["VpcOrigin"]["Status"]
        if readiness != "Deployed":
            print(json.dumps({"status": "origin_not_ready", "origin_status": readiness}))
            return
        origins = original["Origins"].get("Items", [])
        existing = next((item for item in origins if item["Id"] == ORIGIN_ID), None)
        behavior = next((item for item in original.get("CacheBehaviors", {}).get("Items", [])
                         if item["PathPattern"] == "/webhooks/vapi"), None)
        if existing or behavior:
            if (existing and behavior and existing.get("VpcOriginConfig", {}).get("VpcOriginId") == VPC_ORIGIN
                    and behavior.get("TargetOriginId") == ORIGIN_ID
                    and behavior.get("ViewerProtocolPolicy") == "https-only"):
                print(json.dumps({"status": "already_configured", "distribution": DISTRIBUTION}))
                return
            raise RuntimeError("Conflicting Vapi origin/route already exists; refusing replacement")
        proposal = proposed_distribution(original, VPC_ORIGIN)
        proposal["CacheBehaviors"]["Items"][0]["SmoothStreaming"] = False
        # Assert unrelated routes/default/TLS settings survive the append unchanged.
        assert proposal["CacheBehaviors"]["Items"][1:] == original.get("CacheBehaviors", {}).get("Items", [])
        assert proposal["Origins"]["Items"][:-1] == original["Origins"].get("Items", [])
        assert proposal["DefaultCacheBehavior"] == original["DefaultCacheBehavior"]
        assert proposal["ViewerCertificate"] == original["ViewerCertificate"]
        operation = "activation"
    for suffix, content in (("before", original), ("proposed", proposal),
                            ("etag", {"ETag": current["ETag"]})):
        path = output / ("distribution." + operation + "." + suffix + ".json")
        if path.exists() and suffix == "before" and json.loads(path.read_text()) != content:
            raise RuntimeError("A different protected mutation snapshot already exists; inspect before retry")
        path.write_text(json.dumps(content, indent=2) + "\n")
        path.chmod(0o600)
    if not (args.apply or args.rollback):
        print(json.dumps({"status": "prepared_not_applied", "distribution": DISTRIBUTION}))
        return
    result = client.update_distribution(Id=DISTRIBUTION, IfMatch=current["ETag"], DistributionConfig=proposal)
    record = {"distribution": DISTRIBUTION, "status": result["Distribution"]["Status"],
              "etag": result["ETag"], "operation": operation,
              "path": "/webhooks/vapi", "origin_id": ORIGIN_ID, "vpc_origin": VPC_ORIGIN}
    path = output / ("distribution." + operation + ".result.json")
    path.write_text(json.dumps(record, indent=2) + "\n")
    path.chmod(0o600)
    print(json.dumps(record))


if __name__ == "__main__":
    main()
