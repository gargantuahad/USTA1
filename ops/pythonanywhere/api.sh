#!/usr/bin/env bash
# PythonAnywhere website command for the API (docs/PYTHONANYWHERE.md):
#
#   pa website create --domain api.example.kg \
#     --command '/home/USERNAME/USTA1/ops/pythonanywhere/api.sh ${DOMAIN_SOCKET}'
#
# One uvicorn process on the unix socket PythonAnywhere gives the site. Settings come from
# backend/.env. Client addresses come from X-Forwarded-For via UNIX_SOCKET_PROXY_HOPS (main.py),
# so uvicorn's own proxy-header handling is off, as in the Docker image.
set -euo pipefail
socket=${1:?usage: api.sh <unix socket path>}
cd "$(dirname "$0")/../../backend"
exec venv/bin/uvicorn main:app --uds "$socket" --no-proxy-headers
