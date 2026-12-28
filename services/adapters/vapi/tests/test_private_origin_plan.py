import copy
import importlib.util
from pathlib import Path


def test_private_origin_plan_preserves_existing_routes_and_auth_settings():
    path = Path(__file__).resolve().parents[1] / "ops" / "prepare_private_origin.py"
    spec = importlib.util.spec_from_file_location("vapi_origin_plan", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    current = {"CallerReference": "existing", "Enabled": True,
               "Origins": {"Quantity": 1, "Items": [{"Id": "api", "DomainName": "existing.example"}]},
               "CacheBehaviors": {"Quantity": 2, "Items": [
                   {"PathPattern": "/api/*", "TargetOriginId": "api", "ViewerProtocolPolicy": "redirect-to-https"},
                   {"PathPattern": "/mcp*", "TargetOriginId": "mcp"}]},
               "DefaultCacheBehavior": {"TargetOriginId": "s3"},
               "ViewerCertificate": {"CloudFrontDefaultCertificate": True}}
    untouched = copy.deepcopy(current)
    proposed = module.proposed_distribution(current, "synthetic-vpc-origin")
    assert current == untouched
    assert proposed["CacheBehaviors"]["Items"][1:] == current["CacheBehaviors"]["Items"]
    assert proposed["Origins"]["Items"][:-1] == current["Origins"]["Items"]
    assert proposed["DefaultCacheBehavior"] == current["DefaultCacheBehavior"]
    assert proposed["ViewerCertificate"] == current["ViewerCertificate"]
    added = proposed["CacheBehaviors"]["Items"][0]
    assert added["PathPattern"] == "/webhooks/vapi"
    assert added["ViewerProtocolPolicy"] == "https-only"
    assert added["CachePolicyId"] == "4135ea2d-6df8-44a3-9df3-4b5a84be39ad"
    assert proposed["Origins"]["Items"][-1]["VpcOriginConfig"]["VpcOriginId"] == "synthetic-vpc-origin"
