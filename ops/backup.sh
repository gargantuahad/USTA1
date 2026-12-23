#!/usr/bin/env bash
# Back up the database to one compressed, self-contained file (a pg_dump custom archive).
#
#   PGHOST=... PGUSER=... PGDATABASE=usta ops/backup.sh [output-dir]     (default: ./backups)
#
# The connection comes from libpq's usual variables: PGHOST, PGPORT, PGUSER, PGDATABASE, and
# PGPASSWORD or ~/.pgpass. Writes <database>-<UTC time>.dump and a .sha256 next to it, and
# prints the file name. The dump is a consistent snapshot; the site can stay up meanwhile.
#
# This complements, and does not replace, the host's own backups and point-in-time recovery:
# it is the copy you control, can move off the provider, and rehearse with ops/restore-drill.sh.
# Backups hold personal data: keep them encrypted and access-controlled, and delete old ones
# on the schedule in the privacy policy.
set -euo pipefail

: "${PGDATABASE:?Set PGDATABASE, and PGHOST, PGUSER and PGPASSWORD (or ~/.pgpass)}"
out_dir=${1:-backups}

umask 077 # readable by this user only
mkdir -p "$out_dir"
file="$out_dir/$PGDATABASE-$(date -u +%Y%m%dT%H%M%SZ).dump"

pg_dump --format=custom --compress=6 --no-owner --no-privileges --file="$file.part"
mv "$file.part" "$file"
(cd "$(dirname "$file")" && sha256sum "$(basename "$file")" >"$(basename "$file").sha256")
echo "$file"
