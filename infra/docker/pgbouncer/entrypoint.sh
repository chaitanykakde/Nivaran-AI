#!/bin/sh
set -eu
python - <<'PY'
import os
from pathlib import Path
from urllib.parse import unquote, urlparse

raw = os.environ["RDS_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
u = urlparse(raw)
user = unquote(u.username or "")
password = unquote(u.password or "")
host = u.hostname
port = u.port or 5432
db = (u.path or "/nivaran").lstrip("/")
Path("/etc/pgbouncer").mkdir(parents=True, exist_ok=True)
Path("/etc/pgbouncer/userlist.txt").write_text(f'"{user}" "{password}"\n', encoding="utf-8")
Path("/etc/pgbouncer/pgbouncer.ini").write_text(
    f"""
[databases]
{db} = host={host} port={port} dbname={db}

[pgbouncer]
listen_addr = 0.0.0.0
listen_port = 6432
auth_type = plain
auth_file = /etc/pgbouncer/userlist.txt
pool_mode = transaction
max_client_conn = 200
default_pool_size = 20
ignore_startup_parameters = extra_float_digits,options
admin_users = {user}
""".strip()
    + "\n",
    encoding="utf-8",
)
print("pgbouncer config written", flush=True)
PY
exec pgbouncer /etc/pgbouncer/pgbouncer.ini
