#!/usr/bin/env bash
# PythonAnywhere website command for the whole site (docs/PYTHONANYWHERE.md):
#
#   pa website create --domain USERNAME.eu.pythonanywhere.com \
#     --command '/home/USERNAME/USTA1/ops/pythonanywhere/site.sh ${DOMAIN_SOCKET}'
#
# Runs the API (one process) on a local port and the web app on the unix socket PythonAnywhere
# gives the site. The web app forwards /api/v1 to the API, so only one website is needed and the
# API is not reachable from outside. If either process stops, both stop: a site that is
# half up would look healthy.
set -euo pipefail
socket=${1:?usage: site.sh <unix socket path>}
here=$(cd "$(dirname "$0")" && pwd)
port=${API_PORT:-8000}

trap 'kill $(jobs -p) 2>/dev/null || true' EXIT
trap 'exit 143' TERM INT

# Client addresses come from X-Forwarded-For via TRUSTED_PROXIES (main.py), as in the Docker image.
(cd "$here/../../backend" && exec venv/bin/uvicorn main:app --host 127.0.0.1 --port "$port" --no-proxy-headers) &
API_URL="http://127.0.0.1:$port" "$here/web.sh" "$socket" &
wait -n
