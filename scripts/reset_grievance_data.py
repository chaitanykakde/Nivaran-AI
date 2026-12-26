#!/usr/bin/env python3
"""Explicit fresh-start reset. Run with API/workers stopped; catalogs/accounts survive.

Default is read-only. --execute requires --confirm-database matching the connected
DB. SQS/S3 are opt-in and restricted to configured grievance resources. Never use
CASCADE: an unknown FK causes rollback instead of silently deleting another table.
"""
import argparse
import os
import json
import psycopg
from psycopg import sql

TABLES=('grievance_attachments','receipt_tokens','department_tasks','incident_links',
        'grievances','incidents','intake_drafts','grievance_history','audit_logs',
        'outbox_events','processed_messages','identity_vault')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--execute',action='store_true')
    p.add_argument('--confirm-database')
    p.add_argument('--purge-queues',action='store_true')
    p.add_argument('--delete-attachments',action='store_true')
    args=p.parse_args()
    dsn=os.environ['DATABASE_URL'].replace('postgresql+psycopg://','postgresql://')
    with psycopg.connect(dsn,prepare_threshold=None) as conn:
        database=conn.execute('select current_database()').fetchone()[0]
        existing={x[0] for x in conn.execute("select tablename from pg_tables where schemaname='public'").fetchall()}
        tables=[t for t in TABLES if t in existing]
        counts={t:conn.execute(sql.SQL('select count(*) from {}').format(sql.Identifier(t))).fetchone()[0] for t in tables}
        print(json.dumps({'database':database,'before':counts,'mode':'execute' if args.execute else 'preview'}),flush=True)
        if not args.execute:return
        if args.confirm_database!=database:raise SystemExit('Database confirmation does not match')
        if args.purge_queues:
            import boto3
            sqs=boto3.client('sqs',region_name=os.getenv('AWS_REGION','ap-south-1'))
            names=('SQS_GRIEVANCE_SUBMITTED_URL','NIVARAN_SQS_URL','SQS_GRIEVANCE_DLQ_URL','SQS_ROUTE_READY_URL','SQS_ROUTE_READY_DLQ_URL')
            queues={os.environ[n] for n in names if os.getenv(n)}
            for url in queues:sqs.purge_queue(QueueUrl=url)
            print('Purged configured grievance queues:',len(queues),flush=True)
        if args.delete_attachments:
            import boto3
            bucket=os.environ['S3_BUCKET']
            s3=boto3.client('s3',region_name=os.getenv('AWS_REGION','ap-south-1'))
            deleted=0
            # This prefix is defined by S3AttachmentStore, including department proof photos.
            for page in s3.get_paginator('list_objects_v2').paginate(Bucket=bucket,Prefix='grievance-attachments/'):
                objects=[{'Key':x['Key']} for x in page.get('Contents',[])]
                if objects:
                    result=s3.delete_objects(Bucket=bucket,Delete={'Objects':objects,'Quiet':True})
                    if result.get('Errors'):raise RuntimeError('Attachment deletion failed; database left intact')
                    deleted+=len(objects)
            print('Deleted grievance attachment objects:',deleted,flush=True)
        conn.execute(sql.SQL('TRUNCATE {}').format(sql.SQL(',').join(sql.Identifier(t) for t in tables)))
        # Intentionally do not reset ID sequences, catalogs, auth accounts or playbooks.
        conn.commit()
        after={t:conn.execute(sql.SQL('select count(*) from {}').format(sql.Identifier(t))).fetchone()[0] for t in tables}
        print(json.dumps({'after':after}),flush=True)
        if any(after.values()):raise RuntimeError('Reset verification failed')


if __name__=='__main__':main()
