"""Read-only AWS preparation. Writes protected local plan/rollback JSON; never applies it."""
from __future__ import annotations

import argparse
import copy
import json
import os
from pathlib import Path

import boto3

DISTRIBUTION = "EGDRO5Y4ASZ3F"
ORIGIN_ID = "nivaran-vapi-private"
INSTANCE = "i-055611921a41c2d79"
ACCOUNT = "661753830604"
REGION = "ap-south-1"
PRIVATE_DNS = "ip-172-31-42-122.ap-south-1.compute.internal"


def proposed_distribution(current, vpc_origin_id):
    config = copy.deepcopy(current)
    origins = config["Origins"].setdefault("Items", [])
    if any(origin["Id"] == ORIGIN_ID for origin in origins):
        raise ValueError("Vapi origin already present; inspect instead of replacing it")
    origins.append({"Id": ORIGIN_ID, "DomainName": PRIVATE_DNS, "OriginPath": "",
                    "CustomHeaders": {"Quantity": 0},
                    "VpcOriginConfig": {"VpcOriginId": vpc_origin_id,
                                        "OriginReadTimeout": 60, "OriginKeepaliveTimeout": 5}})
    config["Origins"]["Quantity"] = len(origins)
    behaviors = config.setdefault("CacheBehaviors", {"Quantity": 0}).setdefault("Items", [])
    if any(item["PathPattern"] == "/webhooks/vapi" for item in behaviors):
        raise ValueError("Vapi behavior already present; inspect instead of replacing it")
    behaviors.insert(0, {
        "PathPattern": "/webhooks/vapi", "TargetOriginId": ORIGIN_ID,
        "ViewerProtocolPolicy": "https-only",
        "AllowedMethods": {"Quantity": 7, "Items": ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"],
                           "CachedMethods": {"Quantity": 2, "Items": ["GET", "HEAD"]}},
        "Compress": False, "SmoothStreaming": False,
        "CachePolicyId": "4135ea2d-6df8-44a3-9df3-4b5a84be39ad",
        "OriginRequestPolicyId": "b689b0a8-53d0-40ab-baf2-68738e2966ac",
        "TrustedSigners": {"Enabled": False, "Quantity": 0},
        "TrustedKeyGroups": {"Enabled": False, "Quantity": 0},
        "LambdaFunctionAssociations": {"Quantity": 0}, "FunctionAssociations": {"Quantity": 0},
        "FieldLevelEncryptionId": "",
    })
    config["CacheBehaviors"]["Quantity"] = len(behaviors)
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="nivaran-dev")
    parser.add_argument("--output", default=".local/vapi-deployment")
    parser.add_argument("--vpc-origin-id", default="REQUIRES_APPROVAL_AND_CREATION")
    args = parser.parse_args()
    os.umask(0o077)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    session = boto3.Session(profile_name=args.profile, region_name=REGION)
    client = session.client("cloudfront")
    current = client.get_distribution_config(Id=DISTRIBUTION)
    proposal = proposed_distribution(current["DistributionConfig"], args.vpc_origin_id)
    documents = {
        "distribution.before.json": current["DistributionConfig"],
        "distribution.before.etag.json": {"ETag": current["ETag"], "DistributionId": DISTRIBUTION},
        "distribution.proposed.json": proposal,
        "vpc-origin.proposed.json": {"VpcOriginEndpointConfig": {
            "Name": "nivaran-vapi-existing-ec2", "Arn": f"arn:aws:ec2:{REGION}:{ACCOUNT}:instance/{INSTANCE}",
            "HTTPPort": 8002, "HTTPSPort": 443, "OriginProtocolPolicy": "http-only",
            "IpAddressType": "ipv4"},
            "Tags": {"Items": [{"Key": "Project", "Value": "nivaran-ai"}, {"Key": "Component", "Value": "vapi"}]}},
        "ingress.proposed.json": {"GroupId": "sg-0efe69ecfff8f5f4c", "IpPermissions": [{
            "IpProtocol": "tcp", "FromPort": 8002, "ToPort": 8002,
            "UserIdGroupPairs": [{"GroupId": "REPLACE_WITH_AWS_MANAGED_CLOUDFRONT_VPC_ORIGIN_SG",
                                   "Description": "Nivaran Vapi private CloudFront origin only"}]}]},
    }
    for name, document in documents.items():
        path = output / name
        if name.startswith("distribution.before") and path.exists():
            raise RuntimeError("Rollback snapshot already exists; choose a fresh output directory")
        path.write_text(json.dumps(document, indent=2) + "\n")
        path.chmod(0o600)
    print(json.dumps({"status": "prepared_not_applied", "output": str(output),
                      "distribution": DISTRIBUTION, "new_path": "/webhooks/vapi",
                      "existing_behaviors_preserved": len(current["DistributionConfig"].get("CacheBehaviors", {}).get("Items", []))}))


if __name__ == "__main__":
    main()
