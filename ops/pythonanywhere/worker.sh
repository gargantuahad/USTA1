#!/usr/bin/env bash
# PythonAnywhere always-on task for the background jobs (docs/PYTHONANYWHERE.md):
#
#   /home/USERNAME/USTA1/ops/pythonanywhere/worker.sh
#
# Expires unpaid orders, completes and pays out orders, sends refunds, checks the books and
# deletes unused uploads (app/worker.py). Settings come from backend/.env, like the API's.
# PythonAnywhere restarts it if it stops.
set -euo pipefail
cd "$(dirname "$0")/../../backend"
exec venv/bin/python -m app.worker
