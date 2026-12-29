"""Refresh existing dashboard read grants without rotating credentials."""
from nivaran_db.conn import connect
with connect() as db:
    if db.execute("SELECT 1 FROM pg_roles WHERE rolname='nivaran_readonly'").fetchone():
        db.execute('GRANT SELECT ON ALL TABLES IN SCHEMA public TO nivaran_readonly')
        db.execute('ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO nivaran_readonly')
print('Existing dashboard read permissions refreshed')
