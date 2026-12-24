#!/usr/bin/env bash
# PythonAnywhere website command for the API as a website of its own. Normally site.sh runs it beside
# the web app; this is the fallback if that is not possible there (docs/PYTHONANYWHERE.md, step 8):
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
