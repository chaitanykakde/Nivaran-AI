"""Provision separate duty/supervisor/senior accounts; preserve existing passwords.

Run after migrations. New credentials go only to a new private file, never stdout.
This is an explicit operation, separate from policy switching and normal startup.
"""
import argparse,json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for path in (ROOT,ROOT/'packages/db',ROOT/'packages/contracts',ROOT/'packages/catalog'):
    sys.path.insert(0,str(path))
from psycopg.rows import dict_row
from nivaran_db.conn import connect
from services.tools.department_staffing import provision


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--credentials-file',required=True)
    args=parser.parse_args()
    # Refuse overwrite before touching accounts. Remove the file if DB commit fails.
    output=Path(args.credentials_file).resolve()
    if output.is_relative_to(ROOT) and not output.is_relative_to(ROOT/'.local'):
        parser.error('Inside the repository, credential files must be under ignored .local/')
    fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w') as handle,connect() as db:
            db.row_factory=dict_row
            credentials=[]
            departments=db.execute('SELECT department_id FROM department_directory ORDER BY department_id').fetchall()
            for row in departments:credentials.extend(provision(db,row['department_id']))
            json.dump(credentials,handle,indent=2);handle.flush();os.fsync(handle.fileno())
        print(f'Provisioned responsibility mappings for {len(departments)} departments. New credentials written privately.')
    except BaseException:
        output.unlink(missing_ok=True)
        raise

if __name__=='__main__':main()
