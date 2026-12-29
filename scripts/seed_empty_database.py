"""Bootstrap only a fresh database; never overwrite an activated/live catalog."""
import runpy
import sys
from pathlib import Path
from nivaran_db.conn import connect

ROOT=Path(__file__).resolve().parents[1]
with connect() as db:
    active=db.execute('SELECT version FROM policy_active WHERE singleton').fetchone()
    cases=db.execute('SELECT count(*) FROM grievances').fetchone()[0]
    categories=db.execute('SELECT count(*) FROM category_master').fetchone()[0]
    if (active and active[0]) or cases or categories:
        raise SystemExit('Bootstrap refused: the database already contains a catalog, cases or an active policy.')
sys.path.insert(0,str(ROOT/'packages/seed-data'))
runpy.run_path(str(ROOT/'packages/seed-data/seed.py'),run_name='__main__')
