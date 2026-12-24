#!/usr/bin/env bash
# PythonAnywhere scheduled task, hourly (docs/PYTHONANYWHERE.md):
#
#   /home/USERNAME/USTA1/ops/pythonanywhere/backup.sh [output-dir]     (default: ~/backups)
#
# Backs up the database with ops/backup.sh, using the connection in backend/.env, and deletes
# backups older than KEEP_DAYS days (default 7). PythonAnywhere's Postgres survives hardware
# failure but has no point-in-time recovery: after a bad migration or a deleted table, these
# dumps are what you restore, so at most an hour of data is lost.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out_dir=${1:-$HOME/backups}
keep_days=${KEEP_DAYS:-7}

cd "$here/../../backend"
eval "$(
  venv/bin/python - <<'PY'
import shlex

from app.core.config import settings as s

for name, value in {
    "PGHOST": s.POSTGRES_SERVER,
    "PGPORT": s.POSTGRES_PORT,
    "PGUSER": s.POSTGRES_USER,
    "PGPASSWORD": s.POSTGRES_PASSWORD,
    "PGDATABASE": s.POSTGRES_DB,
}.items():
    print(f"export {name}={shlex.quote(str(value))}")
PY
)"

"$here/../backup.sh" "$out_dir"
find "$out_dir" -maxdepth 1 -name "$PGDATABASE-*.dump*" -mtime +"$keep_days" -delete
