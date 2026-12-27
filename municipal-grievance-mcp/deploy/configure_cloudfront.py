#!/usr/bin/env python3
"""Add MCP/OAuth routing to an existing distribution, retaining all other routes.

Credentials use the standard AWS provider chain. No resources are created.
Preview by default; --apply changes the distribution and a CF-only ingress rule.
"""
import argparse,copy,json
import boto3
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--distribution-id',required=True)
    p.add_argument('--security-group-id',required=True)
    p.add_argument('--region',default='ap-south-1')
    p.add_argument('--backend-origin-id',default='api')
    p.add_argument('--port',type=int,default=8001)
    p.add_argument('--apply',action='store_true')
    p.add_argument('--backup',default='cloudfront-before-mcp.json')
    args=p.parse_args()
    session=boto3.Session(region_name=args.region)
    cf=session.client('cloudfront');ec2=session.client('ec2')
    response=cf.get_distribution_config(Id=args.distribution_id)
    config=copy.deepcopy(response['DistributionConfig'])
    base=next(o for o in config['Origins']['Items'] if o['Id']==args.backend_origin_id)
    origin=copy.deepcopy(base);origin['Id']='municipal-mcp';origin['CustomOriginConfig']['HTTPPort']=args.port
    config['Origins']['Items']=[o for o in config['Origins']['Items'] if o['Id']!='municipal-mcp']+[origin]
    config['Origins']['Quantity']=len(config['Origins']['Items'])
    behavior=next(b for b in config['CacheBehaviors']['Items'] if b['TargetOriginId']==args.backend_origin_id)
    # Origin policy MUST forward Authorization, query parameters and OAuth POST bodies.
    if not behavior.get('OriginRequestPolicyId') or not behavior.get('CachePolicyId'):
        raise SystemExit('Inspect and configure forwarding/cache policy before applying MCP routes')
    patterns=['/mcp*','/.well-known/*','/authorize','/token','/register','/revoke','/connect']
    items=[b for b in config['CacheBehaviors']['Items'] if b['PathPattern'] not in patterns]
    for pattern in patterns:
        b=copy.deepcopy(behavior);b.update(PathPattern=pattern,TargetOriginId='municipal-mcp');items.append(b)
    config['CacheBehaviors']={'Quantity':len(items),'Items':items}
    print(json.dumps({'distribution':args.distribution_id,'new_origin':origin['DomainName'],
                      'port':args.port,'paths':patterns,'apply':args.apply},indent=2))
    if not args.apply:return
    backup=Path(args.backup);backup.write_text(json.dumps(response,indent=2));backup.chmod(0o600)
    prefix=ec2.describe_managed_prefix_lists(Filters=[{'Name':'prefix-list-name','Values':['com.amazonaws.global.cloudfront.origin-facing']}])['PrefixLists'][0]['PrefixListId']
    try:
        ec2.authorize_security_group_ingress(GroupId=args.security_group_id,IpPermissions=[{
            'IpProtocol':'tcp','FromPort':args.port,'ToPort':args.port,
            'PrefixListIds':[{'PrefixListId':prefix,'Description':'Municipal MCP from CloudFront only'}]}])
    except ec2.exceptions.ClientError as e:
        if e.response['Error']['Code']!='InvalidPermission.Duplicate':raise
    cf.update_distribution(Id=args.distribution_id,IfMatch=response['ETag'],DistributionConfig=config)
    print('Update submitted; wait for Deployed status and test HTTPS metadata/tool discovery.')


if __name__=='__main__':main()
