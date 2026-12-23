#!/usr/bin/env bash
# Restore drill: prove a backup restores into a working database, then throw the copy away.
#
#   ops/restore-drill.sh backups/usta-20261224T010000Z.dump [--keep]
#
# Restores into a new database, usta_restore_drill_<time>, on the server the PG* variables point
# at (as for backup.sh; the user needs CREATEDB), then:
#   1. checks the file against its .sha256;
#   2. restores with pg_restore, stopping at the first error;
#   3. migrates the copy to this checkout's head if it is behind: a rehearsal of the next
#      release's migrations on real data;
#   4. runs `python -m app.cli check-books` on the copy: the ledger must balance and agree with
#      the orders, refunds and payouts;
#   5. prints row counts and the time taken, and drops the copy (unless --keep).
#
# Run it from a checkout of the release you would restore with. The Python checks use
# backend/venv if there is one, else $PYTHON or python3 with backend/requirements.txt installed.
set -euo pipefail

dump=${1:?usage: ops/restore-drill.sh FILE.dump [--keep]}
keep=${2:-}
root=$(cd "$(dirname "$0")/.." && pwd)
python=${PYTHON:-python3}
[[ -x $root/backend/venv/bin/python ]] && python=${PYTHON:-$root/backend/venv/bin/python}
started=$(date +%s)

echo "== 1. Checksum"
expected=$(cut -d' ' -f1 "$dump.sha256")
actual=$(sha256sum "$dump" | cut -d' ' -f1)
[[ $expected == "$actual" ]] || { echo "Checksum mismatch: the file is damaged or not the one backed up"; exit 1; }
echo "ok"

db="usta_restore_drill_$(date -u +%Y%m%d%H%M%S)"
cleanup() {
  if [[ $keep == --keep ]]; then
    echo "Kept database $db (drop it with: dropdb $db)"
  else
    dropdb --if-exists --force "$db" && echo "Dropped $db"
  fi
}
trap cleanup EXIT

echo "== 2. Restore into $db"
createdb "$db"
pg_restore --no-owner --no-privileges --exit-on-error --jobs=4 --dbname="$db" "$dump"
echo "ok"

# The app reads POSTGRES_*; point it at the copy (and at the PG* server, when given).
export POSTGRES_DB=$db
[[ -n ${PGHOST:-} ]] && export POSTGRES_SERVER=$PGHOST
[[ -n ${PGPORT:-} ]] && export POSTGRES_PORT=$PGPORT
[[ -n ${PGUSER:-} ]] && export POSTGRES_USER=$PGUSER
[[ -n ${PGPASSWORD:-} ]] && export POSTGRES_PASSWORD=$PGPASSWORD
cd "$root/backend"

echo "== 3. Schema"
revision=$(psql -d "$db" -Atc "SELECT version_num FROM alembic_version")
head=$("$python" -m alembic heads 2>/dev/null | awk '{print $1}')
echo "backup at $revision, this checkout's head is $head"
if [[ $revision != "$head" ]]; then
  "$python" -m alembic upgrade head
  echo "migrated the copy to $head"
fi

echo "== 4. Books"
"$python" -m app.cli check-books

echo "== 5. Rows"
psql -d "$db" -Atc "
  SELECT format('%-16s %s', t, n) FROM (
    SELECT 'users' t, count(*) n FROM users UNION ALL
    SELECT 'gigs', count(*) FROM gigs UNION ALL
    SELECT 'orders', count(*) FROM orders UNION ALL
    SELECT 'payments', count(*) FROM payments UNION ALL
    SELECT 'ledger_entries', count(*) FROM ledger_entries UNION ALL
    SELECT 'messages', count(*) FROM messages UNION ALL
    SELECT 'media_files', count(*) FROM media_files
  ) counts"
echo "Restore drill passed in $(($(date +%s) - started)) s"
