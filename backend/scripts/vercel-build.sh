#!/bin/sh
# Runs while Vercel builds the API, before the new version takes over (vercel.json). Migrations
# must therefore work with the version that is still live: add first, remove a release later.
# Preview builds have no database.
set -eu
[ "${VERCEL_ENV:-}" = "production" ] || exit 0
python -m alembic upgrade head
python -m app.cli seed-categories
