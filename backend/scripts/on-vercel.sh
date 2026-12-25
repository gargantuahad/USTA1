#!/bin/sh
# Run an administration command (app/cli.py) on this computer against the live database:
#   backend/scripts/on-vercel.sh create-admin you@example.com --name "Your name"
# Needs the backend's venv and a signed-in, linked Vercel CLI (docs/VERCEL.md). The database
# address comes from Vercel for this one command and is not written to disk.
set -eu
cd "$(dirname "$0")/../.."
backend="$PWD/backend"
# The secrets themselves cannot be read back from Vercel and these commands do not need them;
# ENVIRONMENT=local lets the settings load without them.
exec vercel env run -e production -- \
    env ENVIRONMENT=local FRONTEND_URL="${SITE_URL:-https://usta-kg.vercel.app}" PYTHONPATH="$backend" \
    "$backend/venv/bin/python" -m app.cli "$@"
